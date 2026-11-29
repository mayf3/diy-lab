#!/usr/bin/env python3
"""元件选型门禁：BOM 每行必须有可下单身份或明确 HOLD。

规则：
- HOLD 行豁免（明确未选型，不得下单）。
- 非 HOLD 行必须包含立创 C 编号（C+数字）与 https 来源，且不得含“待核/待定”。
- 至少有一行通过，否则视为未开始。

只做结构校验，不联网、不猜测编号。
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOM = ROOT / "source-data/christmas-buddy/bom.csv"
C_NUMBER = re.compile(r"\bC\d{4,}\b")
PENDING_WORDS = ("待核", "待定", "待确认", "UNKNOWN")


def main() -> int:
    rows = list(csv.DictReader(BOM.read_text(encoding="utf-8").splitlines()))
    if not rows:
        print("[FAIL] BOM 为空")
        return 1
    missing, verified, holds = [], 0, 0
    for row in rows:
        status = (row.get("采购状态") or "").upper()
        source = row.get("采购链接或来源") or ""
        name = row.get("id") or row.get("材料") or "?"
        if status == "HOLD":
            holds += 1
            continue
        c_number = C_NUMBER.search(source)
        pending = any(word in source for word in PENDING_WORDS)
        if not c_number or not source.startswith("https://") or pending:
            missing.append(f"{name} {row.get('型号或规格', '')[:24]}")
        else:
            verified += 1
    print(f"[{'PASS' if not missing and verified else 'FAIL'}] "
          f"元件选型：verified={verified} hold={holds} missing={len(missing)}")
    for item in missing[:12]:
        print(f"  待核实：{item}")
    if missing:
        print("  规则：非 HOLD 行必须有立创 C 编号与 https 来源；不确定就标 HOLD。")
    if verified == 0:
        print("  尚无任何一行具备可下单身份。")
    print("结果:", "ALL PASS" if not missing and verified else "FAIL")
    return 0 if not missing and verified else 1


if __name__ == "__main__":
    sys.exit(main())
