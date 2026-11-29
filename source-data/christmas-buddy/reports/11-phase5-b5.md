# Phase 5 Batch 5 报告：完整电路 v0.4 + 真实 PCB R0（2026-11-29）

基线：PR #48 / HEAD `347bb3b`。本轮以产品研发为主，未扩张工作台架构；真实候选保持
**UNAPPROVED**，未采购、未下单、未通电、未合并。

## A. 两条 Review 修复（#4730129450 / #4730129455）

- **#4730129450（P1，BOM 混组隐藏 HOLD）**：`eda/gen_selection_views.py` 改为按矩阵
  `bom_groups`（单一权威）派生 BOM。组成员全 VERIFIED → CHECK 主行列其 C 号；存在
  HOLD 成员时，生成独立 `<组>H` HOLD 行并逐名列 ref 与原因；整组 HOLD 也允许，但不得
  用任一 verified 把整组抬成 CHECK。当前 v0.4 的 B20 因 R_FBH/R_FBL 已核验而全部
  CHECK；B03/B08/B12/B14/B18/B19 整组 HOLD 且列明成员。
- **#4730129455（P2，仅比较编号集合）**：`scripts/check_selection_matrix.py` 重写为
  **ref/BOM ID → MPN/C 编号/封装/引脚数** 逐项比较：
  - selection-table 每 ref 的 C 号、MPN、封装、引脚数与矩阵逐字段相等；
  - sourcing 每个 C 号的 ref 关联集必须等于矩阵推导值；
  - pad-map 每 ref 的封装与引脚映射逐项相等；
  - BOM 每组 C 号集合必须等于已验证成员集合；混组必须拆分或整组 HOLD。
- **动态数量**：器件数/引脚数从 `netlist.json` 读取，门禁不再硬编码 38/150。
- **负向测试**：`scripts/test_selection_gate.py` 8/8 PASS —— 交换 U2/U3 的 C 编号、
  交换 sourcing ref 关联、删除 HOLD 记录、篡改 U4 封装、修改 B20 分组、混组隐藏
  R_MODE，均被拒绝；生成器混组拆分正向用例通过。
- 门禁接入 `run_check`：`selection_matrix` + `selection_gate_tests`。

## B. 电路 v0.4（61 器件 / 196 引脚 / 54 网络）

- 数据手册复核的 9 类 GAP 已逐项落到外围件（23 个新件）：
  TPS563201 自举 0.1µF（C131394）、输入 10µF+0.1µF、输出 22µF×2（C109314）、
  FB 33k/10k（C25779/C25744，Vout=3.30V ±2.2%）、4.7µH 电感；
  ESP32-S3 3×0.1µF+10µF、EN RC；MAX98357A 电源/去耦与 SD_MODE 故障安全；
  INMP441/ICS-43434 兼容与焊盘/声学安装约束；USB-C VBUS 10µF+0.1µF；
  LED 链 470µF 储能（C970704）。计算值见 `eda/design-calcs.json`。
- 模型 ERC：`netlist v0.4: 61 devices, 54 nets; ERC errors=0 warns=0`；
  `netlist_tests.py` ALL PASS；v0.3 模型/网表保留在 `eda/history/`。
- 故障矩阵 `eda/fault-matrix.json` 8 例，如实记录两处**非静音**：
  Pi GPIO 卡高、ESP32 重启时 IO17 高阻；不把单一失效假设推广为“全故障静音”。

## C. 封装与五维状态

- `eda/selection-matrix.json` v0.4：61 行，每行五维独立状态
  （procurement/pinmap/footprint_geom/model_3d/assembly）。
- 统计：VERIFIED 46 / HOLD 13 / NA 2；**footprint_geom VERIFIED = 0**（无官方封装图
  来源，不伪造）；pad-map 覆盖 61/61，其中引脚映射 verified 41 / HOLD 20。
- 多焊盘与 NC/DNP：NC/DNP 以矩阵 note + assembly 表达（如 C_LBULK 多焊盘座 HOLD）；
  未用单一 VERIFIED 代替五维。

