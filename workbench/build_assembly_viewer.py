#!/usr/bin/env python3
"""从 G4-1 输出的 STL 生成自包含可旋转装配查看页 v2（纯标准库，产物零依赖）。

读取 source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g4/*.stl 与
assembly-draft.json / checks.json / steps.json，
写入 workbench/web/g4-assembly-viewer.html：
  - 22 零件显隐（含螺丝/镶件）· 分层爆炸 · z 剖切
  - 按验证过的运动路径逐步装机动画（steps.json 的 shift+vector，与检查器同源）
  - 碰撞高亮（检查器报告 collision 的零件着红）
  - 高度链 / 步骤 / 间隙 / 公差 / Monte Carlo / DFA / 上下装对比 数据表
运行：python3 workbench/build_assembly_viewer.py
"""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g4"
TARGET = ROOT / "workbench/web/g4-assembly-viewer.html"
CASE_JS = ROOT / "workbench/web/case-r1-viewer.js"

PARTS = [  # (STL 名, 显示名, 颜色, 默认显示)
    ("body", "上壳 · 奶油白", "fff9e9", True),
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
    ("screw-1", "螺丝 · 前左", "9aa0b0", True),
    ("screw-2", "螺丝 · 前右", "9aa0b0", True),
    ("screw-3", "螺丝 · 后左", "9aa0b0", True),
    ("screw-4", "螺丝 · 后右", "9aa0b0", True),
    ("insert-1", "镶件 · 前左", "d4a24e", True),
    ("insert-2", "镶件 · 前右", "d4a24e", True),
    ("insert-3", "镶件 · 后左", "d4a24e", True),
    ("insert-4", "镶件 · 后右", "d4a24e", True),
    ("stem-a", "十字轴 K1", "c9b37e", True),
    ("stem-b", "十字轴 K2", "c9b37e", True),
    ("stem-c", "十字轴 K3", "c9b37e", True),
    ("stem-d", "十字轴 K4", "c9b37e", True),
]

EXPLODE_Z = {"stem-a": 16, "stem-b": 16, "stem-c": 16, "stem-d": 16, "cap-a": 24, "cap-b": 24, "cap-c": 24, "cap-d": 24,
             "switch-k1": 12, "switch-k2": 12, "switch-k3": 12, "switch-k4": 12,
             "carrier": 5, "header-j1": -6, "header-j3": -6,
             "devkitc": -16, "insert-1": -10, "insert-2": -10, "insert-3": -10, "insert-4": -10,
             "screw-1": -26, "screw-2": -26, "screw-3": -26, "screw-4": -26,
             "base": 0, "body": 24}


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


