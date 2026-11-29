#!/usr/bin/env python3
"""嘉立创制造包生成器（G4-1）：清单/装配图/镶件图/DFM 报告/工厂询问单/缺件/工艺颜色/装配顺序。

用法：python3 build_package.py
输出：pcba-v1/manufacturing/package/（manifest.json 含全部文件 SHA256；不生成 Gerber）
边界：未获授权不下单、不付款；Gerber/钻孔/CPL/PCB STEP 因 PCB 未冻结而缺件（见 missing-items）
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent  # pcba-v1/manufacturing
BASE = HERE.parent                       # pcba-v1
ROOT = BASE.parents[2]                   # repo root (diy-lab-pcba)
OUT = HERE / "package"
ASM = BASE / "assembly"
ASM_OUT = ASM / "renders" / "assembly-g4"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def gen_manifest() -> dict:
    files = []
    kinds = {
        "netlist-evidence.net": "网表（PROTEL，真实导出）",
        "netlist-evidence.json": "网表语义证据（45+ 断言，自动生成）",
        "bom-evidence.csv": "BOM（真实导出，仅 J1/J3）",
        "eda-readback.json": "EDA 读回身份与 ERC 分类",
        "assembly-draft.json": "装配高度链/步骤元数据",
        "checks.json": "虚拟装机检查（STEP 实算）",
        "steps.json": "逐步装配路径验证结果",
        "receipt.json": "装配回执（输入/输出哈希绑定）",
        "assembly-dims.json": "装配尺寸注册表（来源/公差/可信度/实测状态）",
    }
    for name, kind in kinds.items():
        p = (ASM_OUT / name) if (ASM_OUT / name).is_file() else (BASE / name)
        if p.is_file():
            files.append({"path": rel(p), "kind": kind, "sha256": sha(p), "bytes": p.stat().st_size})
    for f in sorted(ASM_OUT.glob("*.step")):
        files.append({"path": rel(f), "kind": "零件 STEP", "sha256": sha(f), "bytes": f.stat().st_size})
    for f in sorted(ASM_OUT.glob("*.stl")):
        files.append({"path": rel(f), "kind": "零件 STL（3D 打印分件）", "sha256": sha(f), "bytes": f.stat().st_size})
    for f in [BASE / "pcb/draft/pcb-draft-r1.json", BASE / "pcb/draft/pcb-draft-r1.svg"]:
        if f.is_file():
            files.append({"path": rel(f), "kind": "PCB 布局草案（G3 参数化）", "sha256": sha(f), "bytes": f.stat().st_size})
    for f in sorted((BASE / "pcb/native").glob("*")):
        if f.is_file():
            files.append({"path": rel(f), "kind": "PCB 原生证据（G5 导出/截图/读回/官方 DXF）",
                          "sha256": sha(f), "bytes": f.stat().st_size})
    for f in [BASE / "pcb/pinmap-r1.json", BASE / "pcb/pinmap-r1.md",
              BASE / "pcb/netlist-consistency.json",
              BASE / "pcb/joint/pcb-cad-joint.json", BASE / "pcb/joint/pcb-cad-joint.md",
              BASE / "assembly/renders/assembly-g5/joint-model.FCStd"]:
        if f.is_file():
            files.append({"path": rel(f), "kind": "PCB↔CAD 联合证据（G5）", "sha256": sha(f),
                          "bytes": f.stat().st_size})
    for f in sorted((BASE / "pcb/quote-only").glob("*")):
        if f.is_file():
            files.append({"path": rel(f), "kind": "询价/DFM 候选（QUOTE ONLY）", "sha256": sha(f),
                          "bytes": f.stat().st_size})
    for f in sorted((HERE / "first-article").glob("*")):
        if f.is_file():
            files.append({"path": rel(f), "kind": "首件询价包（BOM/插件/工艺边/决策数据）", "sha256": sha(f),
                          "bytes": f.stat().st_size})
    page = ROOT / "workbench/web/manufacturing-decision.html"
    if page.is_file():
        files.append({"path": rel(page), "kind": "首件制造决策页", "sha256": sha(page),
                      "bytes": page.stat().st_size})
    fw = BASE / "firmware-hid"
    for name, kind in (("AgentButtonDeckHID.ino", "固件源码"),
                       ("build-evidence.json", "固件编译证据"),
                       ("compile-2026-11-28.txt", "固件编译日志")):
        p = fw / name
        if p.is_file():
            files.append({"path": rel(p), "kind": kind, "sha256": sha(p), "bytes": p.stat().st_size})
    # EDA 原生工程：本地文件夹工程（不复制，登记引用 + 原理图源哈希）
    eda_local = Path.home() / "Documents/LCEDA-Pro/projects/Space Buddy Deck R1/sch/Schematic1/P1.esch2"
    eda_ref = {"kind": "EDA 原生工程引用（云 uuid 4ab9e526… / 本地 .eprj3）",
               "local_folder": "~/Documents/LCEDA-Pro/projects/Space Buddy Deck R1/",
               "schematic_source_sha256": sha(eda_local) if eda_local.is_file() else None,
               "note": "工程二进制不复制进仓库；哈希绑定本地源用于可审查性"}
    manifest = {
        "package": "Space Buddy R1 · G4-1 制造评审包（不含 Gerber——PCB 未冻结）",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generated_by": "manufacturing/build_package.py",
        "version": {"pcb": "layout-draft-g5+mx", "cad": 4, "fw": "compiled-untested-1", "bom": "batch1-v3"},
        "eda_native_project": eda_ref,
        "files": files,
        "file_count": len(files),
        "total_bytes": sum(f["bytes"] for f in files),
        "missing": "见 missing-items.md（正式生产 Gerber/CPL 未放行；询价候选已真实导出）",
        "order_authorized": False,
    }
    return manifest


LETTER = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><title>Space Buddy R1 · 装配示意（G4-1）</title>
<style>body{{font:14px/1.5 system-ui,"PingFang SC",sans-serif;margin:18px;color:#222}}
h2{{font-size:16px}} .t{{color:#666;font-size:12px}}</style></head><body>
<h2>Space Buddy R1 · 装配示意（DRAFT-UNFROZEN · 非制造图 · 不用于下单）</h2>
{body}
<p class="t">本图由 build_package.py 从装配高度链与布局数据生成；全部尺寸未冻结。仅供参考评审。</p>
</body></html>
"""


