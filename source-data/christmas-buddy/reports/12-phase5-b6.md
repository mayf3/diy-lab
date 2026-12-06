# Phase 5 Batch 6 报告：三条 Review + 封装流水线 + 静音/功率 + PCB R1（2026-12-01）

基线：PR #49 / HEAD `3c7e6e5`；本段提交在 `feat/phase5-b6`。
真实候选保持 **UNAPPROVED**；未采购、未下单、未通电、未合并。

## A. 三条 Review 修复

- **#4730386569（P1，DRC 宽松判定）**：`pcb_drc_r0.py` 改为解析官方返回结构：
  `state=='passed'`、`failedItems==0`、`violations==[]`、字段齐全、`totalCount==len(violations)`；
  任一不满足/异常/超时均 FAIL。`--selftest` 8/8（含违规、未完成、缺字段、None）。
  R0 用新口径重跑仍 PASS（0 违例）；旧宽松回执保留于
  `eda/history/drc-report-r0-lenient-20261129.json`；回执写明“裸板 ≠ 完整布局布线”范围。
- **#4730386570（P2，非网表项）**：门禁对 B22–B28 逐字段比较 `c_number/mpn/c_status/note`；
  新增 3 项负向测试（表内换 C、矩阵换 C、删行）全部被拒；选型门禁 11/11。
- **#4730386572（P2，scope 根相对）**：`decisions_isolation` scope 改为 `../workbench/...`；
  新增 2 项回归：scope 必须解析出真实文件哈希、检查器变化必须使回执摘要失效；
  `test_review_fixes` 16/16。

## B. 官方封装试点（5/6 步打通，网表绑定阻塞）

发现并验证官方扩展 API：`lib_Device.getByLcscIds`、`lib_Footprint/Symbol.getDocumentSource`、
`pcb_PrimitiveComponent.create`、`pcb_Document.save`、`get3DFile`（STEP）。R_MODE/C137952：

| 步骤 | 结果 |
|---|---|
| 官方 Device/Symbol/Footprint/3D/数据手册 | 取到并存档（sha256） |
| 隔离工程放置真实器件 + Designator | 成功（单位=mil，pin1@983/pin2@1017） |
| 保存→重开→逐字段比对 | 一致 |
| 官方 STEP（含 3D 器件） | 36238 bytes |
| 导出 PCB 网表与模型比较 | **阻塞**（pinInfoMap net 全空） |

**网表绑定 10 组实验全部失败**（文件 netName、NET 记录、footprintPrimitives、三种
setNetlist 格式、importChanges、createBoard+Footprints 属性…）；根因是组件焊盘网络必须来自
原理图导入链路，自定义 symbol/device 不被工程库解析。证据与替代方案见
`eda/footprints/NET-BINDING-BLOCKER.md`。回执 `pilot-R_MODE-receipt.json` 标记 **PARTIAL**，不冒充 PASS。

## C/D1. 硬件静音收敛（fault-matrix v1.1）

- **修正高阻计算**：v1.0 用 3.3V 驱动源算 Pi 高阻 → 0.458V；v1.1 明确高阻时无 3.3V 源，
  SD 仅由内部 RPD（92–108k）拉地 → **≈0V → shutdown（静音）**。
- 单故障合同：Pi 低/高阻、ESP32 主动静音、掉电=静音；Pi 卡高且 I2S 仍活动、ESP32 复位窗口、
  固件挂死保持低=不保证静音（逐项标注置信度，MEDIUM 项待实测）。
- 方案比较 A（现状下拉）/B（默认静音上拉）/C（锁存/看门狗）→ 推荐 **B**：
  R_G 100k 上拉到 3V3_MCU，ESP32 必须驱动 IO17=LOW 才允许发声；剩余缺口（固件挂死保持低）如实保留。
- **v0.5 候选**：`eda/v05/netlist_v05.py` → 61 器件/54 网络/ERC 0-0，仅 R_G 连接变化；
  v0.4 基线归档 `eda/history/netlist_v04.py|netlist-v04-baseline.json`。
  原理图/PCB 的 v0.5 重生成留待评审后下一轮（不覆写当前 v0.4 工程）。

## D2. 功率模型统一

- 新增唯一权威 `eda/power-authority.json`；budget/design-calcs/netlist 由
  `scripts/check_power_authority.py` 机检（7 类交叉比较）。
