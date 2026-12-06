# 嘉立创制造咨询（可直接提交 · G5+ · 2026-11-29）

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