STEP_CTRL_JS = r"""
// ── G4-1：步骤动画（与验证器同源：shift + vector×t）──────────────────────
const STEPS=(typeof ASM_STEPS!=='undefined'?ASM_STEPS.steps:[])||[];
const STEPS_FOR_TABLE=STEPS;
let stepIdx=-1, stepT=1.0, playing=false, clip={on:false,z:30.0};
const COLOR_BAD='d64545';
function stepOffset(part){
  let dx=0,dy=0,dz=0;
  if(stepIdx>=0){
    const s=STEPS[stepIdx];
    const sh=(s.shift||{})[part];
    if(sh) dz+=sh;
    if(s.move && (s.move.of||[]).indexOf(part)>=0){
      const v=s.move.vector,t=stepT;
      dx+=v[0]*t;dy+=v[1]*t;dz+=v[2]*t;
    }
  }
  if(typeof exploded!=='undefined'&&exploded)dz+=(EXPLODE[part]||0);
  return [dx,dy,dz];
}
function applyAll(){
  for(const k in DATA){
    if(!ORIG[k])continue;
    const o=stepOffset(k);
    DATA[k].tris=ORIG[k].map(t2=>[t2[0]+o[0],t2[1]+o[1],t2[2]+o[2],
                                   t2[3]+o[0],t2[4]+o[1],t2[5]+o[2],
                                   t2[6]+o[0],t2[7]+o[1],t2[8]+o[2]]);
    let bad=false;
    if(stepIdx>=0){
      const s=STEPS[stepIdx];
      if(s.status==='collision' && s.worst_pair && s.worst_pair.indexOf(k)>=0) bad=true;
    }
    DATA[k].color = bad?COLOR_BAD:(DATA[k].baseColor||DATA[k].color);
  }
  norm(DATA); render();
}
for(const k in DATA){ DATA[k].baseColor=DATA[k].color; }
const sbar=document.createElement('div');
sbar.style.cssText='padding:10px 22px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#171926;border-top:1px solid #33364a';
STEPS.forEach((s,i)=>{
  const b=document.createElement('button');
  b.textContent=s.id+' '+s.name.slice(0,10);
  b.title=s.name+'（'+s.status+'）';
  b.onclick=()=>{stepIdx=i;stepT=0.0;sl.value=0;applyAll();};
  sbar.appendChild(b);
});
const sl=document.createElement('input');sl.type='range';sl.min='0';sl.max='100';sl.value='0';
sl.style.cssText='width:180px';
sl.oninput=()=>{if(stepIdx<0){stepIdx=Math.max(0,STEPS.length-1);}stepT=sl.value/100;applyAll();};
sbar.appendChild(sl);
const pb=document.createElement('button');pb.textContent='▶ 播放';
pb.onclick=()=>{if(stepIdx<0)stepIdx=0;playing=!playing;pb.textContent=playing?'⏸ 暂停':'▶ 播放';
  if(playing)playLoop();};
function playLoop(){
  if(!playing)return;
  stepT+=0.02; if(stepT>1){stepT=0;stepIdx=(stepIdx+1)%Math.max(1,STEPS.length);}
  sl.value=Math.round(stepT*100); applyAll();
  setTimeout(playLoop,40);
}
sbar.appendChild(pb);
const cb=document.createElement('label');cb.style.cssText='color:#9aa0b5;font-size:13px;display:flex;gap:6px;align-items:center';
cb.innerHTML='<input type="checkbox" id="clipchk"> 剖切（z 下限）';
sbar.appendChild(cb);
const cz=document.createElement('input');cz.type='range';cz.min='-5';cz.max='45';cz.value='30';
cz.style.cssText='width:140px';
cz.oninput=()=>{clip.z=parseFloat(cz.value);render();};
sbar.appendChild(cz);
document.body.insertBefore(sbar, document.getElementById('tables'));
setTimeout(()=>{const chk=document.getElementById('clipchk'); if(chk) chk.onchange=e=>{clip.on=e.target.checked;render();};},0);
"""

