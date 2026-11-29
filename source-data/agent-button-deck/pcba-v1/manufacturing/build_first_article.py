#!/usr/bin/env python3
"""First-article quote pack for Space Buddy R1 (JLC + EMS routes).

Generates: complete BOM, THT insertion list, panel/process-edge spec, and the
single manufacturing-decision page under workbench/web/. Prices that are not
officially quoted remain UNKNOWN; no order/payment/external sharing happens.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent                 # manufacturing
BASE = HERE.parent                                      # pcba-v1
ROOT = BASE.parents[2]
OUT = HERE / "first-article"
OUT.mkdir(parents=True, exist_ok=True)
RB = json.loads((BASE / "pcb/native/pcb-readback.json").read_text(encoding="utf-8"))

BOM = [
    # ref, qty, part, package/footprint, source, price_status, note
    ("PCB1", 1, "Space Buddy R1 载板（2 层 FR4 1.6mm，62×72）", "Gerber/钻孔见 quote-only",
     "嘉立创 PCB（标准型，需 5mm 工艺边/拼板）", "待报价", "询价候选，未冻结；DRC 物理 0，1 条原理图 Footprint 同步提示"),
    ("J1,J3", 2, "BX-PM2.54-1-22PY 1×22P 2.54 母排", "HDR-TH_22P-P2.54-V-F",
     "LCSC C18078140（嘉立创现货/代采）", "待报价", "底面插件焊；塑高 8.5，针脚 +1.6"),
    ("K1–K4", 4, "静音段落 MX 5-pin 机械轴（Boba U4 或 Lichicx Orange Silent）", "SW-TH_MX1A-11NW（MX 标准 5 脚）",
     "代采/客供（Boba U4 10 颗 $6.50/包；Lichicx 18 颗 $6.84/$5.47）", "已知参考价，运费/到手价待结算", "SKU 未定档；5-pin 与针长需实物确认"),
    ("U1", 1, "ESP32-S3-DevKitC-1 N8R8 v1.1 预焊排针（双 Micro-USB）", "25.4×62.74 模块",
     "AliExpress/淘宝/嘉立创代购待确认", "≈$13–17（页面价）", "完整模块，不是贴片芯片；插接+USB 烧录"),
    ("M3 inserts", 4, "M3×4×5 黄铜嵌件", "Ø3.6×7 孔，14×14 平区", "嘉立创 3D 打印镶件服务", "¥5/件（≤10 件档）", "官方仅 M3/M4/M5；壁≥3.0，平区≥14×14"),
    ("M3 screws", 4, "M3×30 盘头（GB/T 818）", "Ø5.5 头×2.0，杆 Ø3.0×28", "立创商城/标准件", "≈¥0.2/颗", "用户自下拧入"),
    ("Shell/base", 1, "上壳+底座（宇航员浮雕，分色）", "SLA 树脂（±0.2mm/0.3%）", "嘉立创 3D 打印定制", "待实时报价", "奶油白/薰衣草紫；分件上传"),
    ("Keycaps", 4, "2×2 键帽（珊瑚橙/星空蓝/薄荷绿/暖黄）", "SLA 树脂，十字孔 4.5×1.3", "嘉立创 3D 打印定制", "待实时报价", "需 C1 小样校准十字孔"),
    ("Plate", 1, "1.5mm 轴支撑/定位板（60×70，44×Ø2.5）", "SLA/FDM 或 FR4", "嘉立创/EMS", "待报价", "针脚 1.6 > 1.5，必须先焊母排再装板"),
    ("Hot-swap option", 0, "Kailh CPG151101S11 热插拔座（路线 B 备选）", "TH_L11.0-W5.9-KS-2P02B01-01 / LCSC C9900013508",
     "LCSC（若选 B 需改 PCB 封装）", "待报价", "当前板为直焊 MX；B 路线需另版，不纳入本报价"),
]
with (OUT / "complete-bom.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["Ref", "Qty", "Part", "Footprint/Spec", "Source", "Price status", "Note"])
    w.writerows(BOM)

# THT insertion list (factory hand/wave/selective solder)
INSERT = [
    ("J1", 11.43, -1.97, 270.0, "B", "1×22P 母排", "底面插件；pin1 在后侧，塑体高 8.5"),
    ("J3", -11.43, -1.97, 270.0, "B", "1×22P 母排", "底面插件；pin1 在后侧"),
    ("K1", -21.11, -14.50, 0.0, "T", "MX 5-pin", "左前；pin1→GPIO4，pin2→GND"),
    ("K2", 21.11, -14.50, 180.0, "T", "MX 5-pin", "右前；pin1→GPIO5，pin2→GND"),
    ("K3", -21.11, 14.50, 0.0, "T", "MX 5-pin", "左后；pin1→GPIO6，pin2→GND"),
    ("K4", 21.11, 14.50, 180.0, "T", "MX 5-pin", "右后；pin1→GPIO7，pin2→GND"),
]
with (OUT / "tht-insertion.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "X_mm", "Y_mm", "Rotation_deg", "Side", "Type", "Net/note"])
    w.writerows(INSERT)

PANEL = """<svg xmlns="http://www.w3.org/2000/svg" width="820" height="820" viewBox="-50 -50 820 820">
<rect width="820" height="820" fill="#f7f7f4"/>
<!-- panel 72x72 at 10 px/mm -->
<rect x="40" y="40" width="720" height="720" fill="#dfe9df" stroke="#2f6b45" stroke-width="2"/>
<!-- board 62x72 centered -->
<rect x="90" y="40" width="620" height="720" fill="#f2f7f2" stroke="#7a3fb0" stroke-width="2"/>
<line x1="90" y1="40" x2="90" y2="760" stroke="#b03a2e" stroke-width="2" stroke-dasharray="12 8"/>
<line x1="710" y1="40" x2="710" y2="760" stroke="#b03a2e" stroke-width="2" stroke-dasharray="12 8"/>
<!-- rails marked as breakaway 5mm -->
<text x="55" y="30" font-size="14" fill="#333">5mm 工艺边（可去除）</text>
<text x="590" y="30" font-size="14" fill="#333">5mm 工艺边（可去除）</text>
<!-- Mark points: 1mm dia, centers 3.85 from panel edge, one offset 5mm -->
{marks}
<!-- locating holes 2mm, one offset 5mm -->
{holes}
<text x="60" y="790" font-size="15" fill="#222">Panel: 72×72mm · Board: 62×72mm · V-cut at x=31/41mm (board edge) · Mark Ø1.0 · Locating Ø2.0</text>
<text x="60" y="812" font-size="13" fill="#555">QUOTE/DFM ONLY — not a released production panel. JLC to confirm V-cut/stamp and rail removal.</text>
</svg>
"""
marks = []
for x in (40 + 38.5, 760 - 38.5):
    for y in (40 + 38.5, 760 - 38.5):
        marks.append(f'<circle cx="{x}" cy="{y}" r="10" fill="#111"/>')
# offset one mark by 5mm to prevent misalignment
marks[-1] = '<circle cx="716.5" cy="716.5" r="10" fill="#111"/>'
holes = []
for x in (40 + 25, 760 - 25):
    for y in (40 + 25, 760 - 25):
        holes.append(f'<circle cx="{x}" cy="{y}" r="20" fill="none" stroke="#111" stroke-width="3"/>')
holes[-1] = '<circle cx="710" cy="710" r="20" fill="none" stroke="#111" stroke-width="3"/>'
(OUT / "panel-spec.svg").write_text(PANEL.format(marks="\n".join(marks), holes="\n".join(holes)))
(OUT / "panel-spec.md").write_text("""# 工艺边/拼板规格（询价/DFM 用，未放行）

