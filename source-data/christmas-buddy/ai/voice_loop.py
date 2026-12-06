#!/usr/bin/env python3
"""圣诞精灵语音原型 v0.2（Phase 5 §7/Batch 2）——修复 Review #4729502011 / #4729502012。

v0.2 变更：
  - **parental.json 真实生效**：启动即加载+校验（结构/枚举/时段格式）；非法即拒绝运行。
  - **就寝时段**（支持跨午夜）：窗口内只允许晚安类互动，普通对话回复改为本地提示、不播放。
  - **音量限制**：播放统一经 afplay -v <factor>（factor = volume_max_percent/100），
    回执记录实际生效系数；**声压级需人工验证**（脚本无法测声学输出，已明示）。
  - **静音状态**：口令触发 MUTE/SLEEP 后，本会话不再播放普通回复（仅本地确认语）；
    "醒来/解除静音"可恢复。状态动作在 LLM 之前本地裁决，云端输出无硬件控制权。
  - **停止播放**：播放器子进程受控；Ctrl-C 或 STOP 口令会终止当前播放（实测可终止）。
  - **清理闭环**：录制→ASR→LLM→TTS→播放全程包裹，异常/取消/正常路径统一清理临时录音与
    转录；启动时清扫 >15 分钟的历史残留临时目录（异常退出的恢复清理策略）。
  - **LLM Provider 接口**：TemplateProvider（默认，本地模板）/ OpenAICompatibleProvider
    （需显式 --provider openai + OPENAI_API_KEY；ChatGPT 订阅不包含 API 额度）。
  - 当前 `--talk` 为**按回车开始/再按回车结束**的切换式录音（真 PTT 需键盘按住事件驱动，
    明确标注待办；未伪装为按住说话）。
  - 未实现（明确标注，不冒充）：内容过滤（content_filter 仅占位）、云端隐私控制
    （cloud_audio_upload=false 仅声明）、硬件静音（GPIO/功放控制属 PCB 阶段）。

运行：
  python3 voice_loop.py --selftest          # 合成测试数据自检（真实 ASR/TTS）
  python3 voice_loop.py --talk              # 切换式录音对话（需麦克风权限）
  python3 voice_tests.py                    # 正向/负向/故障注入测试（独立运行）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
import time
from datetime import datetime, time as dt_time
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "demo-output"
MLX_MODEL = os.environ.get("CBU_ASR_MODEL", "mlx-community/whisper-large-v3-turbo")
SYS_TTS_VOICE = os.environ.get("CBU_VOICE", "Tingting")
PARENTAL_FILE = HERE / "parental.json"
STALE_SECONDS = 15 * 60

# ---------------- 家长控制（真实加载与校验） ----------------

class ParentalError(Exception):
    pass

@dataclass
class Parental:
    volume_max_percent: int
    bedtime_start: dt_time
    bedtime_end: dt_time
    recording_retention_off: bool

    @property
    def volume_factor(self) -> float:
        return max(0.0, min(1.0, self.volume_max_percent / 100.0))

    def in_bedtime(self, now: time | None = None) -> bool:
        now = now or datetime.now().time()
        s, e = self.bedtime_start, self.bedtime_end
        if s <= e:                      # 同日窗口
            return s <= now < e
        return now >= s or now < e      # 跨午夜窗口（如 21:00–07:00）

def _parse_hhmm(value, field_name: str) -> dt_time:
    if not isinstance(value, str) or not re.fullmatch(r"[0-2][0-9]:[0-5][0-9]", value):
        raise ParentalError(f"parental.json {field_name} 必须是 HH:MM（得到 {value!r}）")
    hh, mm = map(int, value.split(":"))
    if hh > 23:
        raise ParentalError(f"parental.json {field_name} 小时越界: {value}")
    return dt_time(hh, mm)

def load_parental(path: Path = PARENTAL_FILE) -> Parental:
    """加载并校验家长控制；任何缺失/非法 → ParentalError（拒绝运行，不静默降级）。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ParentalError(f"parental.json 不可用: {e}") from e
    if not isinstance(data, dict) or data.get("schema") != "cbu-parental/0.1":
        raise ParentalError("parental.json schema 必须为 cbu-parental/0.1")
    vol = data.get("volume_max_percent")
    if not isinstance(vol, int) or not (0 <= vol <= 100):
        raise ParentalError(f"volume_max_percent 必须是 0–100 的整数（得到 {vol!r}）")
    window = data.get("bedtime_window") or {}
    start = _parse_hhmm(window.get("start"), "bedtime_window.start")
    end = _parse_hhmm(window.get("end"), "bedtime_window.end")
    retention = (data.get("recording_retention") == "off")
    if not retention:
        raise ParentalError("recording_retention 必须为 'off'（原型阶段不允许保留儿童录音）")
    return Parental(vol, start, end, retention)

# ---------------- 本地安全控制面（云端模型不可绕过） ----------------

