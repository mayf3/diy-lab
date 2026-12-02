# christmas-buddy v1 工程任务书（DAG，生成于 2026-11-28）

目标：独立摆放在儿童床边的圣诞主题 AI 互动机器人；借本项目建立 DIY Lab 第一套 AI 硬件研发样板流程。

任务数：21；通道：DOC / ARC / ELEC / MECH / VIS / MODEL / SW / VERIFY；需求覆盖缺少：0。

> 本文件由 `scripts/gen_eng_tasks.py` 生成。任务**状态不在此维护**：工作台从验收检查回执与工件推导，避免手改数字与视图漂移。

## 依赖图

```
T-ADT-1    [DOC  ] 仓库与能力审计
           ← （无，可立即开始）
T-REQ-1    [ARC  ] 需求与验收冻结
           ← （无，可立即开始）
T-ARC-1    [ARC  ] 电子架构 A/B 人工决策
           ← T-REQ-1
T-ELEC-1   [ELEC ] 元件选型与立创编号核实
           ← T-REQ-1
T-ELEC-2   [ELEC ] 原理图与 EDA 工程（可逆候选）
           ← T-ELEC-1
T-ELEC-3   [ELEC ] PCB 布局与 DRC/DFM
           ← T-ELEC-2
T-ELEC-4   [ELEC ] 制造包（Gerber/BOM/CPL/STEP）
           ← T-ELEC-3
T-MEC-1    [MECH ] 机械细化与可打印性
           ← T-REQ-1
T-MEC-2    [MECH ] 试打印与公差实测
           ← T-MEC-1
T-MEC-3    [MECH ] 板壳联合装配
           ← T-ELEC-3, T-MEC-1, T-MEC-2
T-VIS-1    [VIS  ] 视觉约束与渲染
           ← T-REQ-1
T-VIS-2    [VIS  ] 外观盲评与选择
           ← T-VIS-1
T-MDL-1    [MODEL] 数学模型（电源/接口/架构/机械）
           ← T-REQ-1
T-MDL-2    [MODEL] Lean 合同与证明
           ← T-MDL-1
T-MDL-3    [MODEL] 模型↔实现↔工件一致性（MAP）
           ← T-MDL-2
T-SW-1     [SW   ] 软件原型（按键/ASR/GPT/TTS/LED/静音）
           ← T-REQ-1
T-SW-2     [SW   ] 端到端联调
           ← T-SW-1, T-ELEC-2
T-MFG-1    [VERIFY] 制造授权（人工）
           ← T-ELEC-4, T-MEC-3, T-MEC-2, T-SW-2
T-BLD-1    [VERIFY] 装配与首次通电
           ← T-MFG-1
T-TST-1    [VERIFY] 实物测试与验收
           ← T-BLD-1
T-DOC-1    [DOC  ] 教程与工作台归档
           ← T-TST-1
```

## 任务明细

### T-ADT-1 [DOC] 仓库与能力审计

- 负责人：agent｜执行环境：readonly｜授权：none
- 依赖：—
- 输入：source-data/christmas-buddy/tasks/product-spec.json; AGENTS.md
- 输出：reports/00-preresearch-report.md
- 验收：审计覆盖 PR 谱系与工具链实测；可复用/缺失/修复清单齐备
- 机器判据：—｜工件：reports/00-preresearch-report.md
- 风险：审计遗漏并行会话改动——只记录不处理他人未提交文件
- 失效传播：（末端）
- 覆盖需求：—

### T-REQ-1 [ARC] 需求与验收冻结

- 负责人：agent｜执行环境：readonly｜授权：none
- 依赖：—
- 输入：source-data/christmas-buddy/tasks/product-spec.json
- 输出：source-data/christmas-buddy/tasks/product-spec.json
- 验收：REQ-001..REQ-014 均有验收规则且可被任务覆盖（悬空=0）
- 机器判据：—｜工件：tasks/product-spec.json
- 风险：需求漂移导致返工——变更须同步任务书与工作台
- 失效传播：T-ARC-1, T-ELEC-1, T-MEC-1, T-VIS-1, T-MDL-1, T-SW-1
- 覆盖需求：—

