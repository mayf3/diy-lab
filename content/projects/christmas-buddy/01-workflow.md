# Christmas Buddy｜第 1 步：工程预研（已完成）与架构决策

> **新手提示**：本页是深入参考。官方文档、参数与报价核对由 Agent 在有工具权限时自行完成；你需要做的只有两类事——确认方向（架构/外观）和批准花钱的动作。

## 目标

本章交付 Christmas Buddy V1 的完整预研结论与下一步决策点。预研部分已完成（2026-11-28），当前唯一待办是**你确认电子架构与外观方向**。

## 准备

- 预研报告：`source-data/christmas-buddy/reports/00-preresearch-report.md`
- 架构比较：`source-data/christmas-buddy/architecture/architecture.md`
- 渲染图（盲评用）：`public/media/christmas-buddy/`
- 本步骤无需购买任何物料。

## 操作

1. 读预研报告的「决策摘要」一节（约 5 分钟）。
2. 回复两件事：① 电子架构选 **方案 A**（Pi + ESP32-S3 协处理器，推荐）还是 **方案 B**（Pi 单主控）；② 两张匿名渲染图 V1/V2 你更喜欢哪张。
3. 确认后 Agent 才会开始 EDA 客户端建图（T-SCH）。

### 外观盲评（V1/V2 匿名，答完再翻答案）

|V1|V2|
|---|---|
| ![](../../media/christmas-buddy/blind-v1.png) | ![](../../media/christmas-buddy/blind-v2.png) |

按 5 个维度各打 1–5 分：可爱度 / 圣诞氛围 / 做工精致感 / 与 Apple·TE 参考的接近度 / 孩子第一眼吸引力。
（对应关系在盲评完成前不公开；打分后写入下表即可。）

## 验收

- [x] 电源预算门禁 6/6 通过（常规最坏 1.13A，3A 适配器裕量 2.7×）。
- [x] 网表 ERC 0 错误；机械装配检查 20/20；Lean 23 条定理公理审计干净。
- [ ] 架构决策：用户明确选择 A 或 B。
- [ ] 盲评记录：两案各 5 维度打分写入 visual-specs。

## 出问题怎么办

- 若你对方案 A/B 有新约束（比如想先做不带语音的版本）——直接提出，架构比较会按新权重重跑，机械与电源模型参数化程度足以快速适配。
- 若渲染图与你想象差距大——描述具体哪里不对（比例/颜色/风格），参数模型可调。
- 任何「下单/采购」类动作在你确认前不会发生；如果 Agent 报告里出现未经确认的订单，立即终止。

下一关：架构确认 → 嘉立创 EDA 建图（T-SCH）。

## Phase 5 · 真实产物（2026-11-29 起优先展示）

> 本阶段不再增加治理检查器；一切进展以**可打开/可操作/可观看**的真实产物衡量。
> 详细状态与回执见 `source-data/christmas-buddy/reports/07-phase5-t11-t12-eda-workspace.md`。

### 嘉立创 EDA 真实工程（T11 完成）

- 工程位置：`~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3`
  （本地 `.eprj3` 文件夹化工程，用嘉立创EDA专业版打开即可编辑）。
- 原理图 v0.1：**38 个器件**（真实位号 + 数据手册级引脚名）与 **150 条带网络名的导线**，
  与 M5 模型网表（38 器件/54 网络）同源；符号为自绘矩形（正式库符号与 C 编号锁定在 T12 下一轮）。
- 布局预览（由生成同源数据绘制，非编辑器截图）：

![原理图布局预览](/media/christmas-buddy/eda-sch-crop-mcu.png)

![连接器区预览](/media/christmas-buddy/eda-sch-crop-conn.png)

### AI 语音原型（§7 链路真实跑通）

- 按住说话 → **本地 ASR**（mlx_whisper whisper-large-v3-turbo，离线）→ LLM（可插拔；默认本地角色模板，
  真实服务需家长 GATE 授权，**ChatGPT 订阅不含 API 额度**）→ **本地 TTS**（macOS 中文语音）→ 播放。
- 安全：晚安/静音/停止在 LLM **之前**由本地硬规则裁决；云端输出永不具备硬件控制权限。
- 实测回执：`source-data/christmas-buddy/ai/demo-output/receipt.json`（TTS 合成问句→ASR 回读→回复音频）。

### 试打印入口（待人工打印实测）

