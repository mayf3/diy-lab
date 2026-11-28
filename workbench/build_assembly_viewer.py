#!/usr/bin/env python3
"""从 G4-0 输出的 STL 生成自包含可旋转装配查看页（纯标准库，产物零依赖）。

读取 source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g4/*.stl，
写入 workbench/web/g4-assembly-viewer.html（内嵌网格数据 + 原生 canvas 渲染，
与 case-r1-viewer 同一套渲染逻辑）。
运行：python3 workbench/build_assembly_viewer.py
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g4"
TARGET = ROOT / "workbench/web/g4-assembly-viewer.html"
CASE_JS = ROOT / "workbench/web/case-r1-viewer.js"

PARTS = [  # (STL 名, 显示名, 颜色, 默认显示)
    ("body", "壳体 · 奶油白", "fff9e9", True),
    ("base", "底座 · 薰衣草紫", "b7a4e3", True),
    ("carrier", "载板 PCB（草案）", "3a7d5c", True),
    ("header-j1", "母排 J1 · 8.5mm", "c9a227", True),
    ("header-j3", "母排 J3 · 8.5mm", "c9a227", True),
    ("devkitc", "ESP32-S3 DevKitC（倒装）", "3b6ea5", True),
    ("switch-k1", "轴体 K1", "8a5a44", True),
    ("switch-k2", "轴体 K2", "8a5a44", True),
    ("switch-k3", "轴体 K3", "8a5a44", True),
    ("switch-k4", "轴体 K4", "8a5a44", True),
    ("cap-a", "键帽 K1 · 珊瑚橙", "ff8f7a", True),
    ("cap-b", "键帽 K2 · 星空蓝", "6f9cdf", True),
    ("cap-c", "键帽 K3 · 薄荷绿", "8ad9b2", True),
    ("cap-d", "键帽 K4 · 暖黄", "ffd45e", True),
]

# 爆炸视图：沿 z 分层拉开（堆叠链顺序）
EXPLODE_Z = {"cap-a": 20, "cap-b": 20, "cap-c": 20, "cap-d": 20,
             "switch-k1": 14, "switch-k2": 14, "switch-k3": 14, "switch-k4": 14,
             "carrier": 6, "header-j1": -8, "header-j3": -8,
             "devkitc": -20, "base": 0, "body": 26}


def read_stl(path: Path) -> list:
    data = path.read_bytes()
    if len(data) - 84 >= 84:
        n = struct.unpack("<I", data[80:84])[0]
        if 84 + n * 50 == len(data) and n > 0:
            tris = []
            for i in range(n):
                off = 84 + i * 50
                v = struct.unpack("<12f", data[off:off + 48])
                tris.append(v[3:])
            return tris
    tris, cur = [], []
    for line in data.decode("utf-8", "ignore").splitlines():
        t = line.split()
        if t[:1] == ["vertex"]:
            cur.append(tuple(float(x) for x in t[1:4]))
            if len(cur) == 3:
                tris.append(cur[0] + cur[1] + cur[2])
                cur = []
    return tris


def build() -> None:
    meshes = {}
    for name, label, color, visible in PARTS:
        stl = SRC / f"{name}.stl"
        if not stl.is_file():
            raise SystemExit(f"缺少 {stl}（先运行 g4-assembly-r1.py）")
        tris = read_stl(stl)
        if not tris:
            raise SystemExit(f"{stl} 没有解析到三角面")
        meshes[name] = {"label": label, "color": color,
                        "visible": visible, "tris": tris}
        print(f"{name}: {len(tris)} faces")

    draft = json.loads((SRC / "assembly-draft.json").read_text())
    checks = json.loads((SRC / "checks.json").read_text())

    data_path = TARGET.with_name("g4-assembly-viewer-data.js")
    data_path.write_text(
        "// 由 build_assembly_viewer.py 生成：G4-0 装配网格/高度链/检查结果（勿手改）\n"
        "const ASM_DATA=" + json.dumps(meshes, separators=(",", ":")) + ";\n"
        "const ASM_DRAFT=" + json.dumps(draft, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "const ASM_CHECKS=" + json.dumps(checks, separators=(",", ":")) + ";\n")

    # 渲染逻辑复用 case-r1-viewer.js（同源外链，CSP 允许）：替换数据变量与表区/爆炸参数
    js = CASE_JS.read_text(encoding="utf-8")
    js = js.replace("CASE_DATA", "ASM_DATA").replace("CASE_DIMS", "ASM_DRAFT").replace("CASE_CHECKS", "ASM_CHECKS")
    # 爆炸偏移改为 G4 分层值
    import re
    js = re.sub(r"const EXPLODE=\{[^}]*\};", "const EXPLODE=" + json.dumps(EXPLODE_Z) + ";", js)
    # 尺寸表区替换：高度链 + 三问结论
    table_block = '''(function(){
  const host=document.getElementById('tables');
  const ch=ASM_DRAFT.stack_chain||{};
  const names={'floor_gap':'地板间隙','dev_bottom_cmp':'DevKitC 底面元件','dev_board':'DevKitC 板厚','pin_stop':'引脚停止','header_h':'母排（BX-PM2.54）','carrier_t':'载板 PCB','switch_h':'机械轴（占位）','cap_stub':'键帽 stub（入轴 2.0）','cap_skirt':'键帽裙边','cap_h':'键帽'};
  let rows='';
  for(const k in ch){const c=ch[k];
    rows+=`<tr><th>${names[k]||k}</th><td>${c.v} mm</td><td>z ${c.z0} → ${c.z1}</td><td>${c.src||''}</td></tr>`;}
  const d=ASM_DRAFT.derived_z||{};
  rows+=`<tr><th>壳体高度 H（草案）</th><td>${d.body_h_draft} mm</td><td>ΔG2 +${d.h_delta_vs_g2}</td><td>堆叠链推导</td></tr>`;
  const ans=ASM_DRAFT.answers||{};
  const qa=[['Q1 上下堆叠',ans.q1_stacking],['Q2 空间干涉',ans.q2_interference],['Q3 制造可行',ans.q3_manufacturing]];
  let qrows='';
  for(const [q,a] of qa)qrows+=`<tr><th>${q}</th><td>${a||''}</td></tr>`;
  const C=ASM_CHECKS.checks||{};
  let cells='';
  for(const k in C){const v=C[k];
    const bad=(typeof v==='boolean')?(!v):(String(v).indexOf('none')<0&&String(v).indexOf('none')!==-1&&false);
    if(typeof v==='boolean')cells+=`<td class='${v?'ok':'warn'}'>${k} = ${v?'PASS':'FAIL'}</td>`;
    else if(k!=='bad_pairs_detail')cells+=`<td>${k} = ${v}</td>`;}
  let checkRows='';
  const arr=cells.match(/<td[\\s\\S]*?<\\/td>/g)||[];
  for(let i=0;i<arr.length;i+=2)checkRows+='<tr>'+arr.slice(i,i+2).join('')+'</tr>';
  host.innerHTML=
    `<table><caption>G4-0 堆叠高度链（自下而上，全部未冻结）</caption>${rows}</table>`+
    `<table><caption>三问结论（草案）</caption>${qrows}</table>`+
    `<table><caption>三维干涉与几何检查（STEP 实算）</caption>${checkRows}</table>`;
})();'''
    import re as _re
    js = _re.sub(r"\(function\(\)\{\n  const host=document\.getElementById\('tables'\);[\s\S]*?\}\)\(\);", lambda m: table_block, js, count=1)
    js_path = TARGET.with_name("g4-assembly-viewer.js")
    js_path.write_text(js)

    page = TEMPLATE
    TARGET.write_text(page)
    print(f"Built {TARGET} ({TARGET.stat().st_size} bytes) + {data_path.name} + {js_path.name}")


TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Space Buddy R1 · G4-0 三维联合装配验证（可旋转查看）</title>
<style>
:root{--bg:#12131a;--panel:#1d1f2b;--ink:#f2f1ec;--dim:#9aa0b5;--line:#33364a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 system-ui,-apple-system,"PingFang SC",sans-serif}
header{padding:18px 22px 10px}h1{font-size:19px;margin:0 0 4px}
.note{color:var(--dim);font-size:13px}
#stage{position:relative;height:70vh;min-height:420px;cursor:grab;touch-action:none}
#stage:active{cursor:grabbing}canvas{width:100%;height:100%;display:block}
#hud{position:absolute;left:14px;bottom:12px;color:var(--dim);font-size:12px}
#panel{padding:12px 22px 24px;display:flex;flex-wrap:wrap;gap:10px;background:var(--panel);
border-top:1px solid var(--line)}
button{background:#262a3d;color:var(--ink);border:1px solid var(--line);border-radius:9px;
padding:7px 12px;font-size:13px;cursor:pointer}
button.off{opacity:.35;text-decoration:line-through}
#tables{padding:0 22px 28px;display:grid;grid-template-columns:1fr;gap:16px}
table{border-collapse:collapse;width:100%;font-size:13px;background:var(--panel);border-radius:10px;overflow:hidden}
caption{text-align:left;font-weight:600;padding:10px 12px 6px;color:var(--ink)}
th,td{text-align:left;padding:7px 10px;border-top:1px solid var(--line);vertical-align:top;color:var(--dim)}
th{color:var(--ink);white-space:nowrap;font-weight:600}
td.ok{color:#7fd39a}td.warn{color:#e8b96d}td.hold{color:#9aa0b5}
@media print{#stage{height:auto}}
</style>
</head>
<body>
<header>
<h1>Space Buddy R1 · G4-0 三维联合装配验证</h1>
<p class="note">拖动旋转 · 滚轮缩放 · 按钮显隐零件 · 爆炸视图分层。壳体 H 与 USB 开孔为本轮推导草案（26→30 / 8.0→6.9），全部未冻结；不采购、不导 Gerber。</p>
</header>
<div id="stage"><canvas id="cv"></canvas><div id="hud">DevKitC 倒装在载板下方（8.5mm 母排）· 四键在上方 · USB 朝前墙</div></div>
<div id="panel"></div>
<div id="tables"></div>
<script src="g4-assembly-viewer-data.js"></script>
<script src="g4-assembly-viewer.js"></script>
</body></html>
"""

if __name__ == "__main__":
    build()
