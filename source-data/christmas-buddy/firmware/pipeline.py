"""端到端原型：按键 → ASR → GPT → TTS → LED/静音。

诚实边界：
- 默认使用 **离线确定性后端**（Offline*），用于验证状态机、时序与静音语义；
  它不代表真实语音识别/大模型质量。
- `CloudBackends` 只有配置了环境变量才会发起真实网络请求；未配置时明确报
  `BackendsNotConfigured`，绝不伪造一次“成功对话”。
- 真实端到端时延必须在装配后的真机上测量（见任务 T-SW-2 / T-TST-1）。
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from state_machine import Event, State, apply_seq, mic_on, speaker_on

LED_PATTERNS = {
    State.IDLE: ("warm", 0.15),
    State.LISTENING: ("cyan", 0.55),
    State.THINKING: ("violet", 0.35),
    State.SPEAKING: ("gold", 0.85),
    State.MAGIC: ("rainbow", 1.0),
    State.GOODNIGHT: ("off", 0.0),
    State.ERROR: ("red", 0.6),
}

KEY_EVENTS = {
    "K1": Event.PUSH_TO_TALK,
    "K2": Event.REPEAT_REQ,
    "K3": Event.MAGIC_REQ,
    "K4": Event.SLEEP,
}


class BackendsNotConfigured(RuntimeError):
    """云端后端未配置；不得用假数据冒充真实调用。"""


@dataclass
class OfflineBackends:
    """确定性离线后端：同一输入永远同一输出，便于测试。"""

    transcript: str = "我想听一个圣诞故事"
    reply: str = "从前有一棵小冷杉，它学会了自己发光。"

    def asr(self, frames: bytes) -> str:
        return self.transcript

    def llm(self, prompt: str) -> str:
        return f"{self.reply}（回应：{prompt}）"

    def tts(self, text: str) -> bytes:
        return text.encode("utf-8")


@dataclass
class CloudBackends:
    """真实云端后端占位：只有显式配置才可用。

    环境变量：CB_ASR_URL / CB_LLM_URL / CB_TTS_URL（不读取任何密钥文件）。
    """

    asr_url: str = field(default_factory=lambda: os.environ.get("CB_ASR_URL", ""))
    llm_url: str = field(default_factory=lambda: os.environ.get("CB_LLM_URL", ""))
    tts_url: str = field(default_factory=lambda: os.environ.get("CB_TTS_URL", ""))

    def _require(self, url: str, name: str) -> str:
        if not url:
            raise BackendsNotConfigured(f"{name} 未配置（{name.upper()}_URL）")
        return url

    def asr(self, frames: bytes) -> str:  # pragma: no cover - 需要真实服务
        self._require(self.asr_url, "asr")
        raise NotImplementedError("真实 ASR 客户端需在联网环境实现并实测")

    def llm(self, prompt: str) -> str:  # pragma: no cover
        self._require(self.llm_url, "llm")
        raise NotImplementedError("真实 GPT 客户端需在联网环境实现并实测")

    def tts(self, text: str) -> bytes:  # pragma: no cover
        self._require(self.tts_url, "tts")


@dataclass
class Pipeline:
    backends: object = field(default_factory=OfflineBackends)
    state: State = State.IDLE
    muted: bool = False
    last_reply: str | None = None
    audio_out: list[bytes] = field(default_factory=list)
    latencies_ms: list[float] = field(default_factory=list)
    trace: list[tuple[State, Event, State]] = field(default_factory=list)

    def dispatch(self, event: Event) -> State:
        before = self.state
        self.state = apply_seq(self.state, [event])
        self.trace.append((before, event, self.state))
        return self.state

    def key_down(self, key: str) -> State:
        event = KEY_EVENTS.get(key)
        if event is None:
            raise KeyError(f"unknown key: {key}")
        return self.dispatch(event)

    def key_up(self, key: str) -> State:
        return self.dispatch(Event.RELEASE_TALK) if key == "K1" else self.state

    def say(self, prompt: str) -> State:
        """完整一轮：Listening → Thinking → Speaking → Idle。"""
        started = time.monotonic()
        self.dispatch(Event.PUSH_TO_TALK)
        self.backends.asr(b"offline-frames")
        self.dispatch(Event.RELEASE_TALK)
        try:
            reply = self.backends.llm(prompt)
            self.dispatch(Event.CLOUD_DONE)
        except Exception:  # noqa: BLE001 - 云失败必须进入 Error，不静默
            self.dispatch(Event.CLOUD_FAIL)
            raise
        self.last_reply = reply
        audio = self.backends.tts(reply)
        if speaker_on(self.state) and not self.muted:
            self.audio_out.append(audio)
        self.dispatch(Event.SPEAK_DONE)
        self.latencies_ms.append(round((time.monotonic() - started) * 1000, 3))
        return self.state

    def repeat(self) -> bool:
        if self.last_reply is None:
            return False
        self.dispatch(Event.REPEAT_REQ)
        audio = self.backends.tts(self.last_reply)
        if speaker_on(self.state) and not self.muted:
            self.audio_out.append(audio)
        self.dispatch(Event.SPEAK_DONE)
        return True

    def goodnight(self) -> State:
        return self.dispatch(Event.SLEEP)

    def set_mute(self, muted: bool) -> None:
        self.muted = bool(muted)

    def led(self) -> dict:
        pattern, brightness = LED_PATTERNS[self.state]
        if self.muted:
            brightness = 0.0
        return {
            "state": str(self.state),
            "pattern": pattern,
            "brightness": brightness,
            "mic": mic_on(self.state),
            "speaker": speaker_on(self.state) and not self.muted,
        }

    def leds_safe(self) -> bool:
        """麦克风与扬声器不得同时开启（Lean thm_no_audio_conflict 的实现侧检查）。"""
        return not (mic_on(self.state) and speaker_on(self.state) and not self.muted)
