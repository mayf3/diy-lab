# G5+ · 一站式包工包料与首件制造准备（2026-11-29）

目标调整：不再由用户购买/焊接/测量；由嘉立创或专业装配商完成采购、制板、焊接、3D 打印、嵌件、试装、烧录与测试。本轮把 PCB 从“母排+占位轴区”推进到**4 个真实 MX 5-pin 封装、GPIO/GND 布线、询价候选制造包和单一决策页**；仍未下单/付款/外发/冻结。

## 1. 官方服务核实（2026-11-29）

| 服务 | 核实事实 | 对本项目的直接影响 |
| --- | --- | --- |
| [代采代购](https://www.jlc.com/portal/server_guide_64601.html) | 2026-10-29 发布；可代采（客户指定供应商）或代购（平台寻源）；按实际成交价；24h 内报价；代购物料仅用于本单 SMT，不支持单独提货/寄回 | 母排/轴/嵌件可走代采；**模块是否代购未写明**，需书面确认 |
| [SMT 工艺](https://www.jlc.com/portal/server_guide_26.html) | 包工包料；标准型最小 **70×70mm**，经济型 10×10；标准型双面全焊、V 割拼板、SPI/AOI/波峰 | 62×72 必须加 5mm 工艺边→72×72 |
| [标准/经济型](https://www.jlc.com/portal/server_guide_30669.html) | 标准型要求“>7×7cm + 工艺边 + MARK”；双面全焊；经济型只焊一面 | 选标准型；工艺边/Mark 必须 |
| [拼板](https://www.jlc.com/portal/q7i51514.html) | 工艺边建议 5mm/最小 3mm；Mark Ø1.0 中心距边 3.85mm，4 个其一个错 5mm；定位孔 Ø2.0；V-cut 最小 70×70 | 72×72 拼板、4 Mark、4 定位孔 |
| [手焊](https://www.jlc.com/portal/server_guide_21925.html) | 工程费 ¥20 + ¥0.2/焊点；只能与 SMT 同面，暂不接“顶层贴片+底层插件” | 本板无 SMT，但底面母排+顶面轴需工厂确认顺序 |
| [DFM](https://www.jlc-dfm.com/) | 免费，上传 Gerber/PADS/Altium/Protel zip≤100M；5 模块 30+ 项含元件碰撞；报告可导出 | 询价候选 Gerber 可先跑 DFM |
| [镶件](https://www.jlc-3dp.cn/technicalColumnsDetails/41455.html) | 仅 M3/M4/M5；M3×4×5 孔 Ø3.6×7，壁≥3.0，平区≥14×14；≤10 件 ¥5/件 | 设计孔深 7.7/壁 3.2/平区 14×14，纸面合规 |
| [3D 打印](https://www.jlc-3dp.cn/customizedService) | 定制为一对一；SLA ±0.2mm/0.3%、标准 48h、材料含韧性/ABS-like | 壳/键帽/支撑板实时报价；颜色待书面 |
| [烧录](https://jlcpcb.com/help/article/pcba-programming-service) | 仅标准 PCBA 板上芯片，HEX/BIN；≈$8 工程+$8/h；需板上编程接口 | **DevKitC 完整模块不在服务范围**，需装配商 USB 烧录 |
| [FCT](https://jlcpcb.com/help/article/functional-test-service) | 标准 PCBA；客户测试步骤/照片/视频；≈$16 工程+$8/h | 四键 F13–F16 测试可提方案，治具待确认 |
| [服务市场](https://fuwu.jlc.com/facilitator/list.html) | 第三方 PCB/PCBA/3D 打印/固件服务商 | 可邀标整机装配/烧录 |
| [盈创力](https://www.yingchuangli.com/) | 广告 1 片起、代购、SMT/THT、组装、烧录、FCT；**不含外壳** | 路线 B 候选；报价/资质需书面 |
| [Wellspcba](https://www.wellspcba.cn/) | 广告 1–5 台、代购、SMT/DIP、机械/外壳组装、烧录测试 | 路线 B/C 候选；宣传未验证 |
| [Chinapcbone](https://www.chinapcbone.com.cn/) | 证书过期，抓取失败 | 本轮不采用 |

## 2. PCB 工程增量

- **4 个真实 MX 5-pin 封装**：嘉立创库 `SW-TH_MX1A-11NW`（Cherry MX1A-11NW，LCSC C3316924），2 电气脚 + 3 定位槽；K1 左前、K2 右前、K3 左后、K4 右后，左列 0°/右列 180°。BOM 暂不纳入（静音 SKU 未定），PCB 组件 `manufacturer=TBD / MX-5PIN-SILENT (Boba U4 / Lichicx)`。
- **布线**：GPIO4/6 左侧经 J3 焊盘间 100mil 栅格间隙过孔区；GPIO5 右侧；GPIO7 底层；GND 左干线 + 右侧底层母线 + 4 轴分支；36 条 20mil 走线。
- **DRC**：物理 0（无 clearance/connection）；仅 1 条 `Schematic Netlist vs PCB Netlist` 同步提示——headless API 不能替换原理图符号的结构性 Footprint 绑定。独立审计 13/13：PROTEL 网表引脚 ↔ PCB 焊盘坐标/网络 ↔ 固件 GPIO/F13–F16 全部一致。
- **持久化**：保存→关闭→重开读回逐字段一致（56 焊盘 / 36 走线 / 6 元件）。
- **联合**：真实 PCB STEP（6.3MB，含 4 个 MX 3D 体）→ FreeCAD **11/11**：板框/44 孔/4 安装孔/母排/4 轴体位置全部对齐；联合工程 `assembly-g5/joint-model.FCStd` 更新。

## 3. 工艺边/拼板

成品保持 62×72。左右各 5mm 可去除工艺边 → 72×72；V-cut/邮票孔在板边；4×Mark Ø1.0（3.85mm 边距、一个错 5mm）+4×定位孔 Ø2.0。图：[panel-spec.svg](../../source-data/agent-button-deck/pcba-v1/manufacturing/first-article/panel-spec.svg)。工艺边/去料/双面插件顺序需嘉立创书面确认。

## 4. 询价包与决策页

- 完整 BOM：`manufacturing/first-article/complete-bom.csv`（9 行，含 PCB/母排/轴/模块/嵌件/螺丝/打印件/热插拔备选）。
- THT 插入坐标：`tht-insertion.csv`（J1/J3 底面、K1–K4 顶面/网络）。
- 询价函：`quote-request.md`（可直接提交，含价格空表与 7 条关键问题）。
- 候选制造文件：`pcb/quote-only/space-buddy-r1-quote-gerber.zip`（含 PTH/NPTH 钻孔/飞针 JSON）、`-cpl.csv`（含 K1–K4）、`-bom-eda.csv`、`pcb-layout-final.png`。
- 决策页：`workbench/web/manufacturing-decision.html`，并在工作台 Hardware Studio 卡片加入口；显示外观、承接范围、完整物料、已知/待报价费用、交期、交付形态 A/B、四项阻断与需用户确认项。授权字段全部 false。

## 5. 仍未解决（不得用宣传/占位冻结）

| 项 | 状态 | 关闭条件 |
| --- | --- | --- |
| DevKitC 模块代购/插接/烧录/整机装配 | UNKNOWN | 嘉立创/EMS 书面承接 |
| 底面母排+顶面轴双面插件焊顺序/夹具 | UNKNOWN | 工艺工程师书面 |
| 62×72 加 5mm 工艺边报价/去料 | 待报价 | JLC 报价/DFM |
| 键帽十字孔配合 | UNKNOWN | C1 小样/厂家实测 |
| USB 对中/插拔 | UNKNOWN | DevKitC 实物/厂家 |
| M3 嵌件壁厚/压装 | 纸面合规 | 打印+压装试样 |
| 轴焊脚有效长度 | UNKNOWN | 样轴针长+1.5 板+1.6 PCB 实测 |
| 静音轴 SKU/5 脚/包装 | 部分 | 实物/卖家书面 |

边界：未下单、未付款、未向厂家发送非公开文件、未冻结、未导出正式生产包、未烧录。儿童接触前仍需成人装配/检查，不得冒充儿童安全认证产品。