def gen_assembly_drawing(draft: dict) -> str:
    z = draft["stack_chain"]
    svg_layers = [
        ("键帽 ×4（用户按压）", z["cap"], "#ffd45e"),
        ("轴体 ×4（工厂焊/插座）", [z["switch_top"] - 11.6, z["switch_top"]], "#8a5a44"),
        ("载板 62×73×1.6（工厂 SMT/插件焊）", z["carrier"], "#3a7d5c"),
        ("母排 ×2 × 8.5（工厂插件焊）", z["header"], "#c9a227"),
        ("DevKitC（用户插接）", z["dev_board"], "#3b6ea5"),
        ("底座 + M3 镶件 ×4（工厂镶件安装；用户拧 4 螺丝）", [0, 9.5], "#b7a4e3"),
        ("上壳（用户合盖）", [2.4, 32.4], "#fff9e9"),
    ]
    w, h = 760, 80 + 54 * len(svg_layers)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">',
         f'<rect width="{w}" height="{h}" fill="#fafafa"/>']
    y = 30
    for label, (z0, z1), color in svg_layers:
        s.append(f'<rect x="40" y="{y}" width="300" height="34" fill="{color}" stroke="#555" rx="3"/>')
        s.append(f'<text x="352" y="{y + 14}" font-size="13">{label}</text>')
        s.append(f'<text x="352" y="{y + 29}" font-size="11" fill="#666">z {round(z0,1)} → {round(z1,1)} mm</text>')
        y += 54
    s.append('</svg>')
    top = f"""<div style="display:grid;grid-template-columns:1fr 1fr;gap:18px">
<div><h3>俯视（键位与镶件）</h3>
<svg xmlns="http://www.w3.org/2000/svg" width="420" height="390">
<rect x="20" y="20" width="380" height="350" fill="#fff9e9" stroke="#555"/>
{''.join(f'<rect x="{210 + ix*165 - 55}" y="{195 + iy*165 - 55}" width="110" height="110" fill="#eee" stroke="#888"/>' for ix in (-1, 1) for iy in (-1, 1))}
{''.join(f'<circle cx="{210 + sx*120}" cy="{195 + sy*140}" r="9" fill="none" stroke="#b8860b" stroke-width="3"/>' for sx in (-1, 1) for sy in (-1, 1))}
<text x="30" y="385" font-size="11" fill="#666">圆形=M3×4×5 镶件位置（工厂安装）；方块=2×2 键区 33mm 间距（placeholder）</text>
</svg></div>
<div><h3>正视堆叠（高度链）</h3><svg xmlns="http://www.w3.org/2000/svg" width="420" height="390">{''.join(s[2:])}</svg></div>
</div><h3>装配顺序（用户视角）</h3><ol><li>工厂完成：载板 + 母排 + 轴体焊接、镶件压装、外壳打印</li>
<li>用户：DevKitC 插入载板母排（USB 朝前墙）</li><li>用户：组件放入底座</li><li>用户：底部拧 M3×20 螺丝 ×4</li>
<li>用户：压上键帽 ×4</li><li>用户：合上壳；插 USB 线开始使用</li></ol>"""
    return LETTER.format(body=top)