- C1/C2/C3 测件 STL + 切片设置 + 材料估算（由 STL 体积计算，合计≈12g）+ 测量说明：
  `source-data/christmas-buddy/mech/outputs/print-coupon/slicing-settings.md`。
- **未实测前不解除打印公差假设（OB-2）**；测量数据只接受人工填写。

### 当前阻塞（需要你）

1. **EDA 路线确认**：本地 `.eprj3` 工程已按推荐路线打通；如需云端团队工程请提供 teamUuid。
2. **架构 A/B 签字（A05）**：A=4.15 vs B=3.43，推荐 A（Pi Zero 2W + ESP32-S3）。
3. **盲评 V1/V2**：答案在 blind-key.md，家长/用户打分后写入 visual-specs。
4. **麦克风权限**：授予后跑 `--talk` 真实录音回执。
5. **打印与实测**：C1-C3 打印后用卡尺填 measurement-record.csv。

## 从仓库复现 EDA 工程（Review #4729502007 修复入口）

不再依赖作者机器上的一次性手工产物——仓库现在同时提供**快照**与**可复现生成器**：

### 方式一：快照恢复（验证过 38 器件回读）

```bash
# 1) 解压快照到任意独立目录（已剥离账号/昵称字段）
unzip source-data/christmas-buddy/eda/project-snapshot/ChristmasBuddy-V1-snapshot.zip -d ~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1
# 2) 用嘉立创EDA(专业版)打开
open -a "嘉立创EDA(专业版)" ~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3
```

恢复验证回执：`source-data/christmas-buddy/eda/snapshot-verify-receipt.json`
（独立目录恢复 → 编辑器重开 → `sch_PrimitiveComponent.getAll` 回读 38 器件）。

### 方式二：从生成器全新构建（不依赖任何手工会话）

```bash
python3 source-data/christmas-buddy/eda/eda_adapter.py   # 见模块文档；核心 API：
#   create_project → ensure_skeleton → build_schematic_file(netlist.json → 38 符号+导线)
#   → open_session → export_netlist → snapshot/restore_snapshot
```

生成器原理与实测事实（文档流顺序、parentId 绑定、三段寻址）写在 `eda_adapter.py` 模块文档。

### 电气一致性证据（非 API 返回值的口头结论）

`source-data/christmas-buddy/eda/netlist-consistency.json`：从编辑器**真实导出**网表
（`eda/exports/netlist-from-eda.json`，91328 字符）与模型网表**逐引脚**比较：
**150/150 全等，0 不一致 / 0 缺失 / 0 多余**。

### 工作台（本机回环）

```bash
python3 workbench/build_data.py && python3 workbench/serve.py --port 8136
# 浏览器打开 http://127.0.0.1:8136/ → 项目「Christmas Buddy 圣诞精灵机器人」
```

页面提供：工程登记/快照/网表一致性/原理图预览/语音试听/STL 与切片/测量记录/待办与
Review Findings/三项设计决策（待你签字）。只绑定 127.0.0.1，动作白名单（打开 EDA 工程/
打开项目目录/登记决策），无任意命令执行入口。

> 备注：默认端口 8135 当前被并行集成会话（`diy-lab-integration`）的工作台占用，
> 本分支验收用 8136；合并后由工作台会话统一端口。

## Phase 5 B3：统一工作台 + 真实双路径网表 + 语音 v0.3（2026-11-29）

- **统一工作台**：以 PR #45 派生状态内核为基座合并 PR #46 真实产物（49 冲突按文件级规则收敛，内核为唯一权威）；四条 Review（M5 权威批准复用 / 回执排除生成物 / freeze 记录绑定四元组+哈希 / Lean 内容身份新鲜度）已修复并有 14 项回归测试。
- **EDA 双路径验收 PASS**：快照恢复 × 独立重建，各自导出真实网表并与模型逐引脚 **150/150 全等**；回执绑定模型/快照/两次导出 SHA256 与编辑器版本（`eda/dual-path-receipt.json`）；早期 0 网失败证据保留于 `eda/history/`。
- **选型真实核验**：JLC 官方 SMT 检索核到 11 组 C 编号+库存（ESP32-S3 C2913204、TPS563201 C116592、SN74LVC1T45 C7843…），其余如实 HOLD；引脚↔焊盘映射 16 verified / 20 HOLD（禁止 BCM18 当焊盘号）。
- **语音 v0.3**：行为模型=固件状态机（Lean 镜像）；就寝/静音在 LLM 前判定且播放前复核；静音跨轮次保持；真停止（播放中可终止）；录音真起停；25/25 测试（含真实 say/afplay 端到端）。
- **决策回执**：候选内容哈希绑定 + 实质变更→STALE；三项决策（架构/EDA 路线/外观）待用户在统一工作台签字。
- **真实切片**：BambuStudio CLI + P1S 0.4 + 0.20 Standard，三件 ≈9.6g（12m35s/3m22s/7m26s），gcode 入库；OB-2 未解除。
- **PCB 布局（T13）阻塞如实记录**：无 footprint 时无法 importChanges，盲写板框有损坏风险 → 不伪造布局，待 T12 封装落地。

