# Phase 5 Batch 4 交付：正式封装落地与首版真实 PCB（进展与阻塞精确清单）

日期：2026-11-29 · 分支 `feat/phase5-b4`（基于 #47 HEAD e4494db）

## A. 工作台入口定点修复（3 Review + 4 语义）✅

| Review | 修复 | 证据 |
|---|---|---|
| #4729907130 浏览器决策绑定 candidate_digest | `save_decision`/`decisions_view` 均传 `root=repo_root`；新增 `--decisions-file` 隔离参数 | **HTTP e2e 7/7 PASS**：提交→回执绑 digest→改候选→STALE→重新确认→恢复→再 STALE→最终确认；真实库 0 条/临时库 3 条（隔离证明）。`phase5/decision-e2e-receipt.json` |
| #4729907133 探针回执绑定实际脚本 | scope 改 `../scripts/eda_probe.py`（根相对约定）；跑 check 后改脚本即失效 | `receipts/eda_schematic.json` 重建通过；页面阻塞列表出现"eda_schematic 回执已过期（源树变化）"即生效实证 |
| #4729907135 播放中回车停止 | `process_utterance(play=False)` + `wait_or_stop()`（select stdin，消费停止键防误触发）；talk 交互播放走 `play_async` | 25/25 语音测试（含真实 afplay 异步停止用例）；代码路径不再同步阻塞 |

语义修复：
1. **B = Pi Zero 2 W 单主控**（从 architecture.json `plan_b` 派生；原"ESP32 单主控"错误删除）。
2. A/B 选项从权威 `architecture.json` 生成（名称/推荐来自 verdict）。
3. 外观盲评改真实 **V1/V2**（绑定 `public/media/.../blind-v1.png|blind-v2.png` 内容哈希 + visual-specs；candidate_sources 三件）。
4. 候选身份一致：页面显示 digest 与回执 digest 同源（同一 repo root 计算，e2e 验证相等）。

## B. T12：38/38 器件封装闭合矩阵（核心交付）✅

- **唯一权威** `eda/selection-matrix.json`：38 行 = 网表 38 器件（ref 唯一、150 引脚全覆盖）；**21 VERIFIED / 15 HOLD / 2 NOT_APPLICABLE(PCB 焊桥)**；另注册 9 项 BOM 级模块/外购件（non_devices）。
- **补齐 R_FBH/R_FBL**（0402 封装 VERIFIED；阻值 CALC 待 TPS 公式定稿）。pad-map 现 **38/38 覆盖**。
- **U4 修复**：最终型号统一 `TPS563201DDCR`；逻辑 `BOOT` → 物理 **pad 6**（数据手册名 VBST），映射注明。
- 新核到真实 C 号（JLC API，2026-11-29）：**MAX98357AETE+T C910544（19761）**、**TYPE-C-31-M-12 C165948（389447）**、**PH2.0 系列/0Ω C17168** 等；INMP441 库存 0 → **datasheet 级替代候选 ICS-43434 C5656610（9734）**（落图前须复核 L/R 与焊盘）；TS-1187A 仅 JLC 内部件无 C 链接 → HOLD；2×20 排母 C19630986 库存 41（紧张）。
- **四视图由矩阵单一派生**（`eda/gen_selection_views.py`）：BOM / selection-table / sourcing-verified / pad-map；一致性门禁 `scripts/check_selection_matrix.py`（38/38、C 号三视图相等、BOM 无矩阵外 C 号）接入 run_check → PASS；component_selection=13 CHECK/15 HOLD PASS。
- **数据手册复核**（`eda/datasheet-review.json`）：**9 个 GAP** —— U4 缺 VBST–SW 自举 0.1µF（BUCK_BOOT 网络仅 U4.BOOT）、缺 3V3 输出 22µF×2 / 5V 输入 10µF；U2/U5/U6/U3 去耦缺失；J1 VBUS 电容；LED 链去耦+储能；FB 分压值 CALC（0.768V 基准 → R_FBH≈33k/1%）。**结论：netlist v0.3 是功能骨架，150/150 逻辑一致成立，但按数据手册缺 ~15 个无源件——网表修订（38→约 53 器件）完成前不得声称"按手册正确"。**

