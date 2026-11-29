# PR #45 四项 Review 独立复核（2026-11-29 第二轮）

复核对象：HEAD `671b1fc`（本轮修复后提交于 `feat/workbench-v2-integration`）。
原则：**不以 GitHub 的 outdated 状态代替验证**。四条评论的 `line` 均已因文件重写变空，
因此逐条按“当前代码 + 可执行证据”核对，而不是看行号是否还在。

## 结论速览

| Finding | 原问题 | 当前实现 | 独立验证 | 结论 |
|---|---|---|---|---|
| #4729587868 P1 | 批准记录非空即授权，旧哈希/空冻结表也能关闭制造门禁 | `derive` 不再有任何资格规则；`kernel/adapters/m5.py` 直接调用 `m5_manifest.py` 的 `approval_consistency` 等函数，输出七态阶梯 | `test_kernel.GateTests`（旧记录/空注册表不关闭）；`test_freeze_flow`（旧候选授权拒绝、合法授权关闭） | **RESOLVED** |
| #4729587872 P2 | Lean 检查自己重写 verification.json，导致刚成功的回执立即 stale | 回执 2.0 区分 inputs/outputs；verification.json 是 lean 的 output 不参与新鲜度；ReleaseCurrent.lean 是 input；生成文件头改嵌 release_hash（不再嵌 generated_at） | `test_kernel.ReceiptFreshnessTests`；实际连续 build 后 `stale=[]`；`test_lean_receipt_does_not_self_invalidate_on_output_rewrite` | **RESOLVED** |
| #4729587874 P2 | freeze 写入 `release=产品名`、`releaseHash=null`，build 无法生成 Lean | `release=四元组 dict`、`releaseHash` 由 M5 自己的 `release_hash()` 对冻结后候选计算；`--approve` 校验授权回执与候选绑定 | `test_freeze_flow` 全链（build/check/Lean/Gate），隔离副本内 APPROVED；生产仍 UNAPPROVED | **RESOLVED** |
| #4729587875 P2 | `st_mtime`（Unix 秒）与 `toordinal()*86400`（公元纪日）比较，永远不 stale | 删除该比较；Lean 现势性由 `lean_proof` 回执（输入内容身份）判定 | `grep -r toordinal workbench/` 无结果；`derive.proof.currency_basis` 声明基于回执 | **RESOLVED** |

## 逐条证据

### #4729587868（P1）当前候选批准资格

- `workbench/kernel/derive.py:187` 只读取 `ladder["approved"]["value"]`（由适配器得出）且要求
  `m5["available"]`；文件内不再出现 `approval_records` 非空判断、四元组完整性判断或
  `approval_state == "APPROVED"` 的本地规则。
- `workbench/kernel/adapters/m5.py:77-96` 逐项调用权威函数：
  `scan_artifacts` → `artifact_inventory_diffs` → `required_artifact_coverage` →
  `manifest_hash` → `release_hash`（实时）→ `approval_consistency`。
- 制造门禁 `workbench/kernel/gates.py` 使用 `manufacturing.authorized`；该值来自
  `ladder.approved`，而不是任何本地简化规则。
- 反向验证：
  - `GateTests.test_manufacturing_receipt_requires_complete_candidate`：候选不完整 → 门禁不关。
  - `GateTests.test_manufacturing_receipt_closes_only_matching_candidate`：候选哈希变化 → 旧授权失效。
  - `test_freeze_flow`：旧（全 None 候选）授权请求被 freeze 拒绝（“绑定候选不一致”）。
- 验证器不可用路径：`m5.available=False` 时 `manufacturing.authorized=False`，drift 增加
  “M5 验证器不可用（一切制造结论 HOLD）”。

### #4729587872（P2）Lean 回执自我失效

- `workbench/kernel/checks.py:57`：lean_proof 的 `outputs=[proof/verification.json]`；
  其 `inputs` 是 proof 源、lakefile、验证脚本与 **ReleaseCurrent.lean**（作为编译输入绑定）。
- `workbench/kernel/receipts.py:121`：任何检查的自身回执文件按后缀排除（含 space-buddy 路径）。
- `source-data/christmas-buddy/m5_manifest.py::render_lean` 头部改为
  `@ release <release_hash[:12]>`；连续两次 build 的 ReleaseCurrent.lean 哈希一致
  （`ba63df5b…` 两次相同）。
- 实测：完整构建后 `receipts.load_receipts(...)` 返回 `stale=[]`；此前失败的
  `eda_schematic` 已由真实导出（pinInfoMap.net）替代并通过。

### #4729587874（P2）freeze 合法批准记录

- `workbench/freeze.py:137-138`：写入
  `{"release": dict(tuple), "releaseHash": candidate_hash, "approver": ..., "decisionReceipt": ...}`；
  `candidate_hash = m5_adapter.compute_release_hash(base, tuple)`（M5 自己的哈希实现）。
- `--approve` 前置：四元组完整、在 `frozen_registry`、决策回执 `authorization_kind=manufacturing`、
  `choice=authorize`、`candidate.release_hash` 等于当前候选。
- `workbench/test_freeze_flow.py` 在 `dist/` 隔离副本完成：
  冻结 → build/check → 旧授权拒绝 → Lean → 人工回执 → APPROVED 写入 → build/check → Lean（R1 通过）
  → `gates.evaluate_gates` 制造门禁关闭 → 首次通电仍关闭；并断言生产 `release-spec.json` 未变。

### #4729587875（P2）Lean 新鲜度纪元

- `grep -rn toordinal workbench/` → 无结果。
- `derive.py::_lean_currency` 读取 `lean_proof` 回执：必须 `status=PASS` 且 `stale=False`；
  `proof.currency_basis` 明确写“回执（输入内容身份绑定），非文件 mtime”。
- 回执按 `inputs` 内容哈希判定（receipts.input_snapshot），含 realpath 归一化。

## 制造批准仍保持禁用

- UI：项目决策页制造授权两个按钮 `disabled=true`，title 注明需隔离验收 + CLI。
- 服务端：`POST /api/decisions {gate:fabrication}` 返回 **403**
  `manufacturing_approval_disabled`（实测；普通非法选择返回 400，未创建回执）。
- `workbench/ROLLBACK.md` 保留旧版工作台与 LaunchAgent 回滚入口。

## 未解决的边界（不冒充 RESOLVED）

- `eda_schematic`/ERC：真实网表导出已可用（见 reports/09、10），但 **ERC 只能 GUI 执行**；
  T-ELEC-2 因此保持 `gated`（eda_erc 门禁未关闭）。
- PCB 板框：`pcb_PrimitiveLine.create` 在本版本内部报错；已停止探测，转为 GUI 步骤 + 人工回执
  （`eda_pcb_outline` 门禁），未声称已建板框。
- 这两项属于外部编辑器能力/人工操作边界，不是本 PR 代码缺陷。
