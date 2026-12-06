#!/usr/bin/env python3
"""逻辑引脚 → 物理焊盘 交叉验证（T12-C）。

输入（均为真实导出/权威数据，只读，不写工程）：
- eda/exports/netlist-from-eda.json（编辑器真实导出网表，逐引脚 net）
- eda/selection-matrix.json（唯一权威选型矩阵）
- eda/pad-map.json（由矩阵派生的映射）

输出 receipt：
- 每个 VERIFIED 焊盘器件：pad → net 的物理网表（用于制造前复核）
- 覆盖统计：已映射引脚数 / 未映射（HOLD 器件）清单
- 缺陷检测：重复焊盘（两个逻辑引脚落到同一 pad）、矩阵缺脚、导出缺脚
边界声明：本脚本不能证明 footprint 几何正确（无真实库封装）；只证明"逻辑名→焊盘号"
映射闭合与无冲突。ERC 原始返回值另录，不解释为通过。
运行：python3 source-data/christmas-buddy/eda/physical_map_verify.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = Path(__file__).parent.parent
EXPORT = json.loads((BASE / "eda/exports/netlist-from-eda.json").read_text(encoding="utf-8"))
MATRIX = json.loads((BASE / "eda/selection-matrix.json").read_text(encoding="utf-8"))
PAD = json.loads((BASE / "eda/pad-map.json").read_text(encoding="utf-8"))

exp_pins = {}
for _, comp in (EXPORT.get("components") or {}).items():
    ref = comp.get("props", {}).get("Designator")
    for pname, pi in (comp.get("pinInfoMap") or {}).items():
        exp_pins[(ref, str(pi.get("name", pname)))] = pi.get("net", "")

rows = {r["ref"]: r for r in MATRIX["rows"]}
receipt = {"schema": "cbu-physical-map/1.0", "date": "2026-11-29",
           "inputs": {"export": "eda/exports/netlist-from-eda.json",
                       "matrix": "eda/selection-matrix.json",
                       "pad_map": "eda/pad-map.json"},
           "physical_netlist": {}, "unmapped": {}, "defects": [],
           "boundary": "只验证逻辑名→焊盘号闭合与无冲突；不证明 footprint 几何/焊盘尺寸正确（无库封装）。"}

mapped_total = 0
for ref, r in rows.items():
    padmap = PAD["devices"].get(ref, {}).get("pins") or {}
    if not padmap:
        receipt["unmapped"][ref] = [p for p in r["pins"]]
        continue
    phys = {}
    inv = {}
    for pin in r["pins"]:
        pad = padmap.get(pin)
        if pad is None:
            receipt["defects"].append({"ref": ref, "defect": "matrix_pin_without_pad", "pin": pin})
            continue
        if pad in inv and inv[pad] != pin:
            receipt["defects"].append({"ref": ref, "defect": "duplicate_pad",
                                        "pad": pad, "pins": [inv[pad], pin]})
        inv[pad] = pin
        net = exp_pins.get((ref, pin))
        if net is None:
            receipt["defects"].append({"ref": ref, "defect": "export_missing_pin", "pin": pin})
            continue
        if net:
            phys[pad] = net
        mapped_total += 1
    receipt["physical_netlist"][ref] = phys

for (ref, pin) in exp_pins:
    if ref in rows and pin not in rows[ref]["pins"]:
        receipt["defects"].append({"ref": ref, "defect": "export_extra_pin", "pin": pin})

receipt["summary"] = {
    "devices_total": len(rows),
    "devices_with_pad_map": sum(1 for r in rows.values()
                                 if PAD["devices"].get(r["ref"], {}).get("pins")),
    "pins_mapped": mapped_total,
    "pins_unmapped": sum(len(v) for v in receipt["unmapped"].values()),
    "defects": len(receipt["defects"]),
}
(BASE / "eda/physical-map-receipt.json").write_text(
    json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(receipt["summary"], ensure_ascii=False))
if receipt["defects"]:
    for d in receipt["defects"][:8]:
        print("  defect:", d)
    sys.exit(1)
print("物理映射闭合：无重复焊盘/无缺脚/无多余脚；未映射器件:", len(receipt["unmapped"]))