- 修正：LED 板载 **22**（9+9+4）、预留树灯 10、最多 32；单颗全白 **60mA**；软帽 0.6；
  板载全白 1320mA、软帽 792mA；树灯全白 1920mA > PTC 1.5A → 接树灯必须降帽 ≤0.5。
- Bulk 覆盖：792mA 时 **118.7µs**（>80µs 复位窗口）；全白 1320mA 时 71µs <80µs →
  **软件亮度限制是强制项**，不是省电偏好。
- 输出纹波修正：v1.0 用 44µF 算得 2.0mV；实际 2×22µF@3.3V 降额 50% → 22µF → **4.0mV**；
  buck 实际峰值 0.558A（设计包线 1.71A，Isat 2.5A 分别 4.5×/1.46×）。
- USB：常规最坏 ≈1126mA ≤2.5A 目标；硬件最坏（Pi 520+功放 800+LED 1320）≈2.64A <3A 但超目标，
  固件禁止该组合；CC Rd 仅 sink，不假设任意充电器 3A。

## E. PCB R1（本段完成，全部 46 个已核验器件）

**网表绑定已打通**（官方导入链路，见 `footprints/NET-BINDING-BLOCKER.md` 顶部配方）：
`sch_PrimitiveComponent.create(官方器件)` → 每引脚 `createNetFlag` → save → **关闭图页** →
`createPcb` + `createBoard(sch,pcb)` → `importChanges(schUuid, true)`。

- **46 个官方器件 / 188 焊盘 / 47 网络**导入真实 PCB（含 U2/U3/U4/U6/Q1/D1/SW5/USB-C/PH 连接器）；逐引脚网络与 v0.4 模型 **0 错配**；
- 58×66mm R0 板框 + 4×NPTH 写入并重开验证（zoom-ok；文件内 4×MH + 66 组件焊盘）；
- 采用**真实焊盘包围盒货架布局**（大件优先、行内排布），坐标回读 46/46 一致、0 越界；
- **DRC 原始**：137 条全部为 `No Connection`（HOLD/未放置器件侧仍开路，部分装配预期），
  **间距违例 0**；不宣称“完整板 DRC 通过”；
- 官方 STEP 135647 bytes（板+46 器件 3D）；正/反面预览由 API 回读的 188 焊盘坐标绘制；
- `footprints/registry.json`：46 个 ref 的器件/符号/封装/3D UUID、封装原文 sha256、
  数据手册链接、API 回读焊盘（编号/坐标/网络）。
- 多焊盘映射：U2 GND=3/11/15/EP17、VDD=7/8；J1 DP1/DP2、DN1/DN2 并接、EH 壳脚接 GND
  （依据官方符号 C910544/C165948，2026-12-01 拉取，矩阵 pad_map 已补）。
- **HOLD 转正（6 件）**：L1 C207840、F1 C70170、F3 C70078、J9 C53055320、J10 C722765、
  U5→ICS-43434 C5656610；均经 JLC API 库存/数据手册 + 官方库封装/3D 核验并导入回读，
  footprint_geom/model_3d 升 VERIFIED（verified 52 / hold 7 / footprint_geom 6）；
  B12 因 F1/F3 转正、F2 仍 HOLD 自动拆出 **B12H**（混组拆分规则实战生效）。
- R1 更新：**52 器件 / 217 焊盘 / 48 网络**、0 错配；布线 **11 网络 / 29 段**（含 BUCK_FB/BUCK_SW/
  UART 对），DRC 间距 0，no-connection 169→157；**顶层 GND 铺铜重建成功并保留**（底层失败，
  如实记录；不再宣称铺铜完全不可用）。
- 未完成：底层铺铜、剩余网络、完整 DRC/制造包；F2（PTC 1.6A）、SW1-4/6、U1 仍 HOLD。

## E3. v0.5 候选 PCB（默认静音）已生成

- `build_pcb_r1.py --v05` 用 v0.5 候选网表重跑官方导入链路：
  **46 器件 / 188 焊盘 / 47 网络**，逐引脚与 v0.5 模型 **0 错配**；R_G pad2 = **3V3_MCU**（v0.4 为 GND），
  默认静音改动已真实落到 PCB 网络。