def gen_insert_map() -> dict:
    return {
        "service": "嘉立创 3D 打印镶件安装服务（official，2026-11-29 查证）",
        "spec": "M3×4×5（官方 8 型之一：OD 4.0、长 5.0；孔 Ø3.6×5 深；孔壁 ≥3.0；平区 ≥14×14）",
        "positions": [{"id": f"insert-{i+1}", "x": sx * 24.0, "y": sy * 28.0,
                        "hole_d": 3.6, "hole_depth": 5.0, "pad": [14.0, 14.0, 2.0],
                        "wall_check": "柱 Ø10 → 壁 (10−3.6)/2=3.2 ≥ 3.0 ✓"}
                       for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1)))],
        "screw": "M3×20 盘头，用户自下拧入（沉孔 Ø6.0×2.2）",
        "note": "M2.5 不在嘉立创镶件支持列表（仅 M3/M4/M5）——本轮已由 M2.5 改 M3 全套；位置图随单上传（2D PNG/PDF 要求）",
    }


def gen_docs(draft: dict, checks: dict) -> dict:
    M = checks["measured"]
    docs = {}
    docs["assembly-sequence.md"] = f"""# 装配顺序（G5，DRAFT-UNFROZEN）

按验证器逐步路径（0.5mm 保守采样，全部 0 干涉）排列：

| 步 | 操作 | 责任方 |
| --- | --- | --- |
| 工厂 | 载板 SMT/插件焊（母排 ×2、轴体 ×4 或热插拔座 ×4）、PCB AOI/飞针 | 嘉立创 |
| 工厂 | 底座打印 + M3×4×5 镶件 ×4 压装（随单位置图） | 嘉立创 3D 打印 |
| 工厂 | 上壳/键帽/底座打印（分件上传） | 嘉立创 3D 打印 |
| 用户 | DevKitC 插入载板母排（USB 朝前墙，丝印标注） | 用户（免焊插接） |
| 用户 | 组件放入底座，底部拧 M3×20 ×4（PH1） | 用户 |
| 用户 | 压键帽 ×4；合上壳 | 用户 |
| 用户 | 插 USB 线 | 用户 |

验证依据：steps.json（S1–S13 全部 pass）+ checks.json + receipt.json；G5 联合检查见 pcb/joint/pcb-cad-joint.json。
儿童场景：装配、通电、检查由成人完成（非玩具认证产品）。
"""
    docs["procurement-notes.md"] = f"""# 采购与工艺备注（不构成下单授权）

- 轴体路线比较见 [../switch-route-comparison.md](../switch-route-comparison.md)（A 工厂直焊 vs B 热插拔座）
- 母排：BX-PM2.54-1-22PY（C18078140），底面插件焊——DFM 待厂家书面确认（见 factory-inquiry.md）
- 镶件：M3×4×5（嘉立创服务，M2.5 不支持）；螺丝 M3×20 ×4（标准件）
- 打印材料/颜色清单见 process-color-list.md；分件上传，不得整机当单件打印
- 任何报价/交期以厂家书面回复为准；未获负责人授权前不下单不付款
"""
    # DFM 自检报告
    clr = M["clearances"]
    tol = M["tolerance_tables"]
    release = M.get("release_blockers", [])
    docs["dfm-report.md"] = f"""# DFM 自检报告（G5；官方 DFM 工具待 Gerber）

## 已通过（机器验证）
- 虚拟装机检查 checks.json: **{'OK' if checks['ok'] else 'FAILED'}**（29 零件 / 405 对静态干涉=0 / 13 步装配+拆卸路径 / 键帽全区间行程+偏心 / 孔阵 / 焊脚避让 / 反插几何阻断）
- **G5 原生 PCB**：44 个母排焊盘与官方 DevKitC-1 v1.1 DXF 逐针对应（最大偏差 0.041mil）；DRC 0 error；保存→关闭→重开读回一致；原理图-PCB-固件 GPIO4–7/GND 一致
- **G5 PCB↔CAD 联合检查 10/10**：真实板框 61.951×71.959×1.600mm、44 孔零漂移、4×Ø3.6 安装孔、母排塑体 2.5×55.89×8.5/针脚 +1.6、支撑板 44×Ø2.5 避让全部对齐
- 最小间隙（STEP 实算）：DevKitC→底座 {clr.get('devkitc_to_base')}mm；键帽→壳体 {clr.get('cap_to_body')}mm；载板→内壁 {clr.get('carrier_to_body')}mm；插头→壳体 {clr.get('plug_to_body')}mm
- 公差最坏情况：载板-内腔 {tol['carrier_to_case']['worst_per_side']}mm（{tol['carrier_to_case']['verdict']}）；键帽孔 {tol['cap_hole']['worst_per_side']}mm（{tol['cap_hole']['verdict']}）
- 制造放行阻断项（FAIL/UNKNOWN，{len(release)} 项）：{'; '.join(release)}

## 未通过/风险项（必须处理）
- **USB 插头对中裕量**：名义 {tol['usb_plug_alignment']['nominal_margin_mm']}mm < 公差和 {tol['usb_plug_alignment']['tol_sum_contributors_mm']}mm → 最坏为负；对策：开孔 +1mm 或竖向可调安装（待实物实测后定）
- **螺丝位置堆叠**：径向 0.2mm < 位置误差 0.25mm → 载板过孔建议 Ø3.6（装配图已注）
- Monte Carlo（假设分布）：USB 对中失败率 {M['monte_carlo']['usb_alignment_fail_rate']*100:.1f}%、键帽侧向过盈率 {M['monte_carlo']['keycap_side_interference_rate']*100:.1f}% —— 分布未实测，仅敏感度探索
- 母排底面插件焊、镶件安装、热插拔座（如选 B）均待厂家书面确认
- **针脚/支撑板顺序**：原生 STEP 显示母排针脚高出版面 1.6mm > 支撑板 1.5mm；Ø2.5 过孔可容纳，但焊接必须在支撑板之前完成（见询问单第 3 条）

## 待办
- 轴体定档后补齐四个轴区焊盘/走线，再冻结 PCB
- PCB 冻结后：嘉立创官方 DFM（jlc-dfm.com，需 Gerber/源文件）完整检查
- 小样实测：键帽十字孔 / 轴体定位 / USB 开口 / 螺母孔（见 reliability-matrix.md）
"""
    docs["factory-inquiry.md"] = """# 嘉立创制造咨询（可直接提交 · G5+ · 2026-11-29）

致嘉立创（PCB/PCBA + 3D 打印）：
本单为首件样机（1–5 件），非量产；PCB 为原生布局草案（物理 DRC 0；1 条原理图 Footprint 同步提示；未冻结，静音轴 SKU 待定）。
请逐条书面回复（1–10），未回复项本团队保持 UNKNOWN，不据此下单。

**随附材料（可上传/邮件）**
1. `pcb/native/pcb-layout-top.png` —— 嘉立创 EDA 原生布局截图（顶层视角）
2. `pcb/native/space-buddy-carrier-r1.step` —— PCB 3D（含两枚母排模型）
3. `pcb/pinmap-r1.md` —— 44 针官方映射与坐标
4. `manufacturing/package/assembly-drawing.html` —— 装配示意（高度链/键位/镶件）
5. `manufacturing/package/insert-map.json` —— M3 镶件位置图数据
6. `manufacturing/package/process-color-list.md` —— 分件材料/颜色
7. `pcb/quote-only/space-buddy-r1-quote-gerber.zip` —— 询价候选 Gerber+钻孔
8. `pcb/quote-only/space-buddy-r1-quote-cpl.csv` —— CPL（含 K1–K4 THT 坐标）
9. `manufacturing/first-article/panel-spec.svg` —— 62×72 + 5mm 工艺边 → 72×72
10. `manufacturing/first-article/quote-request.md` —— 首件询价函（含价格空表）

## PCB / PCBA（本轮已有原生布局草案，可附截图/STEP）
0. 载板：2 层 FR4 1.6mm，成品 62×72mm；44×Ø1.05 插件孔、4×Ø3.6 非金属化安装孔、底面 2×1×22P 母排、顶面 4×MX 5-pin（2 电气脚+3 定位槽）。物理 DRC 0。
0b. **尺寸/拼板**：62mm 宽低于标准型 SMT 70mm 下限。拟左右各加 5mm 可去除工艺边 → 72×72，V-cut/邮票孔，4×Mark Ø1.0（3.85mm 边距，一个错 5mm）+4×定位孔 Ø2.0。请确认可接、去料方式与报价；成品尺寸不得改变。
0c. 代采优先：母排 C18078140、静音 MX 5-pin 轴（Boba U4/Lichicx，4+2 备）、M3×4×5 嵌件、M3×30 螺丝。**ESP32-S3-DevKitC-1 N8R8 v1.1 预焊排针是完整模块（非贴片芯片）**，能否代购、随 PCBA 一起交付或由装配商采购？
1. 1×22P 2.54 母排（BX-PM2.54-1-22PY）采用**板底插件焊**（元件在底面、焊盘面过波峰）是否可承接？如需波峰治具请报价。
2. 四键机械轴：路线 A 直焊 MX 5-pin 轴（本板已按 SW-TH_MX1A-11NW 库封装布线）与路线 B 焊 Kailh 热插拔座（LCSC C9900013508 / CPG151101S11，需另版封装），两条路线分别报价与交期？
3. 客供料（轴/热插拔座）邮寄通道与贴装费规则。
3b. **焊接顺序**：母排针脚在载板顶面高 1.6mm，而轴支撑板厚 1.5mm（Ø2.5 过孔避让）。请确认先焊母排→再装支撑板→最后焊轴体的顺序与治具；若贵司要求支撑板一体回流，请说明可行工艺。
3c. 板底母排塑体高 8.5mm，过波峰/回流时如何保护塑体与防止浮高？
4. 板厚 1.6±0.16、母排塑高 8.5 的实际来料公差可否书面确认？
5. 能否提供：AOI/飞针电测（含短路/开路）、上电功能测试（四键 F13–F16）？测试点建议见电测说明。
5b. **烧录**：PCBA programming service 只支持板上芯片；本机为 DevKitC 完整模块。能否在整机装配后用 USB 烧录 HEX/BIN 并做四键功能测试？若不能，请明确转交装配商。
5c. 能否承接**整机试装**（载板+母排+轴+支撑板+外壳+键帽+嵌件+DevKitC）？请报 1 台与 1–5 台价格/交期。

## 3D 打印
6. 镶件安装服务确认：M3×4×5 ×4 处（官方孔 Ø3.6×7、设计孔深 7.7；壁 3.2、平区 14×14，位置图随单）。
7. 材料与颜色：上壳奶油白、底座薰衣草紫、键帽四色（见 process-color-list.md）；SLA/FDM 建议与公差。
8. 分件上传确认：上壳/底座/键帽 ×4 分件打印。

## 试装
9. 能否承接**试装 + 功能测试**（含镶件、插件焊、四键点按）？报价与交期。
10. 报价前提：本单为样机首件，非量产；请给出单件报价与 1–5 件小批报价。
"""
    docs["missing-items.md"] = """# 缺件报告（制造包不完整项）

| 缺件 | 原因 | 前置条件 |
| --- | --- | --- |
| 正式 Gerber / 钻孔 | 询价候选已导出（pcb/quote-only/*.zip），但未冻结、未获生产授权 | 厂家 DFM + 冻结 + 授权 |
| 正式 CPL / 坐标 | 询价候选已导出（含 K1–K4 THT 坐标）；插件焊顺序待确认 | 同上 |
| PCB STEP | ✅ 已导出并归档：pcb/native/space-buddy-carrier-r1.step（6.3MB，含 4 个 MX 3D 体；QUOTE ONLY） | — |
| 官方 DFM 报告（jlc-dfm.com） | 需 Gerber/源文件上传 | Gerber 生成后 |
| 报价 / 交期 | 需厂家回复 factory-inquiry.md | 厂家书面回复 |
| 四项首件小样 | 键帽十字孔/嵌件柱/轴脚-支撑板/USB 双孔通道 | 负责人授权试印 |
| 固件烧录与功能实测 | 需 DevKitC 到货 | 实物 |
| 轴区焊盘/布线 | 轴体 SKU 未定档 | 样轴定档 |
"""
    docs["process-color-list.md"] = """# 工艺与颜色清单

| 零件 | 工艺 | 颜色 |
| --- | --- | --- |
| 上壳 | 3D 打印（SLA/FDM 待厂家建议） | 奶油白 #fff9e9 |
| 底座 | 3D 打印 | 薰衣草紫 #b7a4e3 |
| 键帽 ×4 | 3D 打印 | 珊瑚橙 #ff8f7a / 星空蓝 #6f9cdf / 薄荷绿 #8ad9b2 / 暖黄 #ffd45e |
| 载板 PCB | 1.6mm FR4（嘉立创标准） | 绿色（标准） |
| 母排 ×2 | 直插插座 8.5mm | 黑色 |
| 螺丝 ×4 | M3×20 盘头 | 镀镍 |
| 镶件 ×4 | M3×4×5（工厂压装） | 黄铜 |

分件上传，禁止整机当单件打印。宇航员浮雕在上壳正面（G2-3 版）。
"""
    docs["reliability-matrix.md"] = """# 电气与实物可靠性矩阵（G4-1）

| 项目 | 级别 | 状态 |
| --- | --- | --- |
| 原理图网表断言（GPIO/GND/隔离） | 软件 | ✅ 52 项全过（eda-assert-netlist.py） |
| ERC 0 error | 软件 | ✅（2 组预期浮动，逐引脚分类） |
| PCB DRC | 软件 | ✅ 物理 0；1 条原理图 Footprint 同步提示（headless API） |
| 原理图↔PCB↔固件一致性 | 软件 | ✅ 独立审计 13/13（PROTEL 引脚+焊盘坐标/网络+GPIO 映射） |
| PCB↔CAD 几何一致性 | 软件 | ✅ 11/11（真实 STEP 含 4 个 MX 3D 体） |
| PCB 工程可恢复 | 软件 | ✅ 保存→关闭→重开读回一致（哈希相同） |
| GPIO↔固件映射（K1–K4/F13–F16） | 软件 | ✅ check_firmware_mapping.py |
| 开机按住不误触发 | 软件+实物 | ✅ 代码级（初态=digitalRead）；⏳ 实物 |
| 去抖/连按 | 软件+实物 | ✅ 代码级（35ms）；⏳ 实物 |
| 多键同时按压 | 软件+实物 | ✅ 代码级（逐键独立状态）；⏳ 实物 |
| USB HID 枚举/重插恢复 | 软件+实物 | ✅ 代码级（USB.begin）；⏳ 实物 |
| PCB 短路/开路 | 工厂 | ⏳ 待厂家 AOI/飞针（询问单第 5 条） |
| 反插防护 | 设计+工厂 | ⚠️ 针位不对称使旋转/错行最小错位 0.30mm > 可插入 0.23mm；仍靠丝印+装配图+出厂电测 |
| 裸露尖锐焊点 | 设计 | ⚠️ 母排焊脚位于载板底面（8.5mm 间隙内）；建议选用短脚或过孔封边——DFM 待确认 |
| 键帽/小件固定 | 实物 | ⏳ 样轴摩擦配合实测 |

**儿童场景**：实际使用前由成人完成装配、检查与测试；本原型不是儿童玩具安全认证产品。
"""
    return docs


