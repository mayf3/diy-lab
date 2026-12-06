# Christmas Buddy V1 软件原型（离线可验证）

> 这是**软件线原型**，不是已装配的机器人。真实 ASR/GPT/TTS、真机音频与端到端时延尚未实测；
> 任何“对话成功”的描述都只指离线确定性后端。

## 组成

| 文件 | 作用 |
|---|---|
| `state_machine.py` | 与 Lean `ChristmasBuddy.StateMachine.step` 逐分支镜像的转移函数 |
| `pipeline.py` | 按键 → ASR → GPT → TTS → LED/静音 的编排；离线后端 + 云端后端占位 |
| `smoke.py` | 验收脚本：穷举 84 个转移与 Lean 比对、不变量、端到端场景 |

## 运行

```bash
python3 source-data/christmas-buddy/firmware/smoke.py
```

退出码 0 表示全部 `[PASS]`。

## 诚实边界

- `OfflineBackends`：确定性假数据，用于验证状态机与时序；**不代表识别/生成质量**。
- `CloudBackends`：只有设置 `CB_ASR_URL` / `CB_LLM_URL` / `CB_TTS_URL` 才可能工作；
  未配置时抛 `BackendsNotConfigured`，不会伪造一次成功调用。真实客户端与联调仍是未完成项。
- 时延 `latencies_ms` 是离线处理的本地耗时，不能当作云端 p50/p95。
- 音频“输出”仅写入内存列表，没有真实 I2S/功放；硬件验证属于 T-SW-2 / T-TST-1。

## 与模型的关系

`smoke.py` 直接解析 `proof/src/ChristmasBuddy/StateMachine.lean` 的 `step` 规则，
按模式顺序求值，再与 Python 实现逐项比较。任何一侧私自改语义都会导致 84 项中至少一项不一致。

晚安键优先级按 Lean 模型：`sleep` 在**所有状态**下进入 Goodnight；Goodnight 只被 `wake` 拉出
（`fatal` 也不能覆盖晚安）。这与“故障优先”的直觉相反，是有意为之的儿童安全设计。
