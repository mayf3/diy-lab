"""Christmas Buddy V1 状态机（与 Lean `ChristmasBuddy.StateMachine.step` 逐分支镜像）。

模型层是证明，本文件是实现层；两者一致性由 `smoke.py` 的穷举比对与
`proof/traceability.json` 的 MAP 记录承担。睡眠键优先级高于 fatal：
晚安态只被 wake 拉出（见 Lean thm_goodnight_terminal）。
"""
from __future__ import annotations

from enum import StrEnum


class State(StrEnum):
    IDLE = "Idle"
    LISTENING = "Listening"
    THINKING = "Thinking"
    SPEAKING = "Speaking"
    MAGIC = "Magic"
    GOODNIGHT = "Goodnight"
    ERROR = "Error"


class Event(StrEnum):
    SLEEP = "sleep"
    WAKE = "wake"
    PUSH_TO_TALK = "pushToTalk"
    RELEASE_TALK = "releaseTalk"
    REPEAT_REQ = "repeatReq"
    MAGIC_REQ = "magicReq"
    CLOUD_DONE = "cloudDone"
    CLOUD_FAIL = "cloudFail"
    SPEAK_DONE = "speakDone"
    MAGIC_DONE = "magicDone"
    RESET = "reset"
    FATAL = "fatal"


def step(state: State, event: Event) -> State:
    """转移函数；匹配顺序即优先级，与 Lean 完全一致。"""
    if event is Event.SLEEP:
        return State.GOODNIGHT
    if state is State.GOODNIGHT:
        return State.IDLE if event is Event.WAKE else State.GOODNIGHT
    if event is Event.FATAL:
        return State.ERROR
    if state is State.IDLE:
        return {
            Event.PUSH_TO_TALK: State.LISTENING,
            Event.REPEAT_REQ: State.SPEAKING,
            Event.MAGIC_REQ: State.MAGIC,
        }.get(event, State.IDLE)
    if state is State.LISTENING:
        return State.THINKING if event is Event.RELEASE_TALK else State.LISTENING
    if state is State.THINKING:
        if event is Event.CLOUD_DONE:
            return State.SPEAKING
        if event is Event.CLOUD_FAIL:
            return State.ERROR
        return State.THINKING
    if state is State.SPEAKING:
        return State.IDLE if event is Event.SPEAK_DONE else State.SPEAKING
    if state is State.MAGIC:
        return State.IDLE if event is Event.MAGIC_DONE else State.MAGIC
    if state is State.ERROR:
        return State.IDLE if event is Event.RESET else State.ERROR
    return state


def apply_seq(state: State, events) -> State:
    for event in events:
        state = step(state, event)
    return state


def speaker_on(state: State) -> bool:
    return state in (State.SPEAKING, State.MAGIC)


def mic_on(state: State) -> bool:
    return state is State.LISTENING