## D. 真实 EDA 原理图与双路径

- `build_v04_project.py`：从 `netlist.json` 生成 2424 条记录的真实工程，
  编辑器导出 **125728 字符**，逐引脚 **196/196** 全等。
- 快照 `project-snapshot/ChristmasBuddy-V1-v04-snapshot.zip`（剥账号）；v0.3 快照归档
  `history/ChristmasBuddy-V1-snapshot-v03.zip`。
- `dual_path_verify.py`：路径 1（快照恢复）196/196、路径 2（独立重建）196/196，
  0 不一致/0 缺失/0 多余；回执绑定模型/快照/两次导出 SHA256 与编辑器版本。
- **ERC 语义**：官方 API `SCH_SourceDrc.check` 在 pro-api 0.3.78 明确抛
  `UNSUPPORTED`（未实现），因此本轮不宣称编辑器 ERC 通过；模型级 ERC 与真实网表
  逐引脚一致性分别作为两类证据记录。

## E. 真实 PCB R0

- `eda/pcb-r0/PCB1-r0.epcb2`：58×66mm 板框 + 4×Ø2.7mm NPTH（0.1mil 编码，
  记录直写后由编辑器打开/缩放/保存/重开验证）；`PCB1-r0.step` 36107 bytes。
- **官方 DRC 实测**：`pcb_Drc.checkDetailed` → `state=passed, totalCount=0,
  failedItems=0, violations=[]`（`drc-report-r0.json`）。
- 正/反面预览由真实 BOARD/PAD 记录派生（`preview-front/back.png`），明确标注
  “仅板框+孔、无铜无器件”，不是布局示意。
- **元件导入/布局/布线仍阻塞**：61/61 footprint_geom HOLD。`BLOCKERS.md` 动态分组：
  采购 HOLD 13、标准被动件 33、IC/分立 8、模块/连接器 7。没有未核验封装就不导入。

## F. 工作台与事故记录

- catalog 新增 7 条产品文档（design-calcs/fault-matrix/v04-build/PCB R0 回执/DRC/
  阻塞清单/预览元数据），仍使用既有工作台，不新建模块。
- **事故留档**：`phase5/incidents/2026-11-29-decisions-store-pollution.md` —— B4 HTTP
  测试曾把 3 条 `B4-e2e` 回执写入真实决策库（--state-file 不隔离 decisions）。
  已备份 `.bak-b4`、按前缀清理为 0、给 serve.py 加 `--decisions-file`。
- 新增 `workbench/test_decisions_isolation.py`：隔离服务写入/读取 5/5 PASS，真实库
  SHA256 与条数前后不变（当前 0 条）；已接入 run_check。
- 8135 切换方案仍未执行（并行会话服务未触碰）。

## G. 验收对照

| 项 | 状态 |
|---|---|
| 1. 完整电路 v0.4 | 完成（61 器件/196 引脚/ERC 模型 0） |
| 2. 数据手册复核与未解除问题 | 9 类 GAP 已闭合；采购 HOLD 13、footprint 0 未解除，均列明 |
| 3. 正式封装矩阵 | 五维矩阵 61/61；footprint_geom VERIFIED=0（诚实边界） |
| 4. 真实 EDA 原理图 | 完成，双路径 196/196 |
| 5. 第一份实际 PCB Layout | 板框+安装孔+DRC+STEP+预览完成；器件布局受封装阻塞 |
| 6. 真实 PCB 3D 与机械联合检查 | STEP 真实；无器件 3D，联合检查未完成 |
| 7. 两条 Review 修复证据 | 8/8 负向测试 + 门禁 PASS |

## 下一步硬门槛（按依赖顺序）

1. 官方库/数据手册逐件核验 footprint_geom（61 件），优先 46 个已核验采购件；
2. 13 个采购 HOLD 件闭合身份与替代料，再落封装；
3. 封装齐备后导入 PCB，按机械冻结坐标布局；
4. 布线后重跑 DRC/DFM，导出真实制造包（仍需单独授权）。