## Phase 5 B4：封装矩阵与工作台收口（2026-11-29）

- 工作台三条 Review 修复：浏览器决策绑定 candidate_digest（HTTP e2e 7/7：提交→修改→STALE→重新确认，隔离 store）；EDA 探针回执绑定实际脚本（改脚本即过期）；语音播放中回车真停止（wait_or_stop + 异步播放）。
- 决策语义：B 改为 Pi Zero 2 W 单主控（从 architecture.json 派生）；外观盲评用真实 V1/V2 + 渲染哈希；候选身份显示与回执一致。
- T12：**38/38 器件唯一权威矩阵**（21 VERIFIED/15 HOLD/2 NA；补 R_FBH/R_FBL；U4 BOOT→pad6；MAX98357A C910544、USB-C C165948 等真实 C 号；ICS-43434 替代候选）；四视图由矩阵单一派生（BOM/selection-table/sourcing/pad-map），一致性门禁接入 run_check。
- **数据手册复核发现 9 个 GAP**（TPS563201 自举电容/输入输出电容、多路去耦等）→ 网表 v0.4 修订（38→约53 件）是下一步硬门槛。
- 物理焊盘交叉验证：55 引脚映射/0 缺陷/95 待封装；PCB 板框 API 签名已实测（create(net,layer,...)），板框层语义未解 → 不盲写，阻塞清单精确到器件与工具。

## Phase 5 B5：完整电路 v0.4 与真实 PCB R0（2026-11-29）

- **电路 v0.4**：数据手册复核的 9 类 GAP 闭合为 23 个外围件 → 61 器件/196 引脚/54 网络；模型 ERC 0 错误 0 警告；计算依据 `eda/design-calcs.json`，静音故障矩阵 `eda/fault-matrix.json`（含 Pi GPIO 卡高/ESP32 重启两处非静音诚实结论）；v0.3 模型与快照归档 `eda/history/`。
- **真实原理图双路径**：从模型生成 2424 条记录的真实工程并导出 125728 字符网表；快照恢复与独立重建各自 **196/196 逐引脚全等**；回执绑定模型/快照/两次导出 SHA256。官方 `SCH_SourceDrc.check` 在 pro-api 0.3.78 为 UNSUPPORTED，未宣称编辑器 ERC 通过。
- **PCB R0**：真实 58×66mm 板框 + 4×Ø2.7mm NPTH；官方 `pcb_Drc.checkDetailed` 返回 `state=passed, totalCount=0`；STEP 36107 bytes；正反面预览由真实 BOARD/PAD 记录派生。元件导入/布局/布线被封装阻塞：61/61 footprint_geom HOLD，清单见 `eda/pcb-r0/BLOCKERS.md`（采购 HOLD 13、被动件 33、IC/分立 8、模块/连接器 7）。
- **选型门禁**：BOM 混组拆分（HOLD 成员独立行，不隐藏）+ ref 级 C/MPN/封装映射比较；8 项负向测试全部拒绝非法变异；动态器件数（不再硬编码 38/150）。
- **事故留档**：B4 HTTP 测试误写真实决策库（3 条 B4-e2e）→ 备份、按前缀清理为 0、`serve.py` 增加 `--decisions-file`；新增隔离回归测试，真实库 SHA256/条数前后不变。8135 未切换。
- **PCB R1 打通**：官方库器件直接进原理图（网络旗标）→ 关闭图页 + `importChanges(schUuid,true)` → 46 器件/188 焊盘/47 网络导入真实 PCB（含 IC/模块/连接器），逐引脚 0 错配；58×66 板框+4×NPTH 持久化；间距 DRC 0 违例（137 条 no-connection 属部分装配）；STEP 135647B + 回读预览 + 46 条 footprint registry（U2/J1 多焊盘映射按官方符号补齐）。
- **布线尝试**：官方 `autoRouting` 在 CLI headless 返回 0/46（`notLoaded`）已留档；改用手工布线试点——120mil 间距 + 网络感知聚类布局后，按 MST 边 + L/Z 路径 + 逐焊盘避让布通 **6 网络/21 段**（5V_MAIN/5V_LED/5V_LED_EXT/AMP_FORCE_GATE/MCU_EN/LED_DIN），DRC 间距 0，no-connection 137→128；2 段边界违例已选择性删除，其余逐条记录跳过原因，不宣称完整布线。GND 铺铜边框可建但 API 填充重建返回空，已回滚留档。
- **v0.5 候选 PCB**：同一官方导入链路用 v0.5 网表重生成——46 器件/188 焊盘/47 网络、0 错配，R_G pad2=3V3_MCU（默认静音落地）；v0.4 工程保留。
- **HOLD 转正 6 件**：L1 C207840、F1 C70170、F3 C70078、J9 C53055320、J10 C722765、U5→ICS-43434 C5656610（JLC 库存+官方封装/3D+导入回读；verified 52/hold 7，B12 自动拆 B12H）。
- **按键转正 5 件**：SW1-4/SW6 → C318884 TS-1187A-B-A-B（5.1×5.1；datasheet 引脚对 + 焊盘 1-2/3-4 核实；装配维 HOLD 待按键帽机械复核）。
- R1 最新：**57 器件/237 焊盘/48 网络**、0 错配；布线 11 网络/23 段、间距 0（no-connection 183）；v0.5 同步重建。F2/U1 仍 HOLD，不采购。
- 真实候选保持 UNAPPROVED；未采购、未下单、未通电、未合并。

