# 事故记录：B4 HTTP 测试误写真实决策库（2026-11-29）

## 发生了什么
Phase 5 Batch 4 做决策 API 的 HTTP 端到端测试时，`workbench/serve.py` 只有
`--state-file` 参数，没有独立的决策库参数。测试进程因此使用了默认决策库
`~/Documents/DIY/eda-toolchain/workbench-decisions.json`，写入 3 条 note 前缀为
`B4-e2e` 的测试回执。`--state-file` 隔离的是运行时状态，不隔离决策记录。

## 发现
E2E 跑完后核对真实库，receipts 从 0 变为 3；内容全部是测试 note，没有制造授权、
没有候选批准、没有真实用户决策。真实候选仍为 UNAPPROVED。

## 处置
1. 备份原库为 `workbench-decisions.json.bak-b4`（保留，不删除）。
2. 只删除 note 前缀为 `B4-e2e` 的 3 条记录，复核真实库 receipts=0。
3. 给 `serve.py` 增加 `--decisions-file`（默认仍为真实库，保持正常使用行为）；
   所有测试启动服务时必须显式传入临时库。
4. 后续测试回执声明真实库条数；B5 复核真实库 receipts=0。

## 防复发
- 新增 `workbench/test_decisions_isolation.py`：启动隔离服务 → 向临时库写入 1 条 →
  HTTP 读取可见 → 真实库 SHA256 与 receipts 数前后不变。任一变化即 FAIL。
- 规则：禁止在未显式指定 `--decisions-file` 的情况下运行任何会写决策的 HTTP 测试；
  测试结束必须打印真实库条数。

## 影响范围
仅测试记录误入本机决策库；未进入 Git、未上传、未触发任何制造/采购/通电动作。
真实库现为 0 条（2026-11-29 复核）。