TABLE_JS = r"""(function(){
  const host=document.getElementById('tables');
  const D=ASM_DRAFT, C=ASM_CHECKS, M=C.measured||{};
  const rows=[]; const tr=c=>'<tr>'+c.join('')+'</tr>';
  const ch=D.stack_chain||{};
  const names={'floor':'底座地板面','dev_bottom_cmp':'DevKitC 底面元件','dev_board':'DevKitC 板',
    'header':'母排（8.5）','carrier':'载板（1.6）','switch_top':'轴顶','stub':'键帽 stub',
    'cap':'键帽','usb_opening':'USB 开孔','screw_tip':'螺丝尖端','insert':'M3×4×5 镶件'};
  let chain=tr(['<th>层（自下而上）</th><th>z 区间</th><th>数值</th>']);
  for(const k in ch){const c=ch[k];
    let v='',zr='';
    if(Array.isArray(c)){zr=Math.round(c[0]*10)/10+' → '+Math.round(c[1]*10)/10;} else {v=c;}
    chain+=tr(['<th>'+(names[k]||k)+'</th><td>'+zr+'</td><td>'+(v||'')+'</td>']);
  }
  chain+=tr(['<th>螺纹啮合</th><td></td><td>'+(ch.engagement||'')+' mm（≥3.5）</td>']);
  rows.push('<table><caption>G4-1 完整数字样机 · 高度链（DRAFT-UNFROZEN）</caption>'+chain+'</table>');

  let steps='<tr><th>步骤</th><th>状态</th><th>最大干涉 mm³</th><th>说明</th></tr>';
  for(const s of STEPS_FOR_TABLE){
    steps+=tr(['<th>'+s.id+' '+s.name+'</th>',
      "<td class='"+(s.status==='collision'?'warn':'ok')+"'>"+s.status+'</td>',
      '<td>'+(s.max_interference==null?0:s.max_interference)+'</td><td>'+(s.note||'')+'</td>']);
  }
  rows.push('<table><caption>逐步装配路径验证（0.5mm 保守采样；check_assembly.py v2 生成）</caption>'+steps+'</table>');

  let clr='<tr><th>接口</th><th>最小间隙 mm</th></tr>';
  for(const k in (M.clearances||{})) clr+=tr(['<th>'+k+'</th><td>'+M.clearances[k]+'</td>']);
  rows.push('<table><caption>关键最小间隙（STEP 实算）</caption>'+clr+'</table>');

  let tol='<tr><th>配合</th><th>名义</th><th>最坏情况</th><th>结论</th></tr>';
  const T=M.tolerance_tables||{};
  tol+=tr(['<th>载板×内腔（每侧）</th>','<td>'+(T.carrier_to_case||{}).nominal_per_side+'mm</td>','<td>'+(T.carrier_to_case||{}).worst_per_side+'mm</td>','<td>'+(T.carrier_to_case||{}).verdict+'</td>']);
  tol+=tr(['<th>键帽×键孔（每侧）</th>','<td>'+(T.cap_hole||{}).nominal_per_side+'mm</td>','<td>'+(T.cap_hole||{}).worst_per_side+'mm</td>','<td>'+(T.cap_hole||{}).verdict+'</td>']);
  tol+=tr(['<th>USB 插头对中裕量</th>','<td>'+(T.usb_plug_alignment||{}).nominal_margin_mm+'mm</td>','<td>公差和 '+(T.usb_plug_alignment||{}).tol_sum_contributors_mm+'mm</td>','<td>'+(T.usb_plug_alignment||{}).note+'</td>']);
  tol+=tr(['<th>镶件孔壁</th>','<td>名义 '+(T.boss||{}).wall+'mm</td>','<td>最坏 '+(T.boss||{}).worst_wall+'mm</td>','<td>'+(T.boss||{}).verdict+'</td>']);
  rows.push('<table><caption>最坏情况公差（公差为假设值，待厂家规范/实测）</caption>'+tol+'</table>');

  const MC=M.monte_carlo||{};
  rows.push('<table><caption>Monte Carlo（'+(MC.samples||0)+' 次；假设分布，非失效概率证据）</caption>'
    +tr(['<th>USB 对中失败率（假设）</th><td>'+(MC.usb_alignment_fail_rate!=null?(MC.usb_alignment_fail_rate*100).toFixed(1)+'%':'—')+'</td>'])
    +tr(['<th>键帽侧向过盈率（假设）</th><td>'+(MC.keycap_side_interference_rate!=null?(MC.keycap_side_interference_rate*100).toFixed(1)+'%':'—')+'</td>'])
    +tr(['<th>说明</th><td>'+(MC.assumption||'')+'</td>'])+'</table>');

  const DFA=M.dfa||{};
  rows.push('<table><caption>DFA 指标</caption>'
    +tr(['<th>零件数</th><td>'+DFA.part_count+'</td>'])
    +tr(['<th>紧固件</th><td>'+(DFA.fasteners||'')+'（'+(DFA.fastener_spec||'')+'）</td>'])
    +tr(['<th>装配步数 / 工具</th><td>'+(DFA.assembly_steps||'')+' 步 / '+(DFA.tool||'')+'</td>'])
    +tr(['<th>插装方向</th><td>'+((DFA.insertion_directions||[]).join(' '))+'</td>'])+'</table>');

  const MO=M.mount_option_comparison||{};
  const ov=MO.over_mount||{};
  rows.push('<table><caption>上下装方案对比</caption>'
    +tr(['<th>下装（本方案）</th><td>'+(MO.under_mount||'')+'</td>'])
    +tr(['<th>上装</th><td>判定：'+(ov.verdict||'')+'；与键区重叠 '+(ov.switch_conflict_mm3||0)+'mm³，板顶 z='+(ov.dev_top_z||'')+'（内腔顶 30）</td>'])
    +tr(['<th>反插风险</th><td>'+(M.reverse_insert_note||'')+'</td>'])+'</table>');

  host.innerHTML=rows.join('');
})();"""