## C. 物理焊盘交叉验证 ✅（封装替换 🔴 阻塞）

- `eda/physical_map_verify.py`：真实导出网表 × 矩阵 × pad-map → 物理网表（pad→net）＋缺陷检测：**55 引脚已映射 / 95 待封装（HOLD 器件）/ 0 重复焊盘 / 0 缺脚 / 0 多余脚**（`eda/physical-map-receipt.json`）。
- **边界声明**：无 footprint 几何，不证明焊盘尺寸/方向；不得以 150/150 逻辑通过宣称封装正确。
- **库器件替换阻塞**：离线无官方 Symbol/Footprint 库；自建封装需数据手册封装图逐尺寸核验，本轮不具备该输入 → 不伪造（任务允许的"自建封装"路径需先获取封装图，列为下一轮输入）。
- ERC 语义：`sch_Drc.check()` 返回 `false`（数据结构未在离线文档暴露）→ 记录原始值 + "不解释为通过"，需客户端人工读错误面板。

## D. 首版真实 PCB 🔴 阻塞（精确清单）

- **已实测的 API**：`pcb_PrimitiveLine.create(net, layer, x1,y1,x2,y2,width)`（位置参数，隔离副本实测成功，layer=1 返回 primitiveId）。
- **阻塞 1（工具语义）**：板框层 id 未在离线文档暴露（数字层 15–23 可写但无法确认 BoardOutLine；字符串层名不接受）；`pcb_Document` 板框方法不可用 → **按任务要求不盲写真实工程**；GUI 官方操作路线留待下一轮（需人工在场确认层管理器）。
- **阻塞 2（器件）**：38 器件 footprint 未落地 → `importChanges` 无法放置器件 → 布局/布线/DRC/3D 均不可开始。
- **阻塞 3（电路）**：数据手册 9 GAP 未修（自举/去耦）→ 达到 ERC 干净前需网表修订。
- 回执：`eda/pcb-outline-attempt.json`（决策：不用铜层线冒充板框）。

## E. 机械线 ✅ 入口就绪

- 切片回执与测量入口已在工作台（文档 200 全通）：C1 12m35s/7.32g、C2 3m22s/1.21g、C3 7m26s/1.10g；STL/切片配置/gcode/result 一致性以 receipt 绑定；打印与测量待用户，OB-2 未解除，无虚构实测。

## F. 工作台 8136 实操验收 ✅

- **HTTP**：三决策初始 open+digest 非空；决策全链 STALE e2e 7/7；文档入口 6/6 = 200（快照/一致性/切片/测量/试听/焊盘）。
- **页面**：headless Chrome 截图 `public/media/christmas-buddy/workbench-b4-8136.png`（待你决策 6 项、阻塞 17 项派生、项目卡 52 定理/26 工件/0 四元组、A/B 正确文案、V1/V2、并显示"回执已过期（源树变化）"提示）。
- **8135 切换方案**：并行会话服务仍在 8135（未触碰）。建议切换步骤：①确认其会话可安全重启；②以本树 `workbench/serve.py --port 8135` 启动（默认 decisions/store 路径与内核一致）；③首次启动前备份 `~/Documents/DIY/eda-toolchain/workbench-decisions.json`（现存 0 条回执）。**未经用户授权不执行。**

## 验证回执

- run_check：**13/13 PASS**（新增 m5_build 顺序步骤与 selection_matrix 门禁）；receipts 全绿；对抗 61/61 保持。
- 语音 25/25；物理映射 0 缺陷；决策 e2e 7/7；站点 62 页。
- 真实候选 UNAPPROVED；未采购/下单/通电/合并。

## 下一轮输入（阻塞解除顺序）

1. 官方库访问（账号云端）或封装图来源 → 38 封装落地（先 U3/U4/U6/U2/U5/D1/SOT 系列）。
2. 网表修订 v0.4（+自举/去耦/分压定值 ≈15 件）→ m5 重建 → 新 exporter 比对。
3. GUI 确认 BoardOutLine 层 → pcb 板框+安装孔 → 布线/DRC/3D → T14。