### T-ARC-1 [ARC] 电子架构 A/B 人工决策

- 负责人：human｜执行环境：human｜授权：human-decision（门禁 architecture）
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/tasks/product-spec.json; source-data/christmas-buddy/architecture/architecture.md
- 输出：架构决策回执（工作台 GATE）
- 验收：用户在 A/B 比较上明确选择其一（可逆候选不代替签字）
- 机器判据：—｜工件：—
- 风险：架构选择错误导致返工；门禁未关闭时只允许可逆准备
- 失效传播：（末端）
- 覆盖需求：REQ-002, REQ-007

### T-ELEC-1 [ELEC] 元件选型与立创编号核实

- 负责人：agent｜执行环境：local-eda｜授权：none
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/bom.csv; source-data/christmas-buddy/tasks/product-spec.json
- 输出：eda/component-selection.json（含 C 编号与核验日期）
- 验收：关键器件有立创 C 编号与官方数据手册；未核实项标 HOLD
- 机器判据：component_selection｜工件：eda/component-selection.json
- 风险：凭概率下单 → 封装/极性错误；不确定即 HOLD
- 失效传播：T-ELEC-2
- 覆盖需求：REQ-007, REQ-009

### T-ELEC-2 [ELEC] 原理图与 EDA 工程（可逆候选）

- 负责人：agent｜执行环境：local-eda｜授权：human-evidence（门禁 eda_erc）
- 依赖：T-ELEC-1
- 输入：source-data/christmas-buddy/eda/netlist.json; source-data/christmas-buddy/interfaces/interfaces.json
- 输出：本地 .eprj3 工程 + 真实导出网表 + ERC 报告
- 验收：真实导出（.enet）与设计模型逐引脚一致；真实 ERC 已由人执行并留存报告
- 机器判据：eda_netlist_consistency｜工件：eda/eda-project.json
- 风险：无账号/元件库不可用时不得伪造工程
- 失效传播：T-ELEC-3, T-SW-2
- 覆盖需求：REQ-002, REQ-005, REQ-006, REQ-009, REQ-011, REQ-012
- 并行说明：不依赖 T-ARC-1；DRC/ERC 无法由 API 执行（SourceDrc 未实现），由人在编辑器执行

### T-ELEC-3 [ELEC] PCB 布局与 DRC/DFM

- 负责人：agent｜执行环境：local-eda｜授权：none
- 依赖：T-ELEC-2
- 输入：EDA 工程
- 输出：PCB 布局 + DRC 报告 + 板框冻结候选
- 验收：pcb DRC 通过；板框与机械接口一致；未冻结不下单
- 机器判据：pcb_drc｜工件：manufacturing/drc-report.json
- 风险：走线/间距错误；板框与外壳冲突 → 联合装配复检
- 失效传播：T-ELEC-4, T-MEC-3
- 覆盖需求：REQ-007, REQ-012

### T-ELEC-4 [ELEC] 制造包（Gerber/BOM/CPL/STEP）

- 负责人：agent｜执行环境：local-eda｜授权：none
- 依赖：T-ELEC-3
- 输入：PCB 工程
- 输出：manufacturing/gerber/; manufacturing/bom.xlsx; manufacturing/cpl.xlsx; manufacturing/pcb.step
- 验收：六必需 Gerber 角色齐备；BOM/CPL 与网表一致；哈希绑定 manifest
- 机器判据：manufacturing_package｜工件：manufacturing/gerber/, manufacturing/bom.xlsx, manufacturing/cpl.xlsx, manufacturing/pcb.step
- 风险：制造包与设计不一致 → 报废；导出后必须重跑 m5 check
- 失效传播：T-MFG-1
- 覆盖需求：REQ-007

