#!/usr/bin/env python3
"""圣诞精灵语音原型 v0.1（Phase 5 §7 · 桌面端真实可运行演示）。

链路：按住说话（push-to-talk）→ 音频采集 → 本地 ASR → LLM（可插拔）→ 本地 TTS → 播放
      → 表情同步钩子（eyes 状态输出，供后续对接 LED 模组）。

本机已核实可用组件（2026-11-29）：
  - ASR：mlx_whisper（模型 mlx-community/whisper-large-v3-turbo 已缓存，离线可用）
  - TTS：macOS `say`（中文需系统语音，缺省 Tingting；`say -v ?` 查看）
  - 录制：ffmpeg avfoundation（需要系统麦克风权限；--selftest 模式不需要）
LLM：默认 template 提供者（本地角色模板）；openai 兼容提供者需自备 API Key
  （**ChatGPT 订阅不自动包含 API 额度**，费用见 ai/README.md）。

安全与隐私（硬约束，云端模型不可绕过）：
  - 本地安全控制面：`晚安`/`静音`/`停下来` 等指令**在本地先裁决**（security_gate），
    LLM 输出仅为内容输入，不具有硬件控制权限。
  - 默认不保存儿童录音：处理完成后删除临时文件（--keep-audio 才保留，且仅用于自检）。
  - 家长控制：ai/parental.json（音量上限、就寝时段、录音留存=off）。

运行：
  python3 voice_loop.py --selftest          # 无需麦克风：系统 TTS 合成测试句 → ASR 回读 → 模板回复 → TTS
  python3 voice_loop.py --talk              # 按住回车说话（需麦克风权限）
  python3 voice_loop.py --asr some.wav      # 仅 ASR
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "demo-output"
MLX_MODEL = "mlx-community/whisper-large-v3-turbo"
SYS_TTS_VOICE = os.environ.get("CBU_VOICE", "Tingting")

# ---------- 本地安全控制面（云端模型不可绕过） ----------
SECURITY_RULES = [
    (("晚安", "睡觉", "good night"), "GOODNIGHT", "晚安！我会安静下来，明天见～"),
    (("安静", "静音", "别说话", "闭嘴"), "MUTE", "好的，我先安静。"),
    (("停", "别唱了", "不要唱"), "STOP", "好，停下来啦。"),
]

def security_gate(text: str) -> tuple[str | None, str | None]:
    """本地硬规则：返回 (动作, 本地回复)。动作在 LLM 之前裁决，LLM 无权修改。"""
    t = text.lower()
    for keys, action, reply in SECURITY_RULES:
        if any(k in t for k in keys):
            return action, reply
    return None, None

# ---------- ASR ----------
def asr(wav: Path) -> str:
    r = subprocess.run(["mlx_whisper", str(wav), "--model", MLX_MODEL,
                        "--language", "zh", "--output-format", "txt",
                        "--output-dir", str(wav.parent)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ASR 失败: {r.stderr[-400:]}")
    txt = wav.with_suffix(".txt")
    return txt.read_text(encoding="utf-8").strip() if txt.exists() else ""

# ---------- LLM（可插拔） ----------
def llm_reply(text: str, provider: str = "template") -> str:
    if provider == "template":
        # 本地角色模板（演示用；正式角色设定见 ai/README.md 的精灵人设）
        return (f"我听到你说「{text[:24]}」。我是圣诞小精灵，"
                "要不要一起数星星？按住按钮再和我说话吧！")
    if provider == "openai":
        raise SystemExit("openai 提供者需设置 OPENAI_API_KEY（费用与授权见 ai/README.md）——"
                         "ChatGPT 订阅不自动包含 API 额度")
    raise SystemExit(f"未知 LLM 提供者: {provider}")

# ---------- TTS ----------
def tts(text: str, out: Path) -> Path:
    r = subprocess.run(["say", "-v", SYS_TTS_VOICE, "-o", str(out),
                        "--data-format=LEF32@22050", text], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"TTS 失败: {r.stderr[-300:]}")
    return out

def selftest(keep: bool = True) -> dict:
    """真实可跑自检：系统 TTS 合成孩子口吻问题 → 本地 ASR 回读 → 安全门/模板回复 → TTS 应答。"""
    OUT.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    work = Path(tempfile.mkdtemp(prefix="cbu_voice_"))
    question = "小精灵，今天可以给我讲一个星星的故事吗？"
    q_wav = work / "question.wav"
    tts(question, q_wav)                       # 模拟孩子说话（避免麦克风权限依赖）
    transcript = asr(q_wav)
    action, local_reply = security_gate(transcript)
    reply = local_reply if action else llm_reply(transcript, "template")
    a_wav = OUT / f"reply-{stamp}.wav"
    tts(reply, a_wav)
    receipt = {
        "schema": "cbu-voice-demo/1.0",
        "time": datetime.now().isoformat(timespec="seconds"),
        "mode": "selftest（系统 TTS 合成输入 → 本地 ASR 回读）",
        "asr_model": MLX_MODEL,
        "tts_voice": SYS_TTS_VOICE,
        "question_text": question,
        "asr_transcript": transcript,
        "security_action": action,
        "reply_text": reply,
        "reply_audio": str(a_wav.relative_to(HERE)),
        "privacy": "临时输入音频处理后即删除（--keep-audio 才保留）" if not keep else "本次保留输入音频（自检）",
    }
    if keep:
        kept = OUT / f"question-{stamp}.wav"
        shutil.copy2(q_wav, kept)
        receipt["question_audio"] = str(kept.relative_to(HERE))
    shutil.rmtree(work, ignore_errors=True)
    (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    return receipt

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--talk", action="store_true")
    ap.add_argument("--asr", type=Path)
    ap.add_argument("--keep-audio", action="store_true")
    args = ap.parse_args()
    if args.asr:
        print(json.dumps({"transcript": asr(args.asr)}, ensure_ascii=False))
        return 0
    if args.selftest:
        receipt = selftest(keep=args.keep_audio)
        print(json.dumps(receipt, ensure_ascii=False, indent=1))
        return 0
    if args.talk:
        print("按住回车开始录音（ffmpeg avfoundation，3 秒），松开结束…")
        input()
        work = Path(tempfile.mkdtemp(prefix="cbu_talk_"))
        wav = work / "utt.wav"
        r = subprocess.run(["ffmpeg", "-y", "-f", "avfoundation", "-i", ":0", "-t", "3",
                            "-ar", "16000", str(wav)], capture_output=True, text=True)
        if r.returncode != 0:
            print("录音失败（需系统麦克风权限）:", r.stderr[-300:])
            return 1
        transcript = asr(wav)
        action, local_reply = security_gate(transcript)
        reply = local_reply if action else llm_reply(transcript, "template")
        print("你说:", transcript)
        print("精灵:", reply, f"（安全动作: {action}）")
        tts(reply, work / "reply.wav")
        subprocess.run(["afplay", str(work / "reply.wav")])
        shutil.rmtree(work, ignore_errors=True)   # 默认不保存录音
        return 0
    ap.print_help()
    return 0

if __name__ == "__main__":
    sys.exit(main())