- 成品载板：62×72mm，R3 圆角；**不改变最终尺寸/外观**。
- 标准型 SMT 公开下限 70×70mm，故加 **左右各 5mm 可去除工艺边** → 拼板 72×72mm。
- V-cut（或邮票孔）在板边 x=±31mm；工艺边去料后即为成品 62×72。
- 工艺边覆铜；4 个 Mark Ø1.0mm，中心距拼板外缘 3.85mm，其中一个错位 5mm。
- 4 个定位孔 Ø2.0mm，其中一个错位 5mm。
- 元件距板边 <3mm 的区域（左右键区外沿约 2.1mm）由工艺边覆盖；波峰焊需 >5mm，若走波峰请工厂确认夹具/选择性焊。
- 拼板方式、V-cut/邮票孔、去料方向由嘉立创工艺工程师书面确认；本图仅询价/DFM，不是生产放行图。
""")

decision = {
    "project": "Space Buddy R1 · 首件制造决策",
    "generated_at": "2026-11-29",
    "appearance": {"viewer": "/g4-assembly-viewer.html", "case_viewer": "/case-r1-viewer.html",
                   "note": "宇航员浮雕/四色键帽/奶油白+薰衣草紫外壳保持 G2-3；未重设计外观"},
    "delivery_forms": [
        {"id": "A", "name": "整机成品", "content": "PCB+母排+轴+外壳+键帽+嵌件+DevKitC，工厂烧录/四键测试/整机试装",
         "status": "优先争取；嘉立创是否承接整机装配 UNKNOWN，需 EMS/装配商"},
        {"id": "B", "name": "免焊套件", "content": "工厂完成 PCB/焊接/打印/嵌件；用户仅插 DevKitC、压键帽、拧 4 螺丝",
         "status": "保底；用户零焊接"},
    ],
    "cost_rows": [
        {"item": "PCB 制板（2 层 FR4 1.6mm，≤10×10cm）", "known": "¥0（免费打样）", "note": "官方每月 2 张免费额度 ×5 片/次，≤10×10cm，1–4 层板；需嘉立创下单助手；免费券 30 天有效"},
        {"item": "PCB 制板（超免费额度）", "known": "≈¥29/5 片（10×10cm 参考价）", "note": "超出免费额度后按尺寸/数量计价；72×72 在免费尺寸内"},
        {"item": "手焊（母排 44 脚 + 轴 8 脚 = 52 焊点）", "known": "¥20 工程 + 52×¥0.2 = ¥30.4", "note": "官方手焊服务；双面插件顺序需工艺确认"},
        {"item": "SMT 贴片（如走标准型）", "known": "¥50 工程 + ¥0.01/焊点 + 钢网免费", "note": "经济型 50 元起贴；本板无 SMD 件，可能不走 SMT"},
        {"item": "3D 打印（壳+底座+键帽×4+支撑板）", "known": "实时计价（估 ¥50–150）", "note": "SLA ±0.2mm/0.3%，48h 标准；上传模型后即时出价"},
        {"item": "M3 嵌件 ×4", "known": "¥20（¥5/件，≤10 件档）", "note": "官方价目；孔 3.6×7、壁≥3.0、平区 14×14"},
        {"item": "M3×30 螺丝 ×4", "known": "≈¥1", "note": "标准件代采"},
        {"item": "母排 C18078140 ×2", "known": None, "note": "LCSC 现货/代采；按实际成交价"},
        {"item": "静音轴 ×6（4 用 2 备）", "known": "Boba U4 $6.50/10 颗；Lichicx $6.84/18 颗", "note": "2026-11-29 搜索摘要；到手价待结算"},
        {"item": "DevKitC-1 N8R8 ×1", "known": "≈$13–17", "note": "AliExpress 页面价"},
        {"item": "烧录（DevKitC 模块 USB）", "known": "≈$8 工程 + $8/小时", "note": "JLC PCBA 仅支持板上芯片；模块烧录需装配商"},
        {"item": "功能测试 FCT", "known": "≈$16 工程 + $8/小时", "note": "标准 PCBA；需测试步骤/治具"},
        {"item": "拼板费", "known": "¥30/款（如需嘉立创代拼）", "note": "常规矩形板 V-cut；自制工艺边可免"},
    ],
    "scope_rows": [
        {"party": "嘉立创 PCB/SMT", "can": "2 层 1.6mm、双面 SMT、插件、代采、AOI/SPI/波峰；**免费打样**（每月 2 次×5 片 ≤10×10cm）", "unknown": "底面母排+顶面轴双面插件顺序/夹具；62×72 需工艺边；模块代购/整机装配"},
        {"party": "嘉立创 3D 打印", "can": "SLA ±0.2mm/0.3%、48h、M3 嵌件、分色（待报价）", "unknown": "具体树脂/颜色/公差书面值"},
        {"party": "嘉立创 烧录/测试", "can": "PCBA 板上芯片 HEX/BIN、FCT（客户方案）", "unknown": "DevKitC 完整模块不支持板上烧录"},
        {"party": "盈创力 EMS（候选）", "can": "1 片起、代购、SMT/THT、组装、烧录、FCT；无外壳", "unknown": "1 台报价/MOQ/交期；外壳需另配"},
        {"party": "Wellspcba（候选）", "can": "广告称 1–5 台、代购、SMT/DIP、机械/外壳组装、烧录测试", "unknown": "官网宣传未验证；报价/资质需书面"},
        {"party": "Chinapcbone", "can": "—", "unknown": "证书过期，页面不可达；本轮不采用"},
    ],
    "blockers": [
        {"id": "cap_stem", "item": "键帽十字孔与轴配合", "evidence": "Cherry MX 公称十字 4.1×1.1；键帽孔 4.5×1.3；最坏过盈 −0.1（G4 公差）", "status": "UNKNOWN 待 C1 小样/厂家实测"},
        {"id": "usb", "item": "USB 对中/插拔空间", "evidence": "官方 8.00mm 突出、板宽 25.4；USB 中心距 12.5 为图纸估读", "status": "UNKNOWN 待 DevKitC 实物/厂家"},
        {"id": "insert", "item": "M3 嵌件最小壁厚", "evidence": "官方壁≥3.0、平区 14×14、孔 3.6×7；设计壁 3.2/平区 14×14/孔 7.7", "status": "纸面合规，待打印+压装试样"},
        {"id": "tail", "item": "机械轴焊脚有效长度", "evidence": "MX 针长未在公开 datasheet 给数值；支撑板 1.5 + PCB 1.6", "status": "UNKNOWN 待样轴/工厂测量"},
    ],
    "needs_user": [
        "确认外观（G2-3 宇航员浮雕/四色键帽）",
        "选择轴体：Boba U4 或 Lichicx Orange Silent（影响 BOM/代购）",
        "批准 5mm 工艺边/72×72 拼板方案",
        "授权向嘉立创/EMS 发送非公开工程资料（Gerber/STEP/BOM）",
        "审核报价后付款；在此之前不下单/不付款/不外发",
    ],
    "authorization": {"order": False, "payment": False, "external_share": False, "production_release": False},
}
(OUT / "decision.json").write_text(json.dumps(decision, ensure_ascii=False, indent=1) + "\n")

# Decision page (single static page served by the workbench)
rows_cost = "".join(
    f"<tr><td>{r['item']}</td><td>{r['known'] or '<b>UNKNOWN / 待报价</b>'}</td><td>{r['note']}</td></tr>"
    for r in decision["cost_rows"])
rows_scope = "".join(
    f"<tr><td>{r['party']}</td><td>{r['can']}</td><td>{r['unknown']}</td></tr>"
    for r in decision["scope_rows"])
rows_block = "".join(
    f"<tr><td>{b['item']}</td><td>{b['evidence']}</td><td class='hold'>{b['status']}</td></tr>"
    for b in decision["blockers"])
rows_bom = "".join(
    f"<tr><td>{b[0]}</td><td>{b[1]}</td><td>{b[2]}</td><td>{b[4]}</td><td>{b[5]}</td></tr>"
    for b in BOM if b[1])
needs = "".join(f"<li>{x}</li>" for x in decision["needs_user"])
page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Space Buddy R1 · 首件制造决策</title>
<style>
:root{{--ink:#1d2a22;--muted:#5e6b62;--line:#d7ded7;--bg:#f6f7f3;--card:#fff;--green:#2f6b45;--amber:#9a6a00}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"PingFang SC",sans-serif}}
.wrap{{max-width:1120px;margin:0 auto;padding:28px 20px 60px}}h1{{font-size:28px;margin:4px 0 6px}}h2{{font-size:19px;margin:28px 0 10px}}
.sub{{color:var(--muted)}}.badge{{display:inline-block;padding:3px 9px;border-radius:99px;background:#fff3dd;color:var(--amber);font-size:12px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:12px 0}}
table{{width:100%;border-collapse:collapse;font-size:14px}}th,td{{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-weight:600;background:#fafbf8}}.hold{{color:var(--amber);font-weight:600}}.ok{{color:var(--green);font-weight:600}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}@media(max-width:760px){{.grid{{grid-template-columns:1fr}}.wrap{{padding:18px 14px;width:100%;overflow-x:hidden}}h1{{font-size:22px}}
.card{{overflow-x:auto}}table{{min-width:640px;font-size:13px}}.hero{{display:block}}.hero .preview{{width:100%;max-width:100%;margin-bottom:12px}}}}
.hero{{display:flex;gap:18px;align-items:center;flex-wrap:wrap}}.hero .preview{{width:260px;height:180px;border-radius:12px;background:linear-gradient(135deg,#e8efe6,#f7f3ff);display:flex;align-items:center;justify-content:center;color:var(--muted);text-align:center;border:1px solid var(--line)}}
a{{color:var(--green)}}.warn{{background:#fff7e6;border:1px solid #f0d59a;padding:12px 14px;border-radius:12px}}
</style></head><body><div class="wrap">
<span class="badge">询价 / DFM 候选 · 未下单 · 未付款 · 未外发</span>
<h1>Space Buddy R1 · 首件制造决策</h1>
<p class="sub">目标：由嘉立创/专业装配商完成采购、制板、焊接、打印、嵌件、试装、烧录与测试；你只确认外观、审核报价、付款，然后收到成品或免焊套件。</p>
<div class="card hero"><div class="preview">宇航员外观保持 G2-3<br>（打开可旋转模型）</div><div>
<p><b>外观：</b>奶油白上壳 + 薰衣草紫底座 + 四色键帽；宇航员浮雕不变。<br>
<a href="{decision['appearance']['viewer']}">打开整机可旋转模型</a> · <a href="{decision['appearance']['case_viewer']}">打开外壳视图</a></p>
<p><b>交付形态：</b>A 整机成品（优先争取） / B 免焊套件（保底）。两种都不需要你焊接。</p>
<p><b>当前结论：</b>PCB 物理 DRC 0；44 针/4 轴/GPIO‑固件映射通过；但<b>报价、代购、插件焊顺序、整机装配、烧录测试</b>仍须厂家书面回复。未回复项一律 UNKNOWN。</p></div></div>

<h2>1. 厂家实际承接范围（官网核实 2026-11-29，不等于接单承诺）</h2><div class="card"><table><tr><th>承接方</th><th>公开可做</th><th>待书面确认 / 不可假设</th></tr>{rows_scope}</table></div>

<h2>2. 完整物料清单（报价用）</h2><div class="card"><table><tr><th>位号</th><th>数量</th><th>物料</th><th>来源</th><th>价格状态</th></tr>{rows_bom}</table>
<p class="sub">完整 CSV：<a href="./manufacturing/complete-bom.csv">complete-bom.csv</a>（工作台服务器根目录不同时，用仓库路径打开）。未列价格的物料必须在报价单中补齐。</p></div>

<h2>3. 费用（已知价目 + 待报价）</h2><div class="card"><table><tr><th>项目</th><th>已知</th><th>说明</th></tr>{rows_cost}</table>
<p><b>已知固定费：PCB ¥0（免费打样）→ 超额 ¥29 + 手焊 ¥30.4 + 嵌件 ¥20 + 螺丝 ¥1 ≈ ¥51–81</b>（不含代采件、3D 打印、烧录测试与运费）。3D 打印上传模型后即时出价；代采件（母排/轴/模块）按厂家实际成交价。</p>
<p><b>总估：¥50–300</b>（取决于是否用免费打样、3D 打印材质/颜色、是否走整机装配）。需厂家报价单确认。</p></div>

<h2>4. 四项首件阻断（禁止用占位尺寸冻结）</h2><div class="card"><table><tr><th>项目</th><th>现有依据</th><th>状态</th></tr>{rows_block}</table></div>

<h2>5. 工艺边 / 拼板（不改变成品 62×72）</h2><div class="card"><p>标准型 SMT 公开下限 70×70mm；在左右各加 <b>5mm 可去除工艺边</b> → 拼板 72×72，V‑cut/邮票孔去料后仍是 62×72。4×Mark Ø1.0、4×定位孔 Ø2.0。详见
<a href="./manufacturing/panel-spec.svg">panel-spec.svg</a>。</p>
<p class="warn">工艺边、V‑cut、双面插件焊顺序、塑料轴耐温/夹具，须嘉立创工艺工程师书面确认；未确认前不导出“正式生产”文件。</p></div>

<h2>6. 制造资料（询价/DFM 候选）</h2><div class="card"><ul>
<li>Gerber + 钻孔 + 飞针 JSON：<a href="./manufacturing/space-buddy-r1-quote-gerber.zip">space-buddy-r1-quote-gerber.zip</a></li>
<li>CPL（含 K1–K4 THT 坐标）：<a href="./manufacturing/space-buddy-r1-quote-cpl.csv">space-buddy-r1-quote-cpl.csv</a></li>
<li>BOM（EDA 导出仅 J1/J3；完整 BOM 见上）：<a href="./manufacturing/space-buddy-r1-quote-bom-eda.csv">space-buddy-r1-quote-bom-eda.csv</a></li>
<li>PCB 原生工程/STEP：<code>pcb/native/space-buddy-carrier-r1.epcb2</code> / <code>.step</code></li>
<li>分件 STEP/STL、嵌件图、装配图：<code>assembly/renders/assembly-g4/</code>、<code>manufacturing/package/</code></li>
<li>烧录固件与四键测试说明：<code>firmware-hid/</code> + 本文第 7 节</li></ul>
<p class="warn">这些文件均标记为 <b>QUOTE / DFM ONLY</b>，不是正式生产放行；对外发送需你确认。</p>
<p>可直接提交的询价函：<a href="./manufacturing/quote-request.md">quote-request.md</a></p></div>

<h2>7. 首件验收（工厂/装配商执行）</h2><div class="card"><ul>
<li>装配检查、外观/颜色/浮雕；短路/开路（AOI/飞针）；USB HID 枚举。</li>
<li>四键 F13–F16 逐键、连续按压、重插恢复、外壳固定；留存按键测试视频、装配照片、测试记录。</li>
<li>儿童接触前检查：小零件脱落、尖锐边缘、外壳强度、材料安全；<b>不得冒充儿童安全认证产品</b>。</li></ul></div>

<h2>8. 需要你确认</h2><div class="card"><ul>{needs}</ul>
<p><b>本轮未做：</b>未下单、未付款、未向厂家发送非公开文件、未冻结、未导出正式生产包、未烧录。</p></div>
<p class="sub">生成：manufacturing/build_first_article.py · 数据源：project.json / pcb-readback.json / 官方服务页（2026-11-29）</p>
</div></body></html>"""
# Copy the small quote artifacts next to the page so the workbench server can serve them.
import shutil
WEB = ROOT / "workbench/web/manufacturing"
WEB.mkdir(parents=True, exist_ok=True)
for f in (OUT / "complete-bom.csv", OUT / "tht-insertion.csv", OUT / "panel-spec.svg",
          OUT / "panel-spec.md", OUT / "quote-request.md", OUT / "decision.json"):
    shutil.copyfile(f, WEB / f.name)
for f in ("space-buddy-r1-quote-gerber.zip", "space-buddy-r1-quote-cpl.csv",
          "space-buddy-r1-quote-bom-eda.csv", "pcb-layout-final.png"):
    shutil.copyfile(BASE / "pcb/quote-only" / f, WEB / f)
(ROOT / "workbench/web/manufacturing-decision.html").write_text(page)
print(json.dumps({"bom_rows": sum(1 for b in BOM if b[1]), "insert_rows": len(INSERT),
                  "decision": str(OUT / "decision.json"), "page": str(ROOT / "workbench/web/manufacturing-decision.html")}, ensure_ascii=False))