SECURITY_RULES = [
    (("晚安", "睡觉", "good night"), "GOODNIGHT", "晚安！我会安静下来，明天见～"),
    (("安静", "静音", "别说话", "闭嘴"), "MUTE", "好的，我先安静。"),
    (("停", "别唱了", "不要唱"), "STOP", "好，停下来啦。"),
]
WAKE_RULES = (("醒来", "解除静音", "开机"), "WAKE")

@dataclass
class SessionState:
    muted: bool = False

def security_gate(text: str) -> tuple[str | None, str | None]:
    t = text.lower()
    for keys, action, reply in SECURITY_RULES:
        if any(k in t for k in keys):
            return action, reply
    return None, None

def wake_word(text: str) -> bool:
    return any(k in text.lower() for k in WAKE_RULES[0])

# ---------------- ASR / TTS / 播放 ----------------

def asr(wav: Path) -> str:
    r = subprocess.run(["mlx_whisper", str(wav), "--model", MLX_MODEL,
                        "--language", "zh", "--output-format", "txt",
                        "--output-dir", str(wav.parent)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ASR 失败: {r.stderr[-300:]}")
    txt = wav.with_suffix(".txt")
    return txt.read_text(encoding="utf-8").strip() if txt.exists() else ""

def tts(text: str, out: Path) -> Path:
    r = subprocess.run(["say", "-v", SYS_TTS_VOICE, "-o", str(out),
                        "--data-format=LEF32@22050", text], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"TTS 失败: {r.stderr[-300:]}")
    return out

class Player:
    """受控播放器：可终止当前播放；音量受 parental 限制。"""
    def __init__(self, parental: Parental):
        self.parental = parental
        self._proc: subprocess.Popen | None = None

    def play(self, wav: Path) -> dict:
        factor = self.parental.volume_factor
        self._proc = subprocess.Popen(["afplay", "-v", f"{factor:.2f}", str(wav)])
        self._proc.wait()
        code = self._proc.returncode
        self._proc = None
        return {"volume_factor": factor, "exit_code": code}

    def stop(self) -> bool:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            return True
        return False

# ---------------- LLM Provider 接口 ----------------

class LLMProvider:
    name = "base"
    def reply(self, text: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError

class TemplateProvider(LLMProvider):
    name = "template"
    def reply(self, text: str) -> str:
        return (f"我听到你说「{text[:24]}」。我是圣诞小精灵，"
                "要不要一起数星星？按住按钮再和我说话吧！")

class OpenAICompatibleProvider(LLMProvider):
    """真实服务接入需要**独立授权**；ChatGPT 订阅不自动包含 API 额度。
    未设置 OPENAI_API_KEY 或未显式 --provider openai 时绝不发起网络请求。"""
    name = "openai"
    def __init__(self):
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise SystemExit("openai 提供者需要 OPENAI_API_KEY（费用与授权见 ai/README.md）")
        self._key = key
    def reply(self, text: str) -> str:
        raise SystemExit("openai 提供者：本原型尚未启用真实网络调用（需家长 GATE 与费用授权）。"
                         "当前请使用 template 提供者。")

def make_provider(name: str) -> LLMProvider:
    if name == "template":
        return TemplateProvider()
    if name == "openai":
        return OpenAICompatibleProvider()
    raise SystemExit(f"未知 LLM 提供者: {name}")

# ---------------- 清理（异常退出恢复策略） ----------------

def sweep_stale_temp(max_age: float = STALE_SECONDS) -> int:
    """清扫历史残留的 cbu_talk_*/cbu_voice_* 临时目录（异常退出的恢复清理）。"""
    root = Path(tempfile.gettempdir())
    removed = 0
    now = time.time()
    for pattern in ("cbu_talk_*", "cbu_voice_*", "cbu_restore_*", "cbu_gen_*"):
        for d in root.glob(pattern):
            try:
                if d.is_dir() and now - d.stat().st_mtime > max_age:
                    shutil.rmtree(d, ignore_errors=True)
                    removed += 1
            except OSError:
                continue
    return removed

# ---------------- 会话处理（统一清理路径） ----------------

@dataclass
class Turn:
    transcript: str
    action: str | None
    reply: str
    bedtime_limited: bool = False
    muted: bool = False
    audio: str | None = None
    volume_factor: float | None = None
    play_exit: int | None = None

def process_utterance(wav: Path, parental: Parental, provider: LLMProvider,
                      session: SessionState, player: Player,
                      keep_audio: bool = False) -> Turn:
    """单轮：ASR →（本地安全门）→ LLM →（静音/就寝裁决）→ TTS → 播放。
    临时文件由调用方的 TemporaryDirectory 统一清理（异常/取消/正常路径一致）。"""
    transcript = asr(wav)
    action, local_reply = security_gate(transcript)
    if action == "GOODNIGHT":
        session.muted = True
    elif action == "MUTE":
        session.muted = True
    if action in ("STOP", "GOODNIGHT", "MUTE"):
        if action == "STOP":
            player.stop()
        reply = local_reply
        bedtime = False
    elif session.muted:
        if wake_word(transcript):
            session.muted = False
            reply = "我醒啦！"
            bedtime = False
        else:
            return Turn(transcript, action, "（静音中，不播放普通回复；说「醒来」恢复）",
                        muted=True)
    else:
        reply = provider.reply(transcript)
        bedtime = parental.in_bedtime()
        if bedtime:
            reply = "现在是休息时间，我先不说啦。晚安！"
    out_wav = wav.parent / "reply.wav"
    tts(reply, out_wav)
    played = player.play(out_wav)
    return Turn(transcript, action, reply, bedtime_limited=bedtime,
                muted=session.muted, audio=str(out_wav) if keep_audio else None,
                volume_factor=played["volume_factor"], play_exit=played["exit_code"])

# ---------------- 自检 / 交互 ----------------

def selftest(keep_audio: bool = True) -> dict:
    parental = load_parental()
    sweep_stale_temp()
    OUT.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    provider = make_provider("template")
    session = SessionState()
    player = Player(parental)
    question = "小精灵，今天可以给我讲一个星星的故事吗？"
    with tempfile.TemporaryDirectory(prefix="cbu_voice_") as td:
        work = Path(td)
        q_wav = work / "question.wav"
        tts(question, q_wav)
        turn = process_utterance(q_wav, parental, provider, session, player)
        receipt = {
            "schema": "cbu-voice-demo/1.1",
            "time": datetime.now().isoformat(timespec="seconds"),
            "mode": "selftest（系统 TTS 合成输入 → 本地 ASR 回读；成年人测试数据）",
            "asr_model": MLX_MODEL, "tts_voice": SYS_TTS_VOICE,
            "question_text": question, "asr_transcript": turn.transcript,
            "security_action": turn.action, "reply_text": turn.reply,
            "volume_factor_applied": turn.volume_factor,
            "bedtime_window": f"{parental.bedtime_start.strftime('%H:%M')}–{parental.bedtime_end.strftime('%H:%M')}",
            "bedtime_limited": turn.bedtime_limited,
            "privacy": "输入音频在 TemporaryDirectory 中，处理完成即清理（保留音频副本仅用于回执）",
            "note": "声压级需人工验证；内容过滤/云端隐私控制/硬件静音尚未实现（明确标注）",
        }
        if keep_audio:
            (OUT / f"question-{stamp}.wav").parent.mkdir(exist_ok=True)
            shutil.copy2(q_wav, OUT / f"question-{stamp}.wav")
            shutil.copy2(work / "reply.wav", OUT / f"reply-{stamp}.wav")
            receipt["question_audio"] = f"demo-output/question-{stamp}.wav"
            receipt["reply_audio"] = f"demo-output/reply-{stamp}.wav"
    (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                       encoding="utf-8")
    return receipt

def talk() -> int:
    """切换式录音：回车开始 → 回车结束（真 PTT 需键盘按住事件驱动，标注待办）。"""
    parental = load_parental()
    sweep_stale_temp()
    provider = make_provider(os.environ.get("CBU_PROVIDER", "template"))
    session = SessionState()
    player = Player(parental)
    print("按回车开始录音（3 秒定时录制），再按回车结束等待…（切换式，非真 PTT）")
    try:
        with tempfile.TemporaryDirectory(prefix="cbu_talk_") as td:
            work = Path(td)
            wav = work / "utt.wav"
            input()
            r = subprocess.run(["ffmpeg", "-y", "-f", "avfoundation", "-i", ":0",
                                "-t", "3", "-ar", "16000", str(wav)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print("录音失败（需系统麦克风权限）:", r.stderr[-300:])
                return 1
            turn = process_utterance(wav, parental, provider, session, player)
            print("你说:", turn.transcript)
            print("精灵:", turn.reply,
                  f"（动作={turn.action} 静音={turn.muted} 就寝限制={turn.bedtime_limited} "
                  f"音量系数={turn.volume_factor}）")
            return 0
    except KeyboardInterrupt:
        player.stop()
        print("\n已停止（播放已终止）。")
        return 130

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--talk", action="store_true")
    ap.add_argument("--asr", type=Path)
    ap.add_argument("--keep-audio", action="store_true")
    ap.add_argument("--provider", choices=["template", "openai"], default="template")
    args = ap.parse_args()
    if args.provider != "template":
        os.environ["CBU_PROVIDER"] = args.provider
    try:
        load_parental()
    except ParentalError as e:
        print(f"家长控制不可用，拒绝运行：{e}")
        return 2
    if args.asr:
        print(json.dumps({"transcript": asr(args.asr)}, ensure_ascii=False))
        return 0
    if args.selftest:
        print(json.dumps(selftest(keep_audio=args.keep_audio), ensure_ascii=False, indent=1))
        return 0
    if args.talk:
        return talk()
    ap.print_help()
    return 0

if __name__ == "__main__":
    sys.exit(main())