### T-MEC-1 [MECH] 机械细化与可打印性

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/mech/mech_params.json
- 输出：mech/outputs/scheme_a/; mech/outputs/scheme_b/; 装配检查回执
- 验收：装配检查门禁全过；STEP 重导入几何复核；参数三分法标注
- 机器判据：mech_assembly｜工件：mech/outputs/scheme_a/
- 风险：占位尺寸冻结 → 实物装不进；UNKNOWN 不得升级
- 失效传播：T-MEC-2, T-MEC-3
- 覆盖需求：REQ-001, REQ-003, REQ-004, REQ-008
- 并行说明：与电子线并行：不等待原理图/PCB

### T-MEC-2 [MECH] 试打印与公差实测

- 负责人：human｜执行环境：hardware-bench｜授权：human-measurement（门禁 print_measure）
- 依赖：T-MEC-1
- 输入：mech/outputs/print-coupon/
- 输出：measurement-record.csv（实测填写）
- 验收：C1–C3 测件打印并测量；实测值回填，未测项保持空白
- 机器判据：—｜工件：mech/outputs/print-coupon/measurement-record.csv
- 风险：打印公差超 0.2mm 假设 → 冻结前必须实测
- 失效传播：T-MEC-3, T-MFG-1
- 覆盖需求：REQ-008

### T-MEC-3 [MECH] 板壳联合装配

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-ELEC-3, T-MEC-1, T-MEC-2
- 输入：PCB STEP; 外壳 STEP
- 输出：联合干涉报告
- 验收：PCB×外壳布尔干涉 0；接插件净空与开孔一致
- 机器判据：joint_assembly｜工件：mech/assembly_check.json
- 风险：先冻结后联合 → 返工；必须等真实 PCB STEP
- 失效传播：T-MFG-1
- 覆盖需求：REQ-001, REQ-007, REQ-008

### T-VIS-1 [VIS] 视觉约束与渲染

- 负责人：agent｜执行环境：blender｜授权：none
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/visual/visual-specs.json
- 输出：visual-specs 检查回执 + 盲评渲染
- 验收：四色锁定 HEX；渲染来源与披露登记；不得冒充实物
- 机器判据：visual_specs｜工件：source-data/christmas-buddy/visual/visual-specs.json
- 风险：渲染被当作实物 → 必须标注数字模拟
- 失效传播：T-VIS-2
- 覆盖需求：REQ-004

### T-VIS-2 [VIS] 外观盲评与选择

- 负责人：human｜执行环境：human｜授权：human-decision（门禁 visual_blind）
- 依赖：T-VIS-1
- 输入：盲评页; blind-key.md
- 输出：外观选择回执
- 验收：用户在盲评中明确选择；未选择不阻塞共用电子准备
- 机器判据：—｜工件：—
- 风险：评审泄漏答案 → blind-key 不公开
- 失效传播：（末端）
- 覆盖需求：REQ-004, REQ-013

### T-MDL-1 [MODEL] 数学模型（电源/接口/架构/机械）

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/tasks/product-spec.json
- 输出：power/budget.json; interfaces/interfaces.json; architecture/architecture.json; mech/mech_params.json
- 验收：各模型脚本门禁全过；参数来源三分法登记
- 机器判据：models｜工件：power/budget.json, interfaces/interfaces.json
- 风险：模型与实现漂移 → conformance 检查
- 失效传播：T-MDL-2
- 覆盖需求：REQ-009, REQ-010, REQ-014

### T-MDL-2 [MODEL] Lean 合同与证明

- 负责人：agent｜执行环境：lean｜授权：none
- 依赖：T-MDL-1
- 输入：proof/src/
- 输出：proof/verification.json（公理审计回执）
- 验收：lake build 通过；公理在白名单内；违规数 0
- 机器判据：lean_proof｜工件：proof/verification.json
- 风险：证明通过 ≠ 制造通过（三层分工）
- 失效传播：T-MDL-3
- 覆盖需求：REQ-005, REQ-009, REQ-014