- DRC 原始：间距 0；137 条 no-connection（13 个 HOLD 件未放置）；STEP 135647 bytes；快照
  `eda/pcb-r1-v05/project-snapshot-r1.zip`；registry-v05 46 条。
- 未布线；v0.4 工程与回执保留不动。

## E2. 布线尝试（官方 autoRouting，阻塞留档）

- 对 R1（46 器件/188 焊盘/47 网络）调用官方 `pcb_Document.autoRouting({layers:[1,2]})` 与无参变体：
  返回 `success=false, totalNetsCount=46, successNetsCount=0, duration=0`。
- 诊断：`activateDocument(tabId)=true`、`getCurrentPcbInfo` 为 PCB2，但
  `getDocumentReadyState="notLoaded"`（轮询 24 次不变）；路由器在 CLI headless 恢复会话中拒绝执行。
- 结论：**布线未开始**（0 条走线/0 过孔）；R1 交付保持“未布线局部布局”，不伪造走线。
- 回执：`eda/pcb-r1/routing-receipt.json`（原始返回 + 失败诊断）；布线后 DRC 不存在，不宣称。
- 下一步可选路径：GUI/交互会话跑一次官方布线（保存后回到 API）；或按网络手工布线
  （`pcb_PrimitiveLine.create`，先电源/USB/I2S）；或修复 headless 文档加载（待查 CLI 渲染状态）。

## E2b. 手工布线试点（PASS，局部）

- 发现：原货架间距 40mil < DRC 布线走廊（10mil 线 + 2×23.6mil 间距 = 57mil）→ 物理不可布；
  将货架间距加大到 **120mil** 重建 R1（46/188/47、0 错配、布局 0 越界）。
- `manual_route_pcb_r1.py`：按网络 MST 边做 L 形走线，逐焊盘矩形避让 + 线段间距 34mil +
  NPTH 避让；布线后严格 DRC 校验，若出现 spacing 违例则**删除全部本次线段回滚**。
- 结果（网络感知聚类布局后）：**6 个网络 / 21 段真实走线**
  （`5V_MAIN`、`5V_LED`、`5V_LED_EXT`、`AMP_FORCE_GATE`、`MCU_EN`、`LED_DIN`），
  DRC **间距 0**，no-connection 137→**128**；2 段边界违例线段被选择性删除（其余保留）。
- 布线器：MST 边 + L/Z 形路径、逐焊盘 28mil 避让、线段间距 34mil、NPTH 避让；
  布线后 DRC 违例只删对应线段（最多 3 轮收敛），不整板回滚。
- **GND 铺铜尝试**：`pcb_PrimitivePour.create` 成功建立顶/底边框，但
  `rebuildCopperRegion()` 返回空（纯 API 无法填充，官方文档亦标注该限制）；
  已删除铺铜并保留走线，no-connection 维持 128。GND 连通仍待 GUI 重建铺铜或过孔规划。
- 产物：`PCB-r1-manual-routed.epcb2/.step`、`manual-routing-receipt.json`；
  这是局部关键网络走线试点，不宣称完整布线/电气/EMC/可制造性通过。

## E4. 13 个 HOLD 件候选检索（可选方案，不采购）

`eda/hold_parts_scan.py` 用 JLC 官方 SMT 检索 API（2026-12-01）生成
`hold-parts-candidates.json/.md`，**仅候选，未采购/下单**：

- 可进入封装/降额核验：L1 **C207840**（4.7µH/Isat 9A/Irms 5.5A/38mΩ，库存 15175）、
  F1 **SL1206300**（3A hold/6A trip）、F3 **nSMD075**（750mA/1206）、
  J9 **C53055320**（SH1.0-4P）、J10 **C722765**（PH2.0-6P）、U5 替代 **ICS-43434 C5656610**；
- 待核：F2（nSMD160 库存低 / RL30-160 封装待核）；
- **阻塞**：SW1-4/SW6 的 6×6 SMD 轻触检索结果库存均为 0 → 需改型（3×4 SMD/THT）或确认
  JLC 内部件，不凭概率采用；U1 Pi Zero 2 W 走官方/授权代理渠道。
- 全部保持 HOLD 状态；采用前须完成官方库封装/机械核验与采购授权。

## F. 状态

