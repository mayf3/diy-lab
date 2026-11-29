# 本机硬件工作台 V2

面向本机、回环地址、只读为主的硬件工程工作台。它把两个真实项目（Christmas Buddy、Space Buddy R1）的工件、检查回执、Lean 证明、任务 DAG 与人工门禁集中到 <http://127.0.0.1:8135/>。

V2 的核心变化：**工作台不再保存第二份事实**。阶段、数量、通过与否、门禁状态全部由 `workbench/kernel` 从真实文件推导；`web/workbench.json` 是可重建的派生视图。

## 启动

```bash
python3 workbench/build_data.py        # 重建派生视图（含实时环境探针）
python3 workbench/serve.py             # 启动 8135
python3 workbench/serve.py --check     # 只做环境检查后退出
```

服务只依赖 Python 标准库；CAD/Lean 检查需要 `python3.14`（见 `env-contract.json`）。

Mac 桌面入口：`python3 workbench/install_macos.py`。

## 分层

```
真实工件 ─┐
检查回执 ─┼─► workbench/kernel ─► build_data.py ─► web/workbench.json ─► 浏览器
决策回执 ─┤        │
环境探针 ─┘        └─► DAG / 门禁 / 追溯 / 过期判定
```

| 模块 | 职责 |
|---|---|
| `kernel/sources.py` | 只读事实适配器；两个项目差异显式声明 |
| `kernel/receipts.py` | 运行受控检查、写回执、用源码树摘要判定过期 |
| `kernel/derive.py` | 派生值（值/来源/版本/时间/证据等级/过期/原因） |
| `kernel/dag.py` | 任务 DAG 状态：done/ready/blocked/gated/stale/failed |
| `kernel/verify.py` | Spec→Model→Proof→Impl→Artifact→Runtime→Human 七层追溯 |
| `kernel/gates.py` | 人工门禁与决策回执；方案选择≠制造授权 |
| `kernel/envprobe.py` | 环境合同与实时探针 |
| `kernel/adapters/m5.py` | **唯一权威**制造资格：直接调用 m5_manifest.py 的真实函数，输出七态阶梯 |
| `kernel/ops.py` | 只读 / 重新生成 / 正式冻结三级操作 |
| `kernel/conformance.py` | 追溯映射的 MAP 校验与负向注入 |
| `knowledge/lessons.json` | PR #28–#43 工程经验库（机器可读） |

## 操作分级

| 级别 | 入口 | 是否改工件 |
|---|---|---|
| 只读 | HTTP `/api/workbench`、`/api/status`、`/api/decisions` | 否 |
| 重新生成 | `python3 workbench/run_check.py <project> <check\|all>` | 是（生成物/回执） |
| 正式冻结 | `python3 workbench/freeze.py ...`（需人工回执） | 是（候选身份） |

HTTP **不提供任意命令执行**。页面能写的只有本人备注与人工决策回执。

## API

| 请求 | 结果 |
|---|---|
| `GET /api/workbench` | 完整派生视图（项目、DAG、验证、门禁、环境） |
| `GET /api/status` | EDA 应用/CLI/桥接/激活/往返的实时状态 |
| `GET /api/decisions` | 门禁定义、回执、存储位置 |
| `POST /api/decisions` | `{project,gate,choice,note?}` → 结构化回执 |
| `GET /api/operations` | 三级操作说明 |
| `GET /api/notes` / `POST /api/notes` | 本人备注（仓库外，原子写） |
| `POST /api/actions` | 仅打开已登记 EDA 应用或项目目录 |
| `GET /documents/<id>` | allowlist 文档 |

所有 POST 需要 `Origin`、`Content-Type: application/json`、`X-Workbench-Request: 1`；不提供 CORS。

制造授权额外要求 `confirm_manufacturing` 与 `acknowledge_irreversible`；回执绑定 `release_hash`，候选或内容变化后旧授权自动失效。**普通方案选择永远不会关闭制造门禁。**

## 状态与证据规则（A4 回执模型）

- 派生值必须带 `source`、`as_of`、`evidence`、`stale`。
- 每个检查声明 `inputs / outputs / external / toolchain`：
  新鲜度只看 **inputs 的内容身份**（不看 mtime）；outputs（如 `verification.json`）不参与，
  防止检查自己的产物把自己作废；仓库外 EDA 工程按内容快照绑定；工具链版本变化即过期。
- Manifest 通过 `m5_dynamic` 成为 M5 回执的真实输入；修改 Manifest 或检查器本身都会使回执失效。
- 运行前后各算一次输入摘要：变化 → `INPUT_CHANGED`，不得记为有效 PASS。
- 回执校验 project/check 身份与 scope 声明；不得复用其他检查的 scope。

## 制造资格七态（A2，不得互相冒充）

`工件存在 → 验证通过 → 候选冻结 → 发布批准 → 允许下单 → 允许首次通电 → 实际通电观察`

- 全部由 `kernel/adapters/m5.py` 调用 `m5_manifest.py` 的真实函数推导；工作台**不维护第二套规则**。
- 验证器不可用 / 证据缺失 / 候选不匹配 → 全部 HOLD。
- **本版本 HTTP 层禁用制造批准**（`manufacturing_approval_disabled`）：隔离全链验收
  `workbench/test_freeze_flow.py` 通过后，由本人在本机执行 `workbench/freeze.py --approve`。
- Manifest 漂移由工作台逐工件重算哈希发现，不依赖手工登记。
- 门禁状态来自 `~/Documents/DIY/eda-toolchain/workbench-decisions.json`（仓库外）。
- 任务状态不写进任务书；`tasks/*.tasks.json` 只含验收判据（check 名/工件路径）。

## 测试

```bash
python3 -m unittest discover -s workbench -p 'test_*.py' -v
python3 workbench/kernel/conformance.py --check --negative
```

`test_consistency.py` 会重建 `workbench.json` 并逐字段比较，防止手工编辑派生视图；`test_kernel.py` 覆盖 DAG 不变量、门禁规则、回执过期与此负向注入。

## EDA 工程写入锁（A3）

- 身份 = 工程真实路径（realpath）哈希；换工作树绕不过同一把锁。
- `python3 workbench/eda_lease.py status|acquire|verify|renew|release`
- 任何写入脚本必须 `verify` 租约；`scripts/eda_connect.py` 是受控写入口（默认 dry-run）。
- 持锁进程死亡或心跳超时可被 `acquire` 安全回收，事件历史保留在租约文件。

## 回滚

见 `workbench/ROLLBACK.md`（旧版工作树、LaunchAgent 备份、制造批准禁用说明）。

## 已知边界

- `python3`（3.15）没有 cadquery/mistune；全链必须用 `python3.14`。环境探针会显示这条漂移。
- EDA 探针只读；不放置器件、不连线、不导出制造文件。
- 真实 ASR/GPT/TTS 与真机音频未实测（见 `source-data/christmas-buddy/firmware/README.md`）。
- 工作台不读取激活文件、不保存账号凭证、不自动打板/下单/付款/烧录。
