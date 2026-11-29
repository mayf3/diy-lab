#!/usr/bin/env python3
"""固件 ↔ 原理图网表映射一致性检查（机器验证，G4-1 §7）。

校验：
  1. 固件 kPins = {4,5,6,7}（顺序即 K1–K4）、kKeyCodes = F13–F16
  2. 网表证据：GPIO4={J1-4,K1-1} … GPIO7={J1-7,K4-1}（引脚级一致）
  3. 开机按住不补发：代码中存在「初态=digitalRead + 仅 LOW 边沿发送」结构
  4. 多键：循环逐键去抖（四键独立状态），无单键互斥假设
说明：本脚本验证代码级契约；USB 枚举/实际按键行为需 DevKitC 到货实测（不在此脚本范围）。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
INO = ROOT / "source-data/agent-button-deck/pcba-v1/firmware-hid/AgentButtonDeckHID.ino"
NET = ROOT / "hardware/space-buddy-r1/netlist-evidence.json"


def main() -> int:
    src = INO.read_text(encoding="utf-8")
    ev = json.loads(NET.read_text(encoding="utf-8"))
    failures = []

    m = re.search(r"kPins\[[^\]]*\]\s*=\s*\{([^}]*)\}", src)
    pins = [int(x.strip()) for x in m.group(1).split(",")] if m else []
    if pins != [4, 5, 6, 7]:
        failures.append(f"固件 kPins 应为 [4,5,6,7]（K1–K4 顺序），实际 {pins}")
    m = re.search(r"kKeyCodes\[[^\]]*\]\s*=\s*\{([^}]*)\}", src)
    keys = [x.strip() for x in m.group(1).split(",")] if m else []
    if keys != ["KEY_F13", "KEY_F14", "KEY_F15", "KEY_F16"]:
        failures.append(f"固件键码应为 F13–F16，实际 {keys}")

    nets = ev.get("nets", {})
    for i, gpio in enumerate(("GPIO4", "GPIO5", "GPIO6", "GPIO7"), 1):
        want = {f"J1-{3 + i}", f"K{i}-1"}
        if set(nets.get(gpio, [])) != want:
            failures.append(f"网表 {gpio} 应为 {sorted(want)}，实际 {nets.get(gpio)}")
    gnd = set(nets.get("GND", []))
    if not {f"K{i}-2" for i in range(1, 5)} <= gnd:
        failures.append("GND 缺少开关接地端")

    if "states[i].lastRaw = states[i].stable = digitalRead" not in src:
        failures.append("缺少「初态=digitalRead」——开机按住可能补发事件")
    if re.search(r"stable\s*==\s*LOW", src) is None:
        failures.append("缺少 LOW 边沿发送判定")
    if "for (int i = 0; i < 4; ++i)" not in src:
        failures.append("缺少四键独立循环（多键同时按压依赖逐键状态）")

    out = {"ok": not failures, "failed": failures,
           "map": {"K1": "GPIO4/F13", "K2": "GPIO5/F14", "K3": "GPIO6/F15", "K4": "GPIO7/F16"},
           "note": "代码级契约通过 ≠ 实物通过：枚举/去抖/连按需 DevKitC 实测"}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not failures else 2


if __name__ == "__main__":
    sys.exit(main())
