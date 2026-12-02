# CAD/网表检查器测试治理（Batch3 §四）

检查器本身是受验证的软件产品：其源码全部纳入 M5 manifest BOUND（netlist.py/netlist_tests.py/build_mech.py/openings.py/mech_tests.py/coupon_verify.py/coupon_tests.py/m5_manifest.py）。

## 规则登记（输入/输出/失败条件/负向案例）

| 检查 | 输入 | 失败条件 | 负向案例 |
|---|---|---|---|
| ERC 多驱动/悬空/电压域 | netlist nets | 任一规则触发 | netlist_tests T5/T6n 等 |
| ERC 上拉域（P0-1 类） | passive 两端电压域 | 5V→3V3 逻辑 IN | T1n |
| ERC 驱动隔离（P0-2 类） | 含晶体管下拉网 | 直连推挽 OUT | T2n |
| ERC 翻译器方向（P0-3 类） | translator attrs | DIR 网≠VCCA | T3n |
| ERC LED 链拓扑 | 4 级链 net | DIN 缺失/多源 | T4n |
| 装配布尔/弦长/总高 | 建模实体+参数 | 体积>阈值/弦长不足 | mech_tests 删孔/缩槽 |
| 几何开孔（STEP 重导入） | 导出 STEP 探针 | 探针干涉>1e-6 或面积不足 | mech_tests 三变体 |
| 测件 R1-R6 | 导出 STEP 探针 | 断裂/盲孔/超差/缺孔 | coupon_tests 六案 |
| M5 漂移/一致性/目录哈希 | 真实文件 sha | 漂移/损坏/顺序异常 | 对抗矩阵 A1-A12 |

## 铁律
1. 异常不得转换为 PASS（ coupon_verify 已改为异常上抛，Boolean 空结果才=通过）。
2. UNKNOWN 不自动升级（assembly_check.json unknowns 单列）。
3. 六层证据严格分级：参数 → CAD 构造 → STEP 几何 → STL → 切片 → 实物；当前 STL/切片/实物三层为 NOT_YET（试打印待人工执行）。
4. CAD 修改后 `python3 scripts/verify_all.py` 一键重跑全链（依赖序，含 STEP 重导入）。

## Batch4 检查器覆盖表（§四：正向/负向/故障注入）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| C1 几何（槽位/底板逐槽体积） | coupon_verify R1-R3 全 PASS | coupon_tests 出界/切穿/半切（审查反例 53.6 vs 期望 107.1 → FAIL） | partial-floor 变体 | 本轮输出 |
| C2 几何（贯穿/量规/连通） | R1/R4/R5 全 PASS | 盲孔/缩孔/删孔 FAIL | blind/shrunk/missing 变体 | 本轮输出 |
| C3 几何（封闭孔/包络/实体保留） | R1/R6/R7 全 PASS | 缩窄/顶部缺口/偏移 FAIL | top-notch/offset/shrunk 变体 | 本轮输出 |
| BOM 一致性 | 基线 PASS | A11 缺行诊断 | **A11-FI 禁用检查器后诊断消失（敏感度自检）** | 对抗矩阵 v2 |
| Gerber Manifest | A0 基线 PASS | A5-A8 内容/删/增/重命名各自精确诊断 | 目录规则从 check 中剔除的敏感度分析（A6 注释） | 对抗矩阵 v2 |
| Release 合同 | A0 + Lean 对真实候选 | A12 手工 APPROVED+漂移仍 FAIL | A13 Lean 数据核验 | 对抗矩阵 v2 |

原则执行：测试 PASS 必须意味着目标规则确实执行并拒绝了目标错误；每案独立干净基线+单一注入+精确诊断断言；禁用目标检查器后断言必须失效（A11-FI 模式，可复制到其他检查器）。

