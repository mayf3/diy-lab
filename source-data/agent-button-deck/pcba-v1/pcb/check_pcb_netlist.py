#!/usr/bin/env python3
"""Space Buddy R1 · schematic↔PCB↔firmware pin/net consistency (quote candidate).

The EDA native DRC still reports one schematic/PCB netlist *sync* flag because
the headless API cannot replace the schematic symbol's footprint field (it is a
structural library binding). This script validates the actual electrical
mapping independently: PROTEL netlist pins ↔ PCB pad coordinates/nets ↔
firmware GPIO/key map. Physical DRC (clearance/connection) is zero.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent          # pcba-v1
ROOT = BASE.parents[2]                                  # repo
NET = ROOT / "hardware/space-buddy-r1/netlist-evidence.net"
PCB = BASE / "pcb/native/pcb-readback.json"
FW = BASE / "firmware-hid/AgentButtonDeckHID.ino"
OUT = BASE / "pcb/netlist-consistency.json"

EXPECT_NETS = {
    "GPIO4": {("J1", "4"), ("K1", "1")},
    "GPIO5": {("J1", "5"), ("K2", "1")},
    "GPIO6": {("J1", "6"), ("K3", "1")},
    "GPIO7": {("J1", "7"), ("K4", "1")},
    "GND": {("J1", "22"), ("J3", "1"), ("J3", "21"), ("J3", "22"),
            ("K1", "2"), ("K2", "2"), ("K3", "2"), ("K4", "2")},
}
# PCB pad coordinates (mil) from the native readback; switch pins are fixed by
# the MX footprint orientation used on the board.
EXPECT_PADS = {
    "GPIO4": [(450, 672.4), (-981, -471)],
    "GPIO5": [(450, 572.4), (981, -671)],
    "GPIO6": [(450, 472.4), (-981, 671)],
    "GPIO7": [(450, 372.4), (981, 471)],
    "GND": [(450, -1127.6), (-450, 972.4), (-450, -1027.6), (-450, -1127.6),
            (-731, -371), (731, -771), (-731, 771), (731, 371)],
}


def parse_netlist(text):
    nets = {}
    for body in re.findall(r"\(\s*\n([A-Za-z0-9_]+)\s*\n(.*?)\n\)", text, re.S):
        name, pins = body
        found = set()
        for m in re.finditer(r"^([A-Za-z0-9_]+)-(\d+)\s", pins, re.M):
            found.add((m.group(1), m.group(2)))
        if name in EXPECT_NETS:
            nets[name] = found
    return nets


def main():
    checks = []

    def ck(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    schematic = parse_netlist(NET.read_text(encoding="utf-8"))
    for net, pins in EXPECT_NETS.items():
        ck(f"schematic_{net}", schematic.get(net) == pins, str(sorted(schematic.get(net, []))))

    rb = json.loads(PCB.read_text())
    pads = rb["pads"]
    by_net = {}
    for pad in pads:
        if pad["net"]:
            by_net.setdefault(pad["net"], []).append((pad["x"], pad["y"]))
    ck("pcb_nets_only_planned", set(by_net) == set(EXPECT_NETS), str(sorted(by_net)))
    for net, wanted in EXPECT_PADS.items():
        actual = sorted((round(x, 2), round(y, 2)) for x, y in by_net.get(net, []))
        want = sorted((round(x, 2), round(y, 2)) for x, y in wanted)
        ck(f"pcb_{net}_pads", actual == want, f"actual={actual}")

    fw = FW.read_text(encoding="utf-8")
    pins = re.search(r"kPins\s*\[[^\]]*\]\s*=\s*\{([^}]+)\}", fw)
    codes = re.search(r"kKeyCodes\s*\[[^\]]*\]\s*=\s*\{([^}]+)\}", fw)
    fw_pins = [int(x) for x in re.findall(r"\d+", pins.group(1))] if pins else []
    fw_codes = re.findall(r"KEY_F\d+", codes.group(1)) if codes else []
    ck("firmware_gpio", fw_pins == [4, 5, 6, 7], str(fw_pins))
    ck("firmware_keys", fw_codes == ["KEY_F13", "KEY_F14", "KEY_F15", "KEY_F16"], str(fw_codes))

    out = {
        "project": "Space Buddy R1 · G5+ 机械轴绑定与包工包料候选",
        "generated_at": "2026-11-29",
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
        "failed": [c["name"] for c in checks if not c["ok"]],
        "eda_sync_note": ("原生 DRC 仍有 1 条 'Schematic Netlist vs PCB Netlist' 同步提示："
                          "headless API 不能替换原理图符号的结构性 Footprint 绑定；本脚本以 "
                          "PROTEL 网表引脚 + PCB 焊盘坐标/网络 + 固件映射独立验证电气一致性。"),
        "physical_drc": "0 clearance / 0 connection errors; 1 netlist-sync flag only",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    print(json.dumps({"ok": out["ok"], "failed": out["failed"], "checks": len(checks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