def build() -> None:
    meshes = {}
    for name, label, color, visible in PARTS:
        stl = SRC / f"{name}.stl"
        if not stl.is_file():
            raise SystemExit(f"缺少 {stl}（先运行 g4-assembly-r2.py）")
        tris = read_stl(stl)
        if not tris:
            raise SystemExit(f"{stl} 没有解析到三角面")
        meshes[name] = {"label": label, "color": color, "visible": visible, "tris": tris}
        print(f"{name}: {len(tris)} faces")

    for name, label, color in (("plug-env-tool", "USB 插头包络（检查用）", "c0c0c8"),
                               ("cable-env-tool", "线缆包络（检查用）", "8f8f98")):
        stl = SRC / f"{name}.stl"
        if stl.is_file():
            meshes[name] = {"label": label, "color": color, "visible": False,
                            "tris": read_stl(stl)}

    draft = json.loads((SRC / "assembly-draft.json").read_text())
    checks = json.loads((SRC / "checks.json").read_text())
    steps = json.loads((SRC / "steps.json").read_text())

    data_path = TARGET.with_name("g4-assembly-viewer-data.js")
    data_path.write_text(
        "// 由 build_assembly_viewer.py 生成：G4-1 完整样机/步骤/检查（勿手改）\n"
        "const ASM_DATA=" + json.dumps(meshes, separators=(",", ":")) + ";\n"
        "const ASM_DRAFT=" + json.dumps(draft, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "const ASM_CHECKS=" + json.dumps(checks, ensure_ascii=False, separators=(",", ":")) + ";\n"
        "const ASM_STEPS=" + json.dumps(steps, ensure_ascii=False, separators=(",", ":")) + ";\n")

    js = CASE_JS.read_text(encoding="utf-8")
    js = (js.replace("CASE_DATA", "ASM_DATA").replace("CASE_DIMS", "ASM_DRAFT")
            .replace("CASE_CHECKS", "ASM_CHECKS"))
    js = re.sub(r"const EXPLODE=\{.*?\};", "const EXPLODE=" + json.dumps(EXPLODE_Z) + ";", js, count=1)
    js = re.sub(r"\(function\(\)\{\n  const host=document\.getElementById\('tables'\);[\s\S]*?\}\)\(\);",
                lambda m: TABLE_JS, js, count=1)
    # 剖切：面循环中跳过剖切面上方的三角形
    js = js.replace("      const t=tr[i];const P=[];",
                    "      const t=tr[i];\n"
                    "      if(typeof clip!=='undefined'&&clip.on&&(t[2]+t[5]+t[8])/3>clip.z)continue;"
                    "const P=[];", 1)
    # explode 块替换为兼容实现（保留 exploded 标志与 ORIG 供动画复用）
    js = re.sub(r"// 爆炸视图：键帽上移、主体微升、底座不动（G2-3 五视图之一）[\s\S]*?panel\.appendChild\(xb\);",
                "// 爆炸视图（G4-1 分层）\n"
                "let exploded=false;\n"
                "const ORIG={}; for(const k in DATA){ ORIG[k]=DATA[k].tris.map(r=>r.slice()); }\n"
                "const xb=document.createElement('button'); xb.textContent='爆炸视图';\n"
                "xb.onclick=()=>{ exploded=!exploded; applyAll(); };\n"
                "panel.appendChild(xb);", js, count=1)
    js = js.replace(TABLE_JS, STEP_CTRL_JS + "\n" + TABLE_JS, 1)
    js_path = TARGET.with_name("g4-assembly-viewer.js")
    js_path.write_text(js)

    TARGET.write_text(TEMPLATE)
    print(f"Built {TARGET} + {data_path.name} + {js_path.name}")


TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Space Buddy R1 · G4-1 完整数字样机与虚拟装机验证（可旋转）</title>
<style>
:root{--bg:#12131a;--panel:#1d1f2b;--ink:#f2f1ec;--dim:#9aa0b5;--line:#33364a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.6 system-ui,-apple-system,"PingFang SC",sans-serif}
header{padding:18px 22px 10px}h1{font-size:19px;margin:0 0 4px}
.note{color:var(--dim);font-size:13px}
#stage{position:relative;height:64vh;min-height:400px;cursor:grab;touch-action:none}
#stage:active{cursor:grabbing}canvas{width:100%;height:100%;display:block}
#hud{position:absolute;left:14px;bottom:12px;color:var(--dim);font-size:12px}
#panel{padding:12px 22px 10px;display:flex;flex-wrap:wrap;gap:10px;background:var(--panel);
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
<h1>Space Buddy R1 · G4-1 完整数字样机与虚拟装机验证</h1>
<p class="note">拖动旋转 · 滚轮缩放 · 按钮显隐零件 · 爆炸视图 · 逐步装机动画（路径来自验证器）· z 剖切。
全部尺寸未冻结（DRAFT-UNFROZEN）；不采购、不导 Gerber、不冻结 PCB。</p>
</header>
<div id="stage"><canvas id="cv"></canvas><div id="hud">DevKitC 倒装于载板下方 · 四键在上 · M3 镶件 ×4 · USB 朝前墙</div></div>
<div id="panel"></div>
<div id="tables"></div>
<script src="g4-assembly-viewer-data.js"></script>
<script src="g4-assembly-viewer.js"></script>
</body></html>
"""

if __name__ == "__main__":
    build()
