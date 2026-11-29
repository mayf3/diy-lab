"""Workbench Kernel：把真实工件推导成项目状态，禁止手工维护重复数字。

分层（与 governance 三层证据一致，不得互相冒充）：

- ``sources``   只读真实文件（manifest / 验证回执 / 任务书 / 环境探针）并记录来源与哈希。
- ``derive``    从来源计算派生值（数量、状态、阻塞、过期），每个值都带来源与证据等级。
- ``dag``       任务依赖图 → 就绪 / 阻塞 / 门禁 / 完成（完成必须有验收回执）。
- ``verify``    Spec → Model → Proof → Implementation → Artifact → Runtime → Human 追溯。
- ``gates``     人工门禁与决策回执；方案选择不自动升级为制造授权。
- ``ops``       只读 / 重新生成 / 正式冻结三级操作边界。
"""

SCHEMA_VERSION = "workbench-kernel/1.0"
