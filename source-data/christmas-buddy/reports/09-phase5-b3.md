# Phase 5 Batch 3 交付报告：统一工作台与真实工程收敛

日期：2026-11-29 · 集成树 `feat/phase5-integration-v2`（基线 #45 HEAD 72ddd85，合并 #46 HEAD a46a7c9）

## 任务 A：统一工作台（内核为基座）

**集成方式**：以 PR #45 的 `workbench/kernel`（derive/gates/dag/receipts/verify/envprobe, serve.py 654 行）为唯一架构基座合并 #46；49 处冲突按文件级规则解决：

| 对象 | #45 版 | #46 版 | 采用 | 理由 |
|---|---|---|---|---|
| workbench/**（serve/build_data/app.js/catalog…） | kernel 派生状态架构 | PR#28 式静态目录 | **#45** | 内核为唯一权威；#46 交互入口按 kernel 模型重新接入 |
| build_data.py | 从 sources+receipts+gates+DAG 派生 | 手写合并 catalog | **#45** | 派生视图禁止手编（测试强校验） |
| 决策 API | gates.DecisionStore（回执契约） | 自建 /api/decisions | **#45+增强** | 采纳内核契约并补候选内容哈希/STALE（见 F） |
| verify/任务 DAG/环境合同 | 有 | 无 | **#45** | — |
| EDA/语音/选型等真实工件 | 自有 firmware/eda 文件 | adapter/快照/网表/语音 | **并集** | #46 增量为真实证据，全部保留 |
| 生成物（m5/Lean/STEP） | — | — | 取 #45 后重建 | 不手改生成物 |

8135 保留给并行集成会话（未触碰其进程/工作树）；本树验证端口 8136（隔离测试环境）。

**四条 Review 修复（附回归测试 workbench/test_review_fixes.py 14 项全绿）**：
1. P1 #4729587868：制造资格复用 M5 权威 `approval_consistency`（四元组/release_hash/批准人身份/冻结注册表全匹配；陈旧记录、空冻结表一律不放行，异常显式进入 reasons）。
2. P2 #4729587872：回执输入摘要排除生成物——`_excluded_rel` 同时作用于整树与 **scope 分支**（verification.json 改写不再自我失效；receipts 目录不入摘要）。
3. P2 #4729587874：`freeze.py` 批准记录=完整四元组 dict + 与 m5 同一 `release_hash` 函数计算的哈希（测试证明 m5 权威校验与 gen_lean 渲染均接受）。
4. P2 #4729587875：Lean 新鲜度改为**输入内容身份**（proof/src/**、Axioms、toolchain、lakefile 规范序哈希，verify_proof 写 `inputs_sha256`，derive 同算法比对；无指纹时回退到一致纪元）。

## 任务 B：EDA Adapter 双路径正式验收 ✅

`eda/dual-path-receipt.json`（PASS）：
- 路径1 快照恢复→独立目录→编辑器重开→导出网表 **150/150 全等**（91328 字符）
- 路径2 从 netlist.json 独立重建（1734 记录）→编辑器重开→导出 **150/150 全等**（91404 字符）
- 回执绑定：模型 SHA256、快照 SHA256、两次导出 SHA256/字符数、编辑器版本、时间、差异（空）
- 历史 0 网失败回执保留：`eda/history/eda-project-0net-20261129.json`（+netlist-export）
- 关键修复：磁盘 WIRE 记录 schema（WIRE+LINE(lineGroup)+ATTR(NET) 三元组，学自编辑器自存文件）；导出前必须 openDocument 激活图页；`open` 同步 sessionId + 就绪轮询。

## 任务 C：T12 正式选型与封装映射（推进，未完成库替换）

- **真实核验 11 项 C 编号/库存**（JLC 官方 SMT 检索 API，2026-11-29 快照）：ESP32-S3-WROOM-1-N8R2 C2913204(8282)、TPS563201DDCR C116592、SN74LVC1T45 C7843、2N7002 C8545、SMAJ5.0A C10758、SS-12D00 C22355741、PH2.0-2P C3029431、PH2.0-4P C722763、620k 1% C137952、100k 1% C25741、10k 1% C25744、5.1k C25905、1µF C14445、100nF C1525、470µF C970704、SK6812MINI-E C5149201、SK6812 C5378720。
- HOLD（无真实来源不编造）：MAX98357A(库存0)、INMP441(库存0)、USB-C 16P(0)、2×20 排母(0)、SH1.0(无 C 链接)、TS-1187A(无 C 链接)、4.7µH(库存15/值待核)、Pi Zero 2W(非立创渠道)、喇叭/螺钉/电源/耗材。
- 选型门禁 `component_selection` PASS（verified=11/hold=17，规则：非 HOLD 必须有 C 号+https）。
- **引脚↔焊盘映射** `eda/pad-map.json`：16 verified（SOT-23-6×2/SOT-23/SMA/2P/4P×4/0402×7）、20 HOLD（明确禁止把 BCM18 当焊盘号；ESP32/MAX98357A/INMP441/USB-C/Pi 模块焊盘待 datasheet 表核对）。
- **未完成**：库符号/封装替换、真实 ERC、按物理焊盘重导网表——需在编辑器内建封装（离线库不可用），列入下一轮。

## 任务 D：T13 PCB Layout（阻塞，如实记录）

- 探测结论：`pcb_PrimitiveLine/Pad.create` 存在但参数 schema 未在离线文档暴露；**无 footprint 时 importChanges 无法成立**，盲写板框有损坏真实工程风险。
- 因此本批**不伪造布局**（遵守"禁止用示意布局冒充真实 PCB"）；板框/安装孔/布局在 T12 封装完成后进行。

## 任务 E：语音统一 v0.3 ✅

- 行为模型 = `firmware/state_machine.py`（Lean ChristmasBuddy.StateMachine 逐分支镜像）；VoiceSession 所有转移经 SM.step，GOODNIGHT ⇔ speaker_on=False。
- 双预检：就寝/静音在 **LLM 之前**判定（就寝时钟内不调云模型）＋**播放前复核**（LLM 期间状态变化→抑制）；静音跨轮次保持（状态机持久）；真停止（同步 STOP 与播放期间异步 stop 同一实现，真实 afplay 子进程可终止）；录音真起停（ffmpeg stdin 'q'，Recorder 类）；清扫仅 `cbu_talk_*/cbu_voice_*`（不碰 EDA 目录）；异常/取消/正常全路径清理；未授权 LLM 禁用（template only）。
- **25/25 测试**（含真实 say/afplay 端到端：异步停止实测、多轮静音真实音频、播放前复核、替身 ffmpeg 真起停）；真实自检回执 v1.2（音频保留，工作台可试听）。

## 任务 F：统一决策记录（内核契约 + 内容身份）✅

- gates.GATES 增 `candidate_sources`；`candidate_digest()` 对候选文件做规范序哈希；`make_receipt` 记录 `candidate_digest`；`evaluate_gates(root=)` 判定 **STALE**（候选实质变更→ closed=False+请求重新确认）。
- 测试：记录→closed；改候选文件→stale，不得视为已决。
- 三项决策（架构 A/B、EDA 路线、外观 V1/V2）在页面呈现；真实回执为空（待用户），测试绝不写入真实 store。

## 任务 G：机械实测准备 ✅（切片真实完成）

- BambuStudio 02.08.02.61 CLI 真实切片（P1S 0.4 + 0.20 Standard 副本[仅 compatible_printers 补丁] + PLA Basic）：C1 12m35s/7.32g、C2 3m22s/1.21g、C3 7m26s/1.10g，合计 **≈9.63g**；gcode+result.json+回执入库；打印与实测仍待人工（OB-2 未解除）。
- 对抗用例审计：53（4.3.4 前）→59（+6 Gerber 身份案）→61（#45 再+2）；三引用用例 id 集合完全一致，**并集 61 全部通过，零丢失**（`phase5/adversarial-audit.json`）。

## 验证回执

- workbench：test_server 21 / test_consistency 24 / test_kernel 23 / test_review_fixes 14 全绿；receipts 12/12（lean/m5/adversarial 61/models/visual/mech/firmware/component/eda/netlist/taskbook/conformance/site）。
- M5：26 BOUND / 10 NOT_YET，UNAPPROVED；对抗 61/61。
- 语音 25/25；双路径 2/2（150/150）。

## 下一轮

T12 封装/库符号落地 → 真实 ERC 与物理焊盘网表比较 → T13 布局（板框/安装孔/布线/DRC/3D/STEP）→ T14 联合验证；制造包导出（OB-1）。决策三项待用户在工作台签字；打印实测待用户。