- 工作台新增 4 条文档（power-authority / v05 / pilot 回执 / 绑定配方）；未新建平台模块。
- 工作台新增 4 条文档（power-authority / v05 / pilot 回执 / 绑定阻塞）；未新建平台模块。
- `eda_footprint_adapter.py` 为产品无关领域适配器，可供 Space Buddy R1 复用。

## 验收（本段）

- `run_check christmas-buddy all`：**17/17 PASS**（含新增 power_authority、v05_candidate）；
- 选型门禁 11/11、review 回归 16/16、功率门禁 PASS；
- 站点 build/check PASS；真实决策库 0 条；未采购/下单/通电/合并。

## E5. 按键转正与 R1 最新基线（2026-12-02）

- **SW1-4/SW6 转正**：C318884 TS-1187A-B-A-B（库存 558579，官方库+3D）。datasheet 显示
  A/B、C/D 两对内部短接，焊盘 1-2 上排、3-4 下排 → 逻辑脚1=[1,2]、脚2=[3,4]；
  **装配维保留 HOLD**（5.1×5.1×1.5 vs 原 6×6，按键帽/行程需机械复核）。
- 矩阵：**verified 57 / hold 2（F2、U1）/ NA 2**，footprint_geom 11；pad_map verified 54。
- **R1 最新**：**57 器件 / 237 焊盘 / 48 网络**、0 错配；布线 **11 网络 / 23 段**
  （新增 BOOT_BTN、BTN_K1-K3），DRC 间距 0；no-connection 183（更多焊盘/网络使开路计数上升）。
- v0.5 候选 PCB 同步 57 器件重建（未布线，190 条 no-connection 属部分装配）。
- 剩余 HOLD：F2（SMD 1.6A PTC 无合适库存）、U1（Pi 模组官方渠道）。

## E6. F2 转正与 R1/v0.5 重建（2026-12-02）

- **F2 转正**：C135363 **ASMD1812-160**（JLC 官方 SMT 检索 2026-12-02：库存 **3392**；
  1.6A hold / 2.8A trip / 8V max / 30mΩ / 800mW / 4.73×3.41×1.2mm；datasheet
  `lcsc_datasheet_2305151204_Shenzhen-JDT-Fuse-ASMD1812-160_C135363.pdf`）。
  官方库 Device/Symbol/Footprint/3D 覆盖（3D `F1812_L4.5-W3.2-H1.0`）；R1 导入回读
  pad1=`5V_MAIN`、pad2=`5V_LED`，0 错配。备选 C207072（Littelfuse 12V，库存 1263）同封装。
- 矩阵：**verified 58 / hold 1（U1）/ NA 2**，footprint_geom 12；pad_map verified **55** /
  hold 6（61/61 覆盖）。B12 合并为 F1+F2+F3，陈旧 **B12H 行已消失**。
- **生成器修复**：`gen_selection_views.py` 增加陈旧混组 `<组>H` 行清理——组内 HOLD 成员
  全部转正后不再残留旧 HOLD 行；本轮 B12H 由 F2 转正自动移除，保持 BOM 单一权威。
- **R1**：**58 器件 / 239 焊盘 / 48 网络**、逐引脚 **0 错配**；官方 DRC 间距 **0**；
  no-connection **192**（未布线基线）→ 手工布线后 **185**（15 条边 / **10 个网络名** /
  27 段）。顶层 GND 铺铜重建成功并保留；底层仍失败（如实记录）。
- **布线变化（不粉饰）**：相对 57 器件版（11 网络名/23 段），F2 加入后布局位移，重新布线
  结果为 `5V_MAIN`、`5V_LED`、`5V_LED_EXT`、`BOOT_BTN`、`BTN_K1-K4`、`BUCK_SW`、`MCU_EN`；
  **`AMP_FORCE_GATE`（静音门控）与 `BUCK_FB` 因 blocked/span 超限未布**。安全检查不伪造走线；
  下一轮必须先恢复这两条（尤其 `AMP_FORCE_GATE`）再谈完整 DRC/可制造性。
- **v0.5 候选**：58 器件 / 239 焊盘 / 48 网络、0 错配；R_G pad2=`3V3_MCU`（默认静音）；
  未布线（192 no-connection 属部分装配）；v0.4 工程保留。
