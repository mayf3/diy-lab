# QUOTE / DFM ONLY — 非生产放行

本目录是 Space Buddy R1 载板的**询价/DFM 评审候选**，不是正式生产文件：

- 生成：2026-11-29，嘉立创 EDA Pro 原生画布导出。
- 状态：4×MX 5-pin 库封装已绑定；GPIO4–7/GND 布线；**物理 DRC 0**；仍有 1 条原理图 Footprint 字段同步提示（headless API 不能改符号结构绑定），电气一致性由 `../netlist-consistency.json` 13/13 独立审计。
- 未冻结、未获生产授权、未下单、未付款；不得直接用于量产。
- 62×72 成品需加左右 5mm 可去除工艺边→72×72 拼板（见 `manufacturing/first-article/panel-spec.svg`）。
- `space-buddy-r1-quote-gerber.zip` 含 GTL/GBL/GTO/GBO/GTS/GBS/GKO/GDD、PTH/NPTH DRL、飞针 JSON。
- `space-buddy-r1-quote-cpl.csv` 含 K1–K4 THT 坐标；EDA BOM 仅 J1/J3，完整 BOM 见 `manufacturing/first-article/complete-bom.csv`。