### T-MDL-3 [MODEL] 模型↔实现↔工件一致性（MAP）

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-MDL-2
- 输入：proof/traceability.json
- 输出：conformance 回执
- 验收：每条映射的定理/源码/工件都能解析；抽掉任一项负向测试必须失败
- 机器判据：conformance｜工件：proof/traceability.json
- 风险：只改一侧语义 → conformance 抓住
- 失效传播：（末端）
- 覆盖需求：REQ-014

### T-SW-1 [SW] 软件原型（按键/ASR/GPT/TTS/LED/静音）

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-REQ-1
- 输入：source-data/christmas-buddy/interfaces/interfaces.json
- 输出：可运行原型 + 适配器测试
- 验收：状态机适配器合法/非法轨迹 fixtures 全过；静音与优先级实测
- 机器判据：firmware_smoke｜工件：firmware/
- 风险：云端依赖不可用 → 离线状态机仍可验证
- 失效传播：T-SW-2
- 覆盖需求：REQ-005, REQ-006, REQ-012
- 并行说明：不等待 PCB：开发板/主机原型先行

### T-SW-2 [SW] 端到端联调

- 负责人：shared｜执行环境：hardware-bench｜授权：none
- 依赖：T-SW-1, T-ELEC-2
- 输入：原型 + 真实板
- 输出：联调记录
- 验收：真实按键→ASR→GPT→TTS→LED 全链；时延 p50/p95 如实记录
- 机器判据：end_to_end｜工件：—
- 风险：不得用模拟替代真机证据
- 失效传播：T-MFG-1
- 覆盖需求：REQ-006

### T-MFG-1 [VERIFY] 制造授权（人工）

- 负责人：human｜执行环境：human｜授权：human-manufacturing（门禁 fabrication）
- 依赖：T-ELEC-4, T-MEC-3, T-MEC-2, T-SW-2
- 输入：制造包; 联合装配报告; 实测记录
- 输出：制造授权回执（绑定候选哈希）
- 验收：用户确认 SKU/数量/运费/风险；回执绑定当前候选身份
- 机器判据：—｜工件：—
- 风险：未授权下单不可撤销；方案选择不等于制造授权
- 失效传播：T-BLD-1
- 覆盖需求：REQ-007

### T-BLD-1 [VERIFY] 装配与首次通电

- 负责人：human｜执行环境：hardware-bench｜授权：human-power（门禁 first_power）
- 依赖：T-MFG-1
- 输入：到货物料
- 输出：装配记录 + 首通电观察
- 验收：人执行并记录；Agent 不得代替或伪造观察
- 机器判据：—｜工件：—
- 风险：短路/过热；按官方保护与限流步骤
- 失效传播：T-TST-1
- 覆盖需求：REQ-009, REQ-012

### T-TST-1 [VERIFY] 实物测试与验收

- 负责人：shared｜执行环境：hardware-bench｜授权：none
- 依赖：T-BLD-1
- 输入：装配完成整机
- 输出：电源/音频/时延/安全实测报告
- 验收：实测达标或如实记录未达标；模拟证据不得替代实物
- 机器判据：physical_acceptance｜工件：—
- 风险：未实测不得标 verified
- 失效传播：T-DOC-1
- 覆盖需求：REQ-006, REQ-010, REQ-012

### T-DOC-1 [DOC] 教程与工作台归档

- 负责人：agent｜执行环境：python314｜授权：none
- 依赖：T-TST-1
- 输入：全部证据
- 输出：项目页 + 视图
- 验收：check.py/build.py 通过；桌面+手机目检
- 机器判据：site_check｜工件：—
- 风险：文档与证据漂移 → check.py 拦截
- 失效传播：（末端）
- 覆盖需求：REQ-014