- **官方 autoRouting 仍阻塞**：headless 会话（旧回执）之外，本轮新增 **GUI 会话**探测：
  58 器件/239 焊盘数据模型可读，但 `getDocumentReadyState` 连续 20 次（约 30s）仍
  `notLoaded`；**未调用 autoRouting、未伪造布线**。回执
  `eda/pcb-r1/gui-autorouting-probe.json`（input sha256、session、ready_states、counts）。
- **BOM 候选证据刷新**：`hold-parts-candidates.md/.json` 更新到 2026-12-02；F2/SW 结论改为
  已转正，仅 U1 与 SW 装配维保留 HOLD。
- 状态：真实候选 **UNAPPROVED**；未采购/下单/通电/合并。F2 采购身份已闭合但**未下单**；
  仅 U1（Pi Zero 2 W，官方/代理渠道）与 SW 装配维（5.1×5.1 按键帽/行程）保持 HOLD。
- 验收：`run_check christmas-buddy all` **17/17 PASS**；`scripts/check.py` PASS；
  `scripts/build.py` 生成 62 页。

## E7. 布局溢出修复 + 关键网络布线收敛（2026-12-02，PR #50 续）

**发现（真实缺陷，纠正 E6 的“布局”口径）**：F2 转正后 58 器件仍沿用 120mil 货架间距，
排版不检查板高；回读 **28 个器件的焊盘落在 58×66mm 板外**（最远 y≈3247 > 2598），
4 个 M2.5 安装孔也未避让。旧 `result=PASS` 只查器件数/错配/STEP/间距，未把出板/孔碰撞
纳入成功条件，属于**过度声明**。同时确认：PCB 只含 58 个 VERIFIED SMT 器件；
**U1（Pi Zero 2 W，HOLD）与 S1/S2（焊桥，NA）不在 PCB**，I2S/USB/5V 的 U1 侧焊盘缺失，
R1 不是电气完整板，不能据此宣称“整板 0 错配/可制造”。

**修复**：`build_pcb_r1.py` 改为 40mil 间距、簇内按高度排序、4 个安装孔 120mil 禁布区，
排版溢出即 fail-fast；回读校验改为**焊盘包围盒 + 安装孔间距**；成功条件新增
`pad_out_of_board={}`、`mounting_hole_hits={}`、`preview_out_of_board=0`；
结果语义改为 `result=PLACEMENT_PASS`、`manufacturable=false`、`result_scope` 明示
“placement+net-binding only; routing not complete; U1/S1/S2 not in PCB”。
R1 与 v0.5 重建：**58 器件/239 焊盘/48 网络、0 错配、间距 0、no-connection 192（未布线基线）、
出板 0、孔碰撞 0、预览出板 0**，均 `PLACEMENT_PASS`；v0.5 的 R_G pad2 仍为 `3V3_MCU`。

**布线**：`manual_route_pcb_r1.py` 改为最短边优先 **Kruskal** + **同网络焊盘/走线可接触** +
**5mil 网格 A\* 兜底**（L/Z 失败时）+ **API 回读真实焊盘尺寸**（`pad: ["RECT",w,h,0]`，
避免 USB-C/连接器大焊盘被 28mil 统一半宽低估）。结果：
**34 边 / 14 网络名 / 178 段，DRC 间距 0，no-connection 192→157**。
已布通：`AMP_FORCE_GATE`（U3.10→R_G.1，1022mil）、`BUCK_FB` 下臂（U4.4→R_FBL.1，300mil）、
`BUCK_SW`、`5V_IN/5V_MAIN/5V_LED/5V_LED_EXT`、`AMP_SD`、`BTN_K1-K4`、`MCU_EN` 等。
仍 blocked/span 跳过：`BUCK_FB` 上臂（R_FBL→R_FBH）、`BUCK_EN`、`BUCK_BOOT`、
`AMP_FORCE_GATE` 的 Q1 侧长跨距（>1200mil）。GND 铺铜两层 `rebuildCopperRegion()`
本轮均返回空，已删除铺铜、保留走线；no-connection 157 含 GND 与未布网络。

**边界**：178 段是 A* 局部走线，含长绕行；未做电气/EMC/热/可制造性验证；
U1/S1/S2 未入板；真实候选 **UNAPPROVED**；未采购/下单/通电/合并。

**验收（E7 轮）**：`python3 workbench/run_check.py christmas-buddy all` **19/19 PASS**
（含 site_check）；`scripts/check.py` PASS；`scripts/build.py` 生成站点成功。
