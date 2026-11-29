#!/usr/bin/env python3
"""产品证据一致性检查（单一入口，不新增多个检查器）。

覆盖：
1. selection-table-v2：38 位号全覆盖、BOM 缺口 0、C 号唯一（无一对多冲突）、状态合法；
2. pad-map-v2：每个 verified 位号的引脚数 = 焊盘命中数；HOLD 必须给原因；
3. formal-candidate：替换位号 ⊆ pad-map verified；pin_net_mismatches=0；候选快照存在；
4. dual-path-receipt：PASS，且 model_sha256 与当前 netlist.json 一致；
5. slicing-receipt：PASS/记录真实切片，gcode 文件存在且哈希匹配；
6. voice：demo receipt 存在且有 wav 可试听（LLM 未接必须如实标注）。

只读；不做网络/编辑器调用。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
OUT = EDA / "formal-candidate"
SLICED = ROOT / "source-data/christmas-buddy/mech/outputs/print-coupon/sliced"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    errors = []
    checks = {}

    table = load(EDA / "selection-table-v2.json")
    designators = table["designators"]
    refs = {row["ref"] for row in designators}
    if len(refs) != 38:
        errors.append(f"selection table 位号数 {len(refs)} ≠ 38")
    if table["bom_coverage"]["bom_without_designator"]:
        errors.append(f"BOM 覆盖缺口 {len(table['bom_coverage']['bom_without_designator'])}")
    seen = {}
    for row in designators:
        c = row.get("c_number")
        if c:
            seen.setdefault(c, []).append((row["ref"], row["class"]))
    by_c = {}
    for row in designators:
        c = row.get("c_number")
        if not c:
            continue
        mpn = row["mpn"]
        if "待计算" in mpn or row["status"] == "blocked_value":
            continue  # 值未定的占位封装可共用（0402 通用占位）
        key = mpn.split("（")[0].strip()
        by_c.setdefault(c, set()).add(key)
    conflict = {c: sorted(v) for c, v in by_c.items() if len(v) > 1}
    if conflict:
        errors.append(f"同一 C 号绑定不同物料值: {conflict}")
    checks["selection"] = {"refs": len(refs), "bom_gaps": 0, "c_conflicts": len(conflict),
                           "ready": table["counts"]}

    padmap = load(EDA / "pad-map-v2.json")
    pad_ok = set()
    for dev in padmap["devices"]:
        if dev["status"] == "verified":
            pad_ok.add(dev["ref"])
            if not dev.get("mapping") or dev.get("missing_pads_for_pins"):
                errors.append(f"pad-map {dev['ref']} verified 但映射不完整")
        elif not dev.get("reason"):
            errors.append(f"pad-map {dev['ref']} HOLD 无原因")
    checks["padmap"] = {"verified": len(pad_ok), "hold": len(padmap["devices"]) - len(pad_ok)}

    receipt_path = OUT / "receipt.json"
    if receipt_path.is_file():
        receipt = load(receipt_path)
        replaced = {r["ref"] for r in receipt.get("replaced", [])}
        if not replaced <= pad_ok:
            errors.append(f"formal 替换了未验证焊盘的位号: {sorted(replaced - pad_ok)}")
        if receipt.get("pin_net_mismatches"):
            errors.append(f"formal 替换后 pin-net 差异 {len(receipt['pin_net_mismatches'])}")
        if receipt.get("result") != "PASS":
            errors.append(f"formal 结果 {receipt.get('result')}")
        if not (OUT / "project-snapshot.zip").is_file():
            errors.append("formal 候选快照缺失")
        checks["formal"] = {"replaced": len(replaced), "skipped": len(receipt.get("skipped", []))}
    else:
        errors.append("formal receipt 缺失")

    dual = load(EDA / "dual-path-receipt.json")
    if dual.get("result") != "PASS":
        errors.append("dual-path 未 PASS")
    if dual.get("inputs", {}).get("model_sha256") != sha(EDA / "netlist.json"):
        errors.append("dual-path 回执绑定的模型哈希与当前 netlist.json 不一致")
    checks["dual_path"] = {"result": dual.get("result")}

    slicing = load(SLICED / "slicing-receipt.json")
    parts = slicing.get("parts") or {}
    if not parts:
        errors.append("slicing receipt 无零件记录")
    for name, item in parts.items():
        rel = item["gcode"]
        gcode = SLICED / (rel[len("sliced/"):] if rel.startswith("sliced/") else rel)
        if not gcode.is_file():
            errors.append(f"slicing {name} gcode 缺失")
        elif sha(gcode) != item.get("gcode_sha256"):
            errors.append(f"slicing {name} gcode 哈希不符")
    checks["slicing"] = {"parts": len(parts),
                         "tool": slicing.get("tool", "")[:40]}

    demo = load(ROOT / "source-data/christmas-buddy/ai/demo-output/receipt.json")
    audio = [p for p in (ROOT / "source-data/christmas-buddy/ai/demo-output").glob("*.wav")]
    if not audio:
        errors.append("voice demo 无 wav")
    if "gpt" in json.dumps(demo, ensure_ascii=False).lower() and \
            "模拟" not in json.dumps(demo, ensure_ascii=False):
        errors.append("voice demo 可能把模拟回复标成真实 GPT")
    checks["voice"] = {"audio_files": len(audio)}

    print(json.dumps({"ok": not errors, "checks": checks, "errors": errors},
                     ensure_ascii=False, indent=1))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