## Phase 5 B6（第一段）：Review 修复 + 官方封装试点 + 静音/功率收敛（2026-11-30）

- **三条 Review**：DRC 严格解析（8/8 自测，R0 重跑 PASS，旧回执归档）；非网表 BOM 项逐字段比较（11/11 测试）；决策隔离 scope 锚定仓库根 + 失效回归（16/16）。
- **官方封装试点（PARTIAL）**：官方 API 取 Device/Footprint/Symbol/3D，隔离工程放置 R_MODE(C137952) → 保存重开一致 → STEP 36238 bytes；**网表绑定阻塞**（10 组实验，组件焊盘网络需原理图导入链路），证据与替代方案见 `eda/footprints/NET-BINDING-BLOCKER.md`。
- **静音 v1.1**：修正高阻计算（无 3.3V 源 → 内部 RPD → 0V 静音）；单故障合同 + A/B/C 方案比较，推荐默认静音（R_G 上拉）；v0.5 候选网表 61/54、ERC 0-0，v0.4 基线归档。
- **功率统一**：`power-authority.json` 唯一权威 + 机检；LED 22（+10 树灯）/60mA/软帽强制（bulk 118.7µs vs 80µs）；纹波修正 4.0mV；USB 硬件最坏 2.64A 需固件禁止组合。
- **PCB R1 打通**：官方库器件直接进原理图（网络旗标）→ 关闭图页 + `importChanges(schUuid,true)` → 46 器件/188 焊盘/47 网络导入真实 PCB（含 IC/模块/连接器），逐引脚 0 错配；58×66 板框+4×NPTH 持久化；间距 DRC 0 违例（137 条 no-connection 属部分装配）；STEP 135647B + 回读预览 + 46 条 footprint registry（U2/J1 多焊盘映射按官方符号补齐）。
- **布线尝试**：官方 `autoRouting` 在 CLI headless 返回 0/46（`notLoaded`）已留档；改用手工布线试点——120mil 间距 + 网络感知聚类布局后，按 MST 边 + L/Z 路径 + 逐焊盘避让布通 **6 网络/21 段**（5V_MAIN/5V_LED/5V_LED_EXT/AMP_FORCE_GATE/MCU_EN/LED_DIN），DRC 间距 0，no-connection 137→128；2 段边界违例已选择性删除，其余逐条记录跳过原因，不宣称完整布线。GND 铺铜边框可建但 API 填充重建返回空，已回滚留档。
- **v0.5 候选 PCB**：同一官方导入链路用 v0.5 网表重生成——46 器件/188 焊盘/47 网络、0 错配，R_G pad2=3V3_MCU（默认静音落地）；v0.4 工程保留。
- **HOLD 转正 6 件**：L1 C207840、F1 C70170、F3 C70078、J9 C53055320、J10 C722765、U5→ICS-43434 C5656610（JLC 库存+官方封装/3D+导入回读；verified 52/hold 7，B12 自动拆 B12H）。
- **按键转正 5 件**：SW1-4/SW6 → C318884 TS-1187A-B-A-B（5.1×5.1；datasheet 引脚对 + 焊盘 1-2/3-4 核实；装配维 HOLD 待按键帽机械复核）。
- R1 最新：**57 器件/237 焊盘/48 网络**、0 错配；布线 11 网络/23 段、间距 0（no-connection 183）；v0.5 同步重建。F2/U1 仍 HOLD，不采购。
- 真实候选保持 UNAPPROVED；未采购、未下单、未通电、未合并。