## Batch4.2 发布合同收口（PR #36 两条 Review Finding + 批准注册表）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| canonical 规范化（唯一实现） | A14 嵌套符号链接 basename序≠完整路径序：build→check PASS 两轮、哈希稳定 | 修复前反例复现：同一树 build 后立即 canonical hash 不一致 FAIL（PR#36 Review #4727196824） | —（排序统一由 canonical_payload 单点实现） | 对抗矩阵 v3 A14 |
| 批准人身份精确匹配 | Lean thm_registered_exact_approval_manufacturable + reg_caseA | thm_approver_identity_mismatch / reg_caseB（GATE-test vs OTHER）/ reg_caseC（空串） | — | Version.lean + ReleaseCurrent.lean |
| 注册表成员资格 | reg_caseA（记录在表 → 可制造） | reg_case3 哈希不符 / reg_case4 release 不符 / reg_case5 未登记 / reg_case6 空注册表，全部不可制造 | — | ReleaseCurrent.lean（by decide） |
| 批准治理（Python 层） | 真实候选 UNAPPROVED+空注册表 → check PASS | A15 APPROVED 无精确记录 / A16 UNAPPROVED 带记录 → 精确诊断 | **A15-FI 禁用 approval_consistency 后诊断消失** | 对抗矩阵 v3 |
| gen_lean 真实数据映射 | A 真实 Manifest→不可制造断言编译通过；B 隔离 APPROVED Manifest→可制造断言编译通过 | C 批准人不同 / D 记录未登记 / E 四元组变更 → R1 断言 false≠true → **编译失败（Lean 拒绝矛盾数据）** | FI 禁用治理规则后 C/D/E 诊断消失 | manifest_lean_gen_tests 7 案 |

外部信任边界（明确声明）：Lean 证明的是「批准记录在受信任注册表中且字段精确一致」这一结构事实；
现实中批准人的身份与授权真实性由工作台 GATE 门禁与受控批准记录流程负责。任何文档不得宣称
Lean/脚本验证了「现实中的人」的身份。

生产注册表现状：`release_candidate.approval_records = []`（保持为空），真实候选 UNAPPROVED；
测试只使用隔离注册表（isolatedTestRegistry / 临时 Manifest），不写真实文件。

## Batch4.3 双层哈希解环与动态冻结（PR #37 Review #4727422072）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| release_hash（内容身份） | 定版 UNAPPROVED → 批准 → 重建：release_hash 逐位稳定 | N2 PCB/N3 BOM 漂移 → 实时重算不一致；N5 四元组变化 → 旧批准失效（含冻结缺失诊断） | —（实时扫描与 build 共用 scan_artifacts 唯一实现） | gen 测试「解环」案例 + N2/N3/N5 |
| manifest_hash（封套） | 批准元数据变化 → 封套变化而内容身份稳定 | N7 手改登记值 → 重算不一致 FAIL | — | gen 测试 N7 + 解环案例 |
| 合法批准全链 | **POS-B：spec → release_hash → 绑定记录 → 重建 → M5.check PASS → Lean 编译 PASS → 公理审计 PASS**（旧模型数学上不可完成，修复 #4727422072） | N1 旧 release_hash / N4 批准人 / N6 删记录 / N8 改状态各自精确 FAIL | FI 禁用 approval_consistency 后治理诊断消失 | manifest_lean_gen_tests 13 案 |
| 动态冻结注册表 | 混合版本 PCB=2/CAD=1/FW=3/BOM=2 合法冻结+批准 → Python check 与 Lean（thm_mixed_version_* / reg_mixed_exact_match）双 PASS | reg_mixed_not_frozen / reg_mixed_empty_frozen（Lean）；N5 冻结缺失诊断（Python） | — | Version.lean v6 + 生成文件 14 定理 |
| release-spec 受控输入 | build 从 spec 读取（不再硬编码空四元组）；spec↔manifest 一致性比对 | 缺失/结构非法 → build 异常拒绝；手改 manifest 伪造冻结 → spec 不一致 FAIL | — | load_release_spec + check |

生产现状：release-spec.json（UNAPPROVED / 空冻结注册表 / 空批准注册表）；双层哈希规范全文见
`reports/06-two-layer-release-hash.md`。本批后制造验证框架冻结，转入真实 EDA 工程与 PCB Layout。

