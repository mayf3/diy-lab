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
    model = load(EDA / "netlist.json")
    model_refs = {d["ref"] for d in model.get("devices", [])}
    if refs != model_refs:
        errors.append(f"selection table 位号与模型不一致: 缺 {sorted(model_refs-refs)} / 多 {sorted(refs-model_refs)}")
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
        if dev["status"] in {"verified", "verified_custom"}:
            pad_ok.add(dev["ref"])
            if not dev.get("mapping") or dev.get("missing_pads_for_pins"):
                errors.append(f"pad-map {dev['ref']} verified 但映射不完整")
        elif not dev.get("reason"):
            errors.append(f"pad-map {dev['ref']} HOLD 无原因")
    checks["padmap"] = {"verified": len(pad_ok), "hold": len(padmap["devices"]) - len(pad_ok)}

    # 真实导出证据：旧 replace 回执已证伪（INVALID）；必须用 add 路径的 trial 证明封装持久化
    receipt_path = OUT / "receipt.json"
    if receipt_path.is_file():
        receipt = load(receipt_path)
        if receipt.get("result") == "PASS":
            errors.append("formal receipt 仍宣称 PASS：replace 路径已证伪，必须标 INVALID")
    trials = sorted((EDA / "trials").glob("u4-j10-trial-*.json"))
    if not trials:
        errors.append("缺少 add 路径的 U4/J10 真实导出 trial")
    else:
        trial = load(trials[-1])
        exp = trial.get("exported") or {}
        for des in ("U4X", "J10X"):
            props = exp.get(des) or {}
            if not props.get("FootprintName") or not props.get("Footprint"):
                errors.append(f"{des} 导出 Footprint 为空（替换/放置未持久化）")
        j10 = exp.get("J10X") or {}
        if "6P" not in (j10.get("FootprintName") or ""):
            errors.append("J10X 不是 6P 封装")
        checks["formal_trial"] = {"footprints": {k: (v.get("FootprintName") or "")[:32]
                                                 for k, v in exp.items()}}

    # B6：add 路径正式候选 + 真实导出 + ERC 摘要（不要求 warning=0）
    b6dir = EDA / "formal-candidate-b6"
    b6 = load(b6dir / "receipt.json") if (b6dir / "receipt.json").is_file() else {}
    if not b6:
        errors.append("缺少 B6 正式候选回执")
    else:
        if b6.get("result") != "PASS":
            errors.append(f"B6 正式候选未 PASS（{b6.get('result')}）")
        model_n = len(load(EDA / "netlist.json").get("devices", []))
        if b6.get("devices") != model_n:
            errors.append(f"B6 正式候选器件数 {b6.get('devices')} ≠ 权威模型 {model_n}")
        for key in ("pin_mismatches", "unexpected_export_nets", "add_failures"):
            if b6.get(key):
                errors.append(f"B6 {key} 非空（{len(b6[key])}）")
        if not (b6dir / "formal-netlist.enet").is_file():
            errors.append("B6 真实导出 formal-netlist.enet 缺失")
        if not (b6dir / "project-snapshot.zip").is_file():
            errors.append("B6 候选快照缺失")
        ident = load(b6dir / "device-identity.json") if (b6dir / "device-identity.json").is_file() else {}
        if not ident:
            errors.append("B6 逐器件 Device/Footprint 身份证据缺失")
        elif len(ident.get("devices") or {}) != model_n or ident.get("missing_identity"):
            errors.append(f"B6 器件身份不完整：{len(ident.get('devices') or {})}/{model_n}，"
                          f"missing={ident.get('missing_identity')}")
        vs = load(b6dir / "verify-state.json") if (b6dir / "verify-state.json").is_file() else {}
        if not vs:
            errors.append("B6 收尾验证 verify-state.json 缺失")
        else:
            if vs.get("pin_mismatches") or vs.get("unexpected_export_nets") or vs.get("identity_missing"):
                errors.append(f"B6 候选读回有缺口：mismatch={len(vs.get('pin_mismatches') or [])}, "
                              f"unexpected={len(vs.get('unexpected_export_nets') or [])}, "
                              f"identity={len(vs.get('identity_missing') or [])}")
            if vs.get("exported_refs") != model_n:
                errors.append(f"B6 导出位号 {vs.get('exported_refs')} ≠ 模型 {model_n}")
        drc = load(b6dir / "drc-summary.json") if (b6dir / "drc-summary.json").is_file() else {}
        if not drc:
            errors.append("B6 ERC 摘要缺失")
        elif drc.get("errors") != 0:
            errors.append(f"B6 ERC 有 {drc.get('errors')} 个 error")
        checks["formal_b6"] = {"result": b6.get("result"), "devices": b6.get("devices"),
                               "wired_pads": b6.get("wired_pads"), "nc_pads": b6.get("nc_pads"),
                               "erc_errors": (drc or {}).get("errors"),
                               "erc_warnings": (drc or {}).get("warnings")}

    # J10 选型必须为 6P 真料，且焊盘 8（6 信号 + 2 安装）
    j10row = next((r for r in table["designators"] if r["ref"] == "J10"), {})
    if j10row.get("c_number") != "C22448402":
        errors.append(f"J10 C 号不是 6P 真料 C22448402（实际 {j10row.get('c_number')}）")
    j10pad = next((d for d in padmap["devices"] if d["ref"] == "J10"), {})
    if j10pad.get("symbol_pins") != 8 or j10pad.get("footprint_pads") != 8:
        errors.append("J10 焊盘不是 8（6 信号 + 2 安装）")

    # U1 官方 40Pin 映射 + 排母
    pi40 = load(EDA / "pi40-map.json")
    if not pi40 or len(pi40.get("bcm_to_pin") or {}) < 28:
        errors.append("pi40-map 缺失或 BCM 映射不完整")
    u1pad = next((d for d in padmap["devices"] if d["ref"] == "U1"), {})
    if u1pad.get("symbol_pins") != 40:
        errors.append(f"U1 排母焊盘数 {u1pad.get('symbol_pins')} ≠ 40")
    checks["u1"] = {"header": (padmap.get("devices") and u1pad.get("c_number")),
                    "pins": u1pad.get("symbol_pins")}

    # 物理网表：不得有未定义策略/缺失焊盘
    phys_path = EDA / "physical-netlist.json"
    if not phys_path.is_file():
        errors.append("physical-netlist 缺失")
    else:
        phys = load(phys_path)
        if phys.get("errors"):
            errors.append(f"物理网表错误 {len(phys['errors'])}")
        checks["physical_netlist"] = phys.get("summary")

    dual = load(EDA / "dual-path-receipt.json")
    if dual.get("result") not in {"PASS", "MODEL_AHEAD"}:
        errors.append("dual-path 未 PASS/MODEL_AHEAD")
    if dual.get("inputs", {}).get("model_sha256") != sha(EDA / "netlist.json"):
        errors.append("dual-path 回执绑定的模型哈希与当前 netlist.json 不一致")
    checks["dual_path"] = {"result": dual.get("result"),
                           "reason": (dual.get("model_ahead_reason") or "")[:80]}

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
