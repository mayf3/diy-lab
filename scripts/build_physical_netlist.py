#!/usr/bin/env python3
"""构建三层数据中的“物理网表”（P0-2 交付）。

层 1 逻辑网表：eda/netlist.json（位号、逻辑引脚、网络）
层 2 映射合同：pad-map-v2（库引脚名→焊盘号）+ pin-aliases（逻辑名→库名、安装/NC 策略）
层 3 物理网表：本脚本输出（位号、物理焊盘号、网络、策略）

拒绝条件（不是 warning）：
- 模型引脚找不到库引脚/焊盘（缺失逻辑连接）；
- 库引脚存在但无网络且无显式策略（未定义连接策略，如安装脚/EP）；
- 器件在有焊盘映射的位号集合外（缺少器件证据）；
- 有焊盘映射但不在模型中（额外器件）；
- 模型里有 GND/电源脚但没有对应焊盘（缺失必要供电/接地焊盘）。
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
POWER_HINTS = ("VIN", "VDD", "VBUS", "5V", "3V3", "VCC", "VCCA", "VCCB", "VBAT")


def load(p: Path, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def main(argv):
    model = load(EDA / "netlist.json", {})
    pad = load(EDA / "pad-map-v2.json", {})
    aliases = load(EDA / "pin-aliases.json", {}) or {}
    alias_map = aliases.get("aliases") or {}
    strategies = aliases.get("pin_strategies") or {}
    pad_by_ref = {d["ref"]: d for d in pad.get("devices", [])}
    model_refs = {dev["ref"] for dev in model.get("devices", [])}

    physical, blocked, errors = [], [], []
    missing_devices = sorted(model_refs - set(pad_by_ref))
    extra_devices = sorted(set(pad_by_ref) - model_refs)
    for ref in missing_devices:
        blocked.append({"ref": ref, "stage": "mapping", "reason": "无焊盘映射（见 pad-map-v2 HOLD）"})
    for ref in extra_devices:
        errors.append({"ref": ref, "stage": "device_set", "reason": "焊盘映射有该位号但模型无器件（额外器件）"})
    for dev in model.get("devices", []):
        ref = dev["ref"]
        pad_dev = pad_by_ref.get(ref)
        if not pad_dev:
            continue
        if pad_dev.get("status") not in {"verified", "verified_custom"}:
            blocked.append({"ref": ref, "stage": "mapping", "reason": pad_dev.get("reason") or "焊盘映射 HOLD"})
            continue
        lib_pins = []
        for pin in (pad_dev.get("mapping") or {}).values():
            if pin.get("pinName") and pin.get("padNumber") is not None:
                lib_pins.append((str(pin["pinName"]), str(pin["padNumber"])))
        name_pads = {}
        for name, pad_number in lib_pins:
            name_pads.setdefault(name, []).append(pad_number)
        ref_alias = alias_map.get(ref) or {}
        rows = []
        used_pads = set()
        for pin_spec in dev["pins"].values():
            logical = str(pin_spec.get("pin"))
            lib_names = ref_alias.get(logical, logical)
            if not isinstance(lib_names, list):
                lib_names = [lib_names]
            missing = [n for n in lib_names if not name_pads.get(n)]
            if missing:
                errors.append({"ref": ref, "stage": "logical_pin", "pin": logical,
                               "reason": f"库中找不到引脚 {missing!r} 的焊盘"})
                continue
            for lib_name in lib_names:
                for pad_number in name_pads[lib_name]:
                    used_pads.add(pad_number)
                    rows.append({"logical": logical, "lib_pin": lib_name, "pad": pad_number,
                                 "net": pin_spec.get("net"), "strategy": "signal"})
        # 未使用的库引脚必须有显式策略（按“焊盘”逐个，覆盖重名焊盘）
        for lib_name, pad_number in lib_pins:
            if pad_number in used_pads:
                continue
            strategy = (strategies.get(ref) or {}).get(str(lib_name)) or \
                       (strategies.get(ref) or {}).get(str(pad_number))
            if not strategy:
                errors.append({"ref": ref, "stage": "strategy", "pin": lib_name, "pad": pad_number,
                               "reason": f"库引脚 {lib_name!r} (pad {pad_number}) 未连接且无显式策略"})
                continue
            if strategy.get("strategy") == "pending_datasheet":
                blocked.append({"ref": ref, "stage": "strategy", "pin": lib_name, "pad": pad_number,
                                "reason": strategy.get("note") or "策略待 datasheet"})
            if strategy.get("strategy") == "pair_with":
                target = str(strategy.get("with"))
                mate = next((r for r in rows if r["pad"] == target or r["lib_pin"] == target), None)
                net = mate.get("net") if mate else None
                if not mate:
                    errors.append({"ref": ref, "stage": "strategy", "pin": lib_name, "pad": pad_number,
                                   "reason": f"pair_with 目标 {target!r} 不存在"})
            else:
                net = strategy.get("net")
            rows.append({"logical": None, "lib_pin": lib_name, "pad": pad_number,
                         "net": net, "strategy": strategy.get("strategy"),
                         "note": strategy.get("note")})
        # 同一焊盘不得承载矛盾网络；同网重复行归并为唯一物理焊盘记录
        by_pad = {}
        deduped = []
        for row in rows:
            prev = by_pad.get(row["pad"])
            if prev is None:
                by_pad[row["pad"]] = row
                deduped.append(row)
                continue
            if (prev.get("net") or None) != (row.get("net") or None):
                errors.append({"ref": ref, "stage": "pad_conflict", "pad": row["pad"],
                               "reason": f"焊盘 {row['pad']} 同时承载 {prev.get('net')!r} 与 {row.get('net')!r}"})
                continue
            if row.get("logical") and row["logical"] not in str(prev.get("logical")):
                prev["logical"] = f"{prev.get('logical')},{row['logical']}"
        rows = deduped
        # 必要供电/接地
        nets = {r["net"] for r in rows if r.get("net")}
        has_gnd = "GND" in nets
        has_power = any(any(h in (n or "").upper() for h in POWER_HINTS) for n in nets)
        model_nets = {(p.get("net") or "").upper() for p in dev["pins"].values()}
        if "GND" in model_nets and not has_gnd:
            errors.append({"ref": ref, "stage": "power", "reason": "模型有 GND 但无焊盘映射"})
        if any(any(h in n for h in POWER_HINTS) for n in model_nets) and not has_power:
            errors.append({"ref": ref, "stage": "power", "reason": "模型有电源脚但无焊盘映射"})
        physical.append({"ref": ref, "mpn": pad_dev.get("part"), "c_number": pad_dev.get("c_number"),
                         "footprint": (pad_dev.get("device") or {}).get("footprintName"),
                         "pins": rows})

    out = {
        "schema": "cbu-physical-netlist/1.0",
        "generated_on": date.today().isoformat(),
        "rule": "物理网表 = 位号 + 实际焊盘号 + 网络 + 策略；未定义策略/缺焊盘一律拒绝，不以 net 数判完成。",
        "summary": {"model_devices": len(model_refs), "physical_devices": len(physical),
                    "blocked": len(blocked), "errors": len(errors)},
        "devices": physical, "blocked": blocked, "errors": errors,
    }
    target = EDA / "physical-netlist.json"
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if "--check" in argv[1:]:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        print(("PASS" if current == text else "FAIL") + f" physical-netlist: {len(physical)} 位号")
        return 0 if current == text else 1
    target.write_text(text, encoding="utf-8")
    print(f"physical-netlist: {len(physical)} 位号可映射；blocked {len(blocked)}；errors {len(errors)}")
    for e in errors[:12]:
        print(f"  ERROR {e['ref']} {e.get('stage')}: {e.get('reason')}")
    for b in blocked[:14]:
        print(f"  BLOCK {b['ref']} {b.get('stage')}: {b.get('reason')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
