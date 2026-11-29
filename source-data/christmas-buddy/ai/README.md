# Christmas Buddy · AI 语音原型（Phase 5 §7）

## 当前真实状态（2026-11-29 实测）

| 环节 | 实现 | 状态 |
|---|---|---|
| ASR（语音转文字） | mlx_whisper + `mlx-community/whisper-large-v3-turbo`（本机已缓存，**离线可用**） | ✅ 实测回读成功（见 demo-output/receipt.json） |
| TTS（文字转语音） | macOS `say -v Tingting`（F32@22050 WAV） | ✅ 实测生成中文应答音频 |
| 录制 | ffmpeg avfoundation（需系统麦克风权限） | ⏳ 待人工授权麦克风后测（--talk 模式已就绪） |
| LLM（对话） | 可插拔：`template`（本地角色模板，演示）/ `openai` 兼容（需自备 Key） | ⏳ 真实服务授权待定 |

## LLM 服务核实的诚实边界（重要）

- **ChatGPT 订阅不自动包含 API 调用额度**——不能假设已订阅即可程序化调用。
- 可选路径与成本量级（2026-11 官方定价，需以当日官网复核）：
  - OpenAI API（GPT-4.1-mini / GPT-4o-mini 档）：按 token 计费，儿童短句场景单次约 0.001–0.01 元量级；需独立充值。
  - 本地小模型（Ollama/MLX 已部署则零边际成本，需本机内存与质量评估）。
  - 阶段建议：先用 template 走通全链路与安全门，再由家长在工作台 GATE 决定接哪个真实服务。
- 未授权前不得产生任何调用费用；本仓库脚本默认 template 提供者。

## 安全模型（三层，云端模型不可绕过硬件控制）

1. **本地安全控制面**（voice_loop.security_gate）：晚安/静音/停止等指令在 LLM **之前**按硬规则裁决；
2. LLM 输出仅为**内容输入**（文本），永不具有 GPIO/音频通道/电源控制权限；
3. 家长控制 `parental.json`：音量上限、就寝时段、录音留存 off、离线友好提示。

## 隐私

- 默认**不保存儿童录音**：处理完成即删临时文件；`--keep-audio` 仅用于自检留证。
- 云端调用（若启用）仅发送 ASR 文本，不发送音频；发送前本地过滤（可扩展）。

## 角色设定（TTS 前处理用）

圣诞小精灵：短句、温和、具体、不吓唬孩子；不说教；每次最多两个问题；涉及安全话题（火、电、陌生人）转为提醒找家长。

## 运行

```bash
python3 voice_loop.py --selftest        # 无麦克风自检（真实 ASR/TTS）
python3 voice_loop.py --talk            # 按住回车说话（需麦克风权限）
python3 voice_loop.py --asr <wav>       # 只转写
```

## 下一步（待 GATE）

- 家长授权麦克风 → 真实录音回执（--talk）。
- 家长选择 LLM 服务（template 之外）→ 接真实 API（费用授权）。
- 表情同步：voice_loop 输出的情绪标签 → 32-LED 链（与 PCB J5-J8 对接）。
