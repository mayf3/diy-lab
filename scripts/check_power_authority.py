#!/usr/bin/env python3
"""功率模型一致性门禁：power-authority.json 为唯一权威，budget/design-calcs/netlist 必须派生一致。

检查：
1. budget.json：LED 数量/单颗全白/软帽比例/最坏电流与权威一致；
2. design-calcs.json：LED 数量、全白/软帽电流、纹波、实际 buck 峰值、bulk 覆盖与权威一致；
3. netlist.json（v0.4 当前候选）：led_chain 板载颗数=22、max=32；
4. 权威文件内部自洽：软帽电流=数量×单颗×比例；bulk 覆盖=ΔQ/I。
运行：python3 scripts/check_power_authority.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"


def main() -> int:
    a = json.loads((BASE / "eda/power-authority.json").read_text(encoding="utf-8"))
    b = json.loads((BASE / "power/budget.json").read_text(encoding="utf-8"))
    d = json.loads((BASE / "eda/design-calcs.json").read_text(encoding="utf-8"))
    n = json.loads((BASE / "eda/netlist.json").read_text(encoding="utf-8"))
    errors = []
    led = a["led"]

    def eq(label, got, want, tol=0.0):
        ok = isinstance(got, (int, float)) and abs(got - want) <= tol
        if not ok:
            errors.append(f"{label}: {got!r} != {want!r}（权威）")

    # 1. budget
    p = {k: (v.get("value") if isinstance(v, dict) else v)
         for k, v in b.get("params", {}).items()}
    eq("budget.led_count", p.get("led_count"), led["onboard_count"])
    eq("budget.led_full_white_ma", p.get("led_full_white_ma"), led["per_led_full_white_max_ma"])
    eq("budget.led_soft_cap_ratio", p.get("led_soft_cap_ratio"), led["soft_cap_ratio"])
    eq("budget.led_worst_ma", p.get("led_worst_ma"), led["worst"]["onboard_full_white_ma"])
    eq("budget.5V_LED capacity", b["rails"]["5V_LED"]["capacity_ma"], led["rail_capacity_ma"])
    eq("budget.3V3 load", b["rails"]["3V3_MCU"]["capacity_ma"], a["rails"]["3V3_MCU"]["capacity_ma"])

    # 2. design-calcs
    eq("calcs.led_count_onboard", d["inputs"].get("led_count_onboard"), led["onboard_count"])
    eq("calcs.led_count_max", d["inputs"].get("led_count_max"), led["max_count"])
    eq("calcs.led_iavg", d["inputs"].get("led_iavg_ma"), led["per_led_full_white_max_ma"])
    eq("calcs.led_soft_ratio", d["inputs"].get("led_soft_cap_ratio"), led["soft_cap_ratio"])
    eq("calcs.onboard_full", d["led_rail"].get("onboard_full_white_ma"),
       led["worst"]["onboard_full_white_ma"])
    eq("calcs.onboard_capped", d["led_rail"].get("onboard_soft_capped_ma"),
       led["worst"]["onboard_soft_capped_ma"])
    eq("calcs.ripple_mv", d["buck"].get("vout_ripple_mv"), a["buck"]["vout_ripple_mv_effective"], 0.05)
    eq("calcs.peak_actual", d["buck"].get("peak_actual_a"), a["buck"]["peak_actual_a"], 1e-6)
    eq("calcs.bulk_soft_us", d["led_rail"].get("bulk_coverage_us_soft_cap"),
       led["bulk"]["coverage_us_at_soft_cap"], 0.6)

    # 3. netlist LED 链
    stages = n.get("led_chain", {}).get("stages", [])
    spans = [s.get("leds", []) for s in stages]
    onboard = sum(end - start + 1 for start, end in spans if end <= 21)
    eq("netlist.led_onboard", onboard, led["onboard_count"])
    eq("netlist.led_max", n.get("led_chain", {}).get("max_leds"), led["max_count"])

    # 4. 权威内部自洽
    want_capped = led["onboard_count"] * led["per_led_full_white_max_ma"] * led["soft_cap_ratio"]
    eq("authority.capped", led["worst"]["onboard_soft_capped_ma"], want_capped, 0.51)
    want_us = led["bulk"]["dq_uc"] * 1000 / led["worst"]["onboard_soft_capped_ma"]
    eq("authority.coverage_us", led["bulk"]["coverage_us_at_soft_cap"], round(want_us, 1), 0.51)

    if errors:
        print(f"[FAIL] 功率模型一致性: {len(errors)} 项")
        for e in errors[:12]:
            print("  !", e)
        return 1
    print(f"[PASS] 功率模型一致：LED {led['onboard_count']}/{led['max_count']} 颗，"
          f"全白 {led['worst']['onboard_full_white_ma']}mA / 软帽 "
          f"{led['worst']['onboard_soft_capped_ma']}mA，buck 实际峰值 "
          f"{a['buck']['peak_actual_a']}A，bulk 覆盖 "
          f"{led['bulk']['coverage_us_at_soft_cap']}µs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