def gen_switch_route_doc() -> str:
    return """# 机械轴装配路线比较（A 直焊 vs B 热插拔座）——G4-1

不擅自冻结；以下区分【已核实】与【待确认】。

| 维度 | A 嘉立创直焊机械轴 | B 工厂焊热插拔座 + 用户插轴 |
| --- | --- | --- |
| 用户焊接 | 无（工厂焊） | 无（用户仅插拔）✅ 均满足零焊接 |
| 可维修性 | 差（换轴需拆焊） | 好（直接拔插） |
| 成本 | 低（无座） | +座成本（待报价） |
| 高度影响 | 基准 | 轴位上移 ≈2.2mm（已入样机参数，H=30 仍容纳） |
| 可靠性风险 | 焊点可靠、成熟 | 座簧片接触长期可靠性依赖座质量；客供料渠道/真伪 |
| 制造风险 | 波峰焊轴体（塑料件）工艺需 DFM 确认 | 座体小件贴装/插件焊 + 客供料规则待确认 |
| SKU【待确认】 | 最终样轴（Boba U4 或替代）未定 | Kailh CPG151101S11（LCSC/Kailh 页面本轮不可达，需客服确认编号与焊盘） |

**倾向性建议（不冻结）**：定档样轴后优先走 **B（热插拔座）**——维修性对“用户免焊接”产品价值最大，且高度余量已验证；若厂家对客供料/小件焊接不支持或座价过高，回落 A。两条路线均不改变本样机的用户操作（插接+螺丝）。
"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    draft = json.loads((ASM_OUT / "assembly-draft.json").read_text())
    checks = json.loads((ASM_OUT / "checks.json").read_text())
    manifest = gen_manifest()
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
    (OUT / "assembly-drawing.html").write_text(gen_assembly_drawing(draft))
    (OUT / "insert-map.json").write_text(json.dumps(gen_insert_map(), ensure_ascii=False, indent=1) + "\n")
    for name, body in gen_docs(draft, checks).items():
        (OUT / name).write_text(body)
    (BASE / "switch-route-comparison.md").write_text(gen_switch_route_doc())
    print(f"package written: {manifest['file_count']} files, {manifest['total_bytes']} bytes")
    print("docs:", sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