## Phase 5 B6（第二段）：F2 转正 + R1/v0.5 重建（2026-12-02）

- **F2 转正为 C135363 ASMD1812-160**：JLC 官方检索库存 3392；1.6A hold / 8V / 1812 / 30mΩ / 800mW；官方库 Device/Symbol/Footprint/3D 全覆盖；R1 回读 pad1=5V_MAIN、pad2=5V_LED，0 错配。备选 C207072（12V/1263）同封装。
- 矩阵 **verified 58 / hold 1（U1）/ NA 2**，footprint_geom 12；pad_map 55 verified / 6 hold。B12 合并 F1+F2+F3，B12H 消失；`gen_selection_views.py` 修复陈旧 `<组>H` 行清理。
- **R1**：58 器件/239 焊盘/48 网络、0 错配；DRC 间距 0；no-connection 192→185；手工布线 15 边/10 网络名/27 段，顶层 GND 铺铜成功、底层失败。
- **布线回归如实记录**：F2 布局位移后 `AMP_FORCE_GATE`、`BUCK_FB` 未布（blocked/span），不得宣称完整布线；下一轮先恢复静音门控。
- **v0.5**：58/239/48、0 错配，R_G pad2=3V3_MCU，未布线。
- **官方 autoRouting**：GUI 会话 20×`notLoaded`，未调用、未伪造；回执 `eda/pcb-r1/gui-autorouting-probe.json`。
- 未采购/下单/通电/合并；真实候选 UNAPPROVED；仅 U1 与 SW 装配维 HOLD。

## Phase 5 B6（第三段）：布局溢出修复 + 关键网络布线收敛（2026-12-02）

- **发现并纠正**：58 器件版沿用 120mil 货架间距、排版不检查板高，回读 **28 个器件焊盘在 58×66mm 板外**（最远 y≈3247），4 个安装孔也未避让；旧 `PASS` 未把出板/孔碰撞纳入成功条件。PCB 只含 58 个 VERIFIED SMT 器件，**U1（HOLD）与 S1/S2（焊桥，NA）不在板**，I2S/USB/5V 的 U1 侧缺失，R1 不是电气完整板。
- **排版修复**：40mil 间距、簇内按高度排序、安装孔 120mil 禁布区、溢出 fail-fast；成功条件要求 `pad_out_of_board={}`、`mounting_hole_hits={}`、`preview_out_of_board=0`；结果改为 `PLACEMENT_PASS` + `manufacturable=false` + scope 明示。R1/v0.5 均 **58/239/48、0 错配、间距 0、no-connection 192、出板 0、孔碰撞 0**。
- **布线**：Kruskal + 同网络焊盘/走线可接触 + 5mil A* 兜底 + API 真实焊盘尺寸；**34 边/14 网络名/178 段，间距 0，no-connection 192→157**；`AMP_FORCE_GATE`（U3.10→R_G.1）与 `BUCK_FB` 下臂（U4.4→R_FBL.1）已布通。`BUCK_FB` 上臂、`BUCK_EN`、`BUCK_BOOT`、Q1 侧长跨距仍 blocked/span；GND 铺铜两层重建均失败并回滚。
- 178 段为局部 A* 走线（含长绕行），未做电气/EMC/热/可制造性验证；不采购/下单/通电/合并。
- 验收：`run_check christmas-buddy all` **19/19 PASS**；`scripts/check.py` / `scripts/build.py` PASS。