## Batch4.3.1 Source Commit 固定与 Lean MAP 完整性

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| source_commit 受控固定 | 生命周期 A→B：候选内容提交 A 入 spec → 批准提交 B 后重建：source_commit 仍 A、release_hash 不变、manifest_hash 正确变化、check PASS、Lean+公理审计 PASS | 0-缺失/非法格式/不可达提交 → build 拒绝（不得静默写 null）；G 漂移 A→B → release_hash 变 + 旧批准失效 | —（git_commit 自动 HEAD 已删除；git_commit_reachable 以 merge-base --is-ancestor 校验） | manifest_git_lifecycle_tests 12 案 |
| 工件变更生命周期 | — | H 提交 C（PCB 工件）→ 旧清单 check FAIL（漂移+release_hash）；重建后旧批准不继承（治理 FAIL） | — | 同上 |
| ReleaseCurrent 精确生成一致性 | render_lean（纯函数）落盘；check 用同一函数重新生成逐字节比对；手改后重新 build 自愈 | 手改 currentTuple / currentFrozenRegistry / currentRegistry / R1 定理 / currentApproved（保留正确哈希串）→ 全部 FAIL | — | gen 测试 R-×5 + R-heal |

说明：ReleaseCurrent.lean 自身文件哈希**不**加入任何内容哈希（防循环依赖）；其完整性由
「同 manifest 重渲染逐字节相等」承担。临时目录测试已全部切换为独立临时 Git 仓
（不再依赖真实仓库全局 HEAD）。

## Batch4.3.2 Manifest 清单一致性（最后定点修复）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| ARTIFACT_INVENTORY_MISMATCH（登记清单 ↔ 实时扫描逐字段） | A17-P 重复 build/check 稳定、双哈希不变、generated_at 已变而零漂移（非权威字段证明） | 修复前反例复现：删除 BOUND 登记条目后 check 仍 PASS；修复后 A17 删条目 / A18 增虚构 / A19 logical_name / A20 version_slot / A21 tool_version / A22 目录 files / A23 新增符号链接（skipped_symlinks）/ A24 删 NOT_YET / A25 增虚构 NOT_YET 全部精确 FAIL | **A26-FI 禁用 artifact_inventory_diffs 后诊断消失** | 对抗矩阵 v4（31 案） |
| Manifest 元数据 | schema 唯一受支持版本（m5-release-manifest/3.0）；顶层 product = release_candidate.product（= release-spec.product，经 spec 比对） | A26 顶层 product / A27 schema 篡改 → 专用规则 FAIL | — | 同上 |
| 字段权威性 | 权威字段（schema/product/artifacts/not_yet/release_candidate）参与哈希与逐字段检查；非权威说明字段（date/generated_at/hash_basis/rule/note/tuple_state）仅人读 | — | — | m5_manifest.py NON_AUTHORITATIVE_FIELDS 登记 |

双层哈希语义与 source_commit 生命周期设计未改动；无新增 Lean 定理（52 条保持）。

## Batch4.3.3 CAD 制造工件覆盖完整性

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| REQUIRED_PRODUCT_ARTIFACTS 覆盖规则（双端） | A28-P：scheme_a/scheme_b/print-coupon 以 BOUND 目录工件登记（kind=dir/slot=cad），重复 build/check 双哈希稳定 | A33/A34 从 ARTIFACT_TABLE 删除 scheme_a/scheme_b 登记 → **build 拒绝（重建也不放过）** | **A34-FI 禁用 required_artifact_coverage 后拒绝消失** | 对抗矩阵 v4（39 案） |
| CAD 产物内容身份 | 显式演示：修改 scheme_a/base.step → release_hash 0c678f2b…→0a8fde53…（双层内容身份覆盖 CAD 产物） | A29 改 base.step / A30 删 base.step / A31 新增 STEP（清单漂移）/ A32 改 scheme_b/core/pcb.step → 不重建即 FAIL（目录哈希漂移/清单不一致） | — | 同上 |
| PCB 制造工件分类一致性 | 真实仓 gerber 等保持 NOT_YET（26 BOUND / 10 NOT_YET） | 文件不存在却标 BOUND / 已存在却未升级 → 专用诊断 | — | required_artifact_coverage |

机械交付物登记：scheme_a（32 文件 STEP/STL）、scheme_b（36 文件）、print-coupon（C1-C3 测件 + README + measurement-record.csv），全部走 directory_manifest 确定性目录哈希（临时文件排除、符号链接规则不变）。双层哈希语义、source_commit 生命周期、Lean 定理（52 条）均未改动。

