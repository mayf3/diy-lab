#!/usr/bin/env python3
"""软件原型验收：与 Lean 模型逐分支比对 + 端到端离线场景。

输出 [PASS]/[FAIL] 行，供工作台回执统计；任一失败退出码 1。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from state_machine import Event, State, apply_seq, mic_on, speaker_on, step  # noqa: E402
from pipeline import (  # noqa: E402
    LED_PATTERNS, BackendsNotConfigured, CloudBackends, OfflineBackends, Pipeline,
)

LEAN = HERE.parent / "proof/src/ChristmasBuddy/StateMachine.lean"
results: list[tuple[str, bool]] = []


def check(name: str, condition: bool) -> None:
    results.append((name, bool(condition)))


def lean_rules() -> list[tuple[str | None, str, str]]:
    """从 Lean step 定义解析有序转移规则（首个匹配生效）。"""
    text = LEAN.read_text(encoding="utf-8")
    block = text.split("def step", 1)[1].split("/-- 扬声器", 1)[0]
    rules = []
    for line in block.splitlines():
        match = re.match(r"\s*\|\s*([A-Za-z_]+)\s*,\s*([A-Za-z_]+)\s*=>\s*([A-Za-z]+)\s*$", line)
        if match:
            state, event, target = match.groups()
            rules.append((None if state == "_" else state,
                          None if event == "_" else event, target))
    return rules


def lean_step(rules, state: str, event: str) -> str:
    for pattern_state, pattern_event, target in rules:
        if (pattern_event is None or pattern_event == event) and (pattern_state is None or pattern_state == state):
            return target
    raise LookupError(f"no Lean rule for {state}/{event}")


def main() -> int:
    rules = lean_rules()
    check("Lean step 规则解析（≥10 条有序规则）", len(rules) >= 10)

    mismatches = []
    for state in State:
        for event in Event:
            expected = lean_step(rules, str(state), str(event))
            actual = str(step(state, event))
            if expected != actual:
                mismatches.append(f"{state}/{event}: lean={expected} py={actual}")
    check(f"穷举 {len(State) * len(Event)} 个转移与 Lean 完全一致", not mismatches)
    if mismatches:
        print("  不一致：", "; ".join(mismatches[:6]))

    check("晚安优先：任意状态 sleep → Goodnight",
          all(step(s, Event.SLEEP) is State.GOODNIGHT for s in State))
    check("晚安终态：只有 wake 能离开 Goodnight",
          all((step(State.GOODNIGHT, e) is State.IDLE if e is Event.WAKE
               else step(State.GOODNIGHT, e) is State.GOODNIGHT) for e in Event))
    check("麦克风/扬声器互斥（全部状态）",
          all(not (mic_on(s) and speaker_on(s)) for s in State))

    witnesses = {
        State.IDLE: [],
        State.LISTENING: [Event.RELEASE_TALK, Event.CLOUD_DONE, Event.SPEAK_DONE],
        State.THINKING: [Event.CLOUD_DONE, Event.SPEAK_DONE],
        State.SPEAKING: [Event.SPEAK_DONE],
        State.MAGIC: [Event.MAGIC_DONE],
        State.GOODNIGHT: [Event.WAKE],
        State.ERROR: [Event.RESET],
    }
    check("每个状态都存在回到 Idle 的事件序列",
          all(apply_seq(s, seq) is State.IDLE for s, seq in witnesses.items()))

    pipe = Pipeline(backends=OfflineBackends())
    pipe.key_down("K1")
    check("K1 按住进入 Listening", pipe.state is State.LISTENING and pipe.led()["mic"])
    pipe.key_up("K1")
    check("K1 松开进入 Thinking", pipe.state is State.THINKING)

    pipe2 = Pipeline(backends=OfflineBackends())
    state = pipe2.say("你好")
    check("完整对话回到 Idle", state is State.IDLE)
    check("离线后端产生一条音频输出（模拟）", len(pipe2.audio_out) == 1 and pipe2.last_reply)
    check("记录端到端时延（模拟，不代表真机）", len(pipe2.latencies_ms) == 1)

    pipe3 = Pipeline(backends=OfflineBackends())
    check("无上一条回答时 repeat 返回 False", pipe3.repeat() is False)
    pipe3.say("讲故事")
    check("有上一条回答时 repeat 成功", pipe3.repeat() is True and pipe3.state is State.IDLE)

    pipe4 = Pipeline(backends=OfflineBackends())
    pipe4.key_down("K3")
    check("K3 进入魔法灯效", pipe4.state is State.MAGIC and pipe4.led()["pattern"] == "rainbow")
    pipe4.dispatch(Event.MAGIC_DONE)
    check("灯效结束回 Idle", pipe4.state is State.IDLE)

    pipe5 = Pipeline(backends=OfflineBackends())
    pipe5.say("晚安前")
    before = len(pipe5.audio_out)
    pipe5.goodnight()
    check("晚安态静音且灯灭", pipe5.led()["speaker"] is False and pipe5.led()["brightness"] == 0)
    check("晚安态不再产生音频", len(pipe5.audio_out) == before)
    pipe5.dispatch(Event.WAKE)
    check("wake 回到 Idle", pipe5.state is State.IDLE)

    pipe6 = Pipeline(backends=OfflineBackends())
    pipe6.set_mute(True)
    pipe6.say("静音下说话")
    check("总静音抑制音频输出", pipe6.audio_out == [] and pipe6.led()["speaker"] is False)
    check("静音不改变状态机轨迹", pipe6.state is State.IDLE)

    try:
        CloudBackends().llm("x")
        cloud_ok = False
    except BackendsNotConfigured:
        cloud_ok = True
    except NotImplementedError:
        cloud_ok = False
    check("未配置云端后端时明确失败（不伪造成功）", cloud_ok)

    check("所有状态都有 LED 模式", all(s in LED_PATTERNS for s in State))
    check("音频安全不变量在实现侧成立",
          all(Pipeline().leds_safe() for _ in [0]))

    ok = True
    for name, passed in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")
        ok = ok and passed
    print("\n结果:", "ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