## Batch4.3.4 待办双向闭合与 Gerber 包完整性（M5 冻结批）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| REQUIRED_MANUFACTURING_PENDING 双向闭合 | 真实仓：全部待办登记且分类一致（NOT_YET），check PASS | A36 删 DFM 表登记 → build 拒绝；A37 删 NOT_YET 条目 → 缺失登记；A38 双删 → 两端 FAIL（重建不放过）；A39 不存在伪造 BOUND；A40 已存在保留 NOT_YET；A41 同工件 BOUND+NOT_YET → 重复登记 | **A41-FI 禁用覆盖检查器后缺失登记诊断消失** | 对抗矩阵 v4（53 案） |
| GERBER_PACKAGE_INCOMPLETE | A47 完整六角色包 → BOUND；A42 目录不存在 → NOT_YET（不伪造） | A43 空目录 → build 拒绝（不得 BOUND）；A44 缺 SolderMask×2 / A45 缺 Outline / A46 缺 Drill → build 拒绝；A48 改文件 → 目录哈希漂移；A49 删文件 → 漂移+缺少角色 | **A49-FI 禁用 gerber_package_issues 后拒绝消失** | 同上 |

Gerber 角色映射依据（三分法，不假设固定文件名——角色由文件名**层标识词**判定，大小写/连字符/下划线等价）：
- 实测观察：本地官方嘉立创EDA专业版客户端资源含 `Drill_PTH_Through.DRL` / `Drill_NPTH_Through.DRL` / `Drill_PTH_Through_Via.DRL`（钻孔 .DRL，角色词 drill）。
- 官方资料：docs.lceda.cn / prodocs.lceda.cn「制造输出 → Gerber」导出层命名 Copper_Top/Bottom、SolderMask_Top/Bottom、SilkScreen_Top/Bottom、Outline（项目名前缀可变；2026-11-29 检索）。
- 义务：真实 Gerber 导出后按 OB-1 以实际文件复核角色映射。
- 六必需角色：TOP_COPPER / BOTTOM_COPPER / TOP_SOLDERMASK / BOTTOM_SOLDERMASK / BOARD_OUTLINE / DRILL；丝印/助焊/内层铜等附加文件放行；空目录不得 BOUND；真实仓无 Gerber → NOT_YET（测试夹具仅在临时仓，不冒充生产文件）。

环境事实：本机制造链依赖 Python 3.14 site-packages（cadquery 2.8 / mistune）——`/opt/homebrew/bin/python3.14`；2026-11-29 起默认 `python3` 变为 Homebrew 3.15（无这些依赖），跑全链需用 3.14 解释器或恢复 PATH。

## Batch4.3.4.1 Gerber 层身份识别修复（Review #4729238041）

| 检查器 | 正向 | 负向 | 故障注入 | 证据 |
|---|---|---|---|---|
| LayerIdentity Parser（锚定末尾层标识） | A52 正向前缀包 ChristmasBuddy-* → 六角色全识别、BOUND、check PASS | A50 Codex 反例（Top-Copper_Bottom / Top-SolderMask_Bottom / Top-Outline / Top-Drill_PTH_Through）→ 精确缺 TOP_COPPER + TOP_SOLDERMASK，其余四层正确；A51 反例 build 拒绝；A54 反例 check 端拒绝（不重建） | **A55-FI 换回旧整名 token 集合 parser → 反例零缺失（bug 重现），新 parser 下精确两缺失** | 对抗矩阵（59 案） |
| 前缀污染对抗 | A53 五词（Top/Bottom/Copper/SolderMask/Drill）：缺失层不得被前缀词补足——每个污染文件尾部提供**另一个**合法角色，仅末尾层标识有效 | — | — | 同上 |

规范化规则：大小写不敏感；连字符/空格/下划线等价；SolderMask 与 Solder_Mask 统一；扩展名不参与；项目前缀不参与；角色必须由**末尾完整层标识**匹配（`<prefix>_copper_top` 等，分隔符边界），禁止整段 basename 无序 token 包含判断。

真实制造文件边界：真实仓无 Gerber → 继续 NOT_YET；测试夹具仅临时仓，不冒充生产包；**OB-1 保留**——首次真实嘉立创 EDA 导出后复核本语法，如命名不同建立有官方依据的兼容映射，并核对 PTH/NPTH/Via 钻孔文件对实际钻孔需求的覆盖。
