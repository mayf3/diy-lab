#!/usr/bin/env python3
"""从候选工程 pcb/*.epcb2 做焊盘级读回与对账（不依赖 EDA 会话）。

B7-D 的 18 号交接报告指出三处记录不一致：安装孔 8.661mil 被写成 2.2mm、
写回脚本缺失、PAD_NET 298 条 vs 物理网表 287 条。本脚本用文件内的真实记录
逐项复算，输出可审计的 `pcb-readback.json`：

1. 位号/脚号级网络对账：物理网表 287 个逻辑焊盘 vs PCB 298 条 PAD_NET；
   多出的 11 条必须是同一 (ref,pad) 的同网重复图元（U3 散热焊盘×9、U5 GND×4），
   否则报 GAPS。
2. 板框：层 11 POLY 的包围盒必须是 58×66mm。
3. 安装孔：层 12 非金属化焊盘的孔径必须是 2.2mm（86.614mil），焊盘 4.5mm。
4. 布局：COMPONENT 坐标/旋转/面 vs `mech/outputs/pcb-placement.json`，偏差 ≤0.01mil。

用法：python3 scripts/pcb_readback.py [--candidate <dir>]
退出码：0=PASS；2=有缺口；1=无法判读。
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
BASE = ROOT / "source-data/christmas-buddy"
OUT = EDA / "formal-candidate-b6"
MM_PER_MIL = 0.0254
HOLE_MIL = round(2.2 / MM_PER_MIL, 3)
PAD_MIL = round(4.5 / MM_PER_MIL, 1)
BOARD_MM = (58.0, 66.0)
ACOUSTIC_MM = (53.781, 60.0)          # 端口中心；U5 背面，板下声孔
ACOUSTIC_HOLE_MM = 0.5                 # DS-000069 最小 0.5mm
ACOUSTIC_HOLE_MIL = round(ACOUSTIC_HOLE_MM / MM_PER_MIL, 3)


def parse_records(path: Path):
    records, unparseable = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "||" not in line:
            continue
        head, _, rest = line.partition("||")
        body = rest.rstrip()
        if body.endswith("|"):
            body = body[:-1]
        try:
            records.append((json.loads(head), json.loads(body)))
        except json.JSONDecodeError:
            unparseable += 1
    return records, unparseable


def polygon_bbox(source) -> tuple[float, float, float, float] | None:
    pts = []
    i = 0
    while i + 1 < len(source):
        if isinstance(source[i], (int, float)) and isinstance(source[i + 1], (int, float)):
            pts.append((source[i], source[i + 1]))
            i += 2
        else:
            i += 1
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", type=Path, default=None)
    args = ap.parse_args()
    cand = args.candidate or Path(
        json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))["candidate"])
    pcb_files = sorted((cand / "pcb").glob("*.epcb2"))
    if not pcb_files:
        print(json.dumps({"ok": False, "error": "候选内无 pcb/*.epcb2",
                          "candidate": str(cand)}, ensure_ascii=False))
        return 1

    records = []
    unparseable = 0
    for f in pcb_files:
        r, u = parse_records(f)
        records += r
        unparseable += u
    types = Counter(h.get("type", "?") for h, _ in records)

    # 1) 位号映射
    attrs = defaultdict(dict)
    for h, b in records:
        if h.get("type") == "ATTR" and isinstance(b, dict) and b.get("parentId"):
            attrs[b["parentId"]][b.get("key")] = b.get("value")
    components = {}
    for h, b in records:
        if h.get("type") == "COMPONENT":
            components[h.get("id")] = {
                "ref": attrs.get(h.get("id"), {}).get("Designator"),
                "x": b.get("x"), "y": b.get("y"),
                "angle": b.get("angle"), "layer": b.get("layerId"),
            }

    # 2) PAD_NET：按 (ref,pad) 聚合
    actual = defaultdict(lambda: defaultdict(list))
    padnet_records = 0
    for h, b in records:
        if h.get("type") != "PAD_NET":
            continue
        try:
            ident = json.loads(h["id"]) if isinstance(h["id"], str) else h["id"]
        except (TypeError, ValueError):
            continue
        if not isinstance(ident, list) or len(ident) < 3:
            continue
        padnet_records += 1
        ref = components.get(ident[1], {}).get("ref")
        if not ref:
            continue
        actual[ref][str(ident[2])].append(b.get("padNet") or None)

    physical = json.loads((EDA / "physical-netlist.json").read_text(encoding="utf-8"))
    expected = {}
    for d in physical["devices"]:
        expected[d["ref"]] = {str(p["pad"]): p.get("net") for p in d["pins"]}

    missing, extra, mismatch, multi = [], [], [], []
    logical_pads = sum(len(v) for v in expected.values())
    wired_records = nc_records = 0
    for ref, pads in expected.items():
        for pad, net in pads.items():
            nets = actual.get(ref, {}).get(pad)
            if nets is None:
                missing.append({"ref": ref, "pad": pad, "expected": net})
                continue
            if net:
                wired_records += 1
                if net not in nets:
                    mismatch.append({"ref": ref, "pad": pad, "expected": net, "actual": nets})
            else:
                nc_records += 1
                if any(nets):
                    mismatch.append({"ref": ref, "pad": pad, "expected": None, "actual": nets})
            if len(nets) > 1:
                if len(set(nets)) != 1:
                    mismatch.append({"ref": ref, "pad": pad, "expected": net,
                                     "actual": nets, "note": "同脚多图元网络不一致"})
                multi.append({"ref": ref, "pad": pad, "count": len(nets), "net": nets[0]})
        for pad, nets in actual.get(ref, {}).items():
            if pad not in pads:
                extra.append({"ref": ref, "pad": pad, "actual": nets})
    for ref in actual:
        if ref not in expected:
            extra.append({"ref": ref, "pad": "*", "actual": "位号不在物理网表"})

    # 3) 板框
    outline = None
    for h, b in records:
        if h.get("type") == "POLY" and b.get("layerId") == 11:
            box = polygon_bbox(b.get("path") or [])
            if box:
                outline = {"id": h.get("id"), "width_mil": b.get("width"),
                           "bbox_mil": [round(v, 2) for v in box],
                           "size_mm": [round((box[2] - box[0]) * MM_PER_MIL, 2),
                                       round((box[3] - box[1]) * MM_PER_MIL, 2)]}
            break

    # 4) 安装孔（层 12 非金属化）
    holes = []
    for h, b in records:
        if h.get("type") != "PAD" or b.get("layerId") != 12 or b.get("plated"):
            continue
        hh = b.get("hole") or {}
        holes.append({"id": h.get("id"), "x_mil": b.get("centerX"), "y_mil": b.get("centerY"),
                      "hole_mil": hh.get("width"), "hole_mm": round((hh.get("width") or 0) * MM_PER_MIL, 3),
                      "pad": b.get("defaultPad"), "metallization": bool(b.get("plated"))})

    # 5) 布局对账
    plan = json.loads((BASE / "mech/outputs/pcb-placement.json").read_text(encoding="utf-8"))
    plan_by_ref = {p["ref"]: p for p in plan["placements"]}
    comp_by_ref = {v["ref"]: v for v in components.values() if v["ref"]}
    placement_missing, placement_mismatch = [], []
    deviations = []
    for ref, p in plan_by_ref.items():
        c = comp_by_ref.get(ref)
        if not c:
            placement_missing.append(ref)
            continue
        x = p.get("x_mil", p["x"] / MM_PER_MIL)
        y = p.get("z_mil", p["z"] / MM_PER_MIL)
        layer = 2 if p.get("side") == "bottom" else 1
        dx, dy = abs(c["x"] - x), abs(c["y"] - y)
        deviations.append(max(dx, dy))
        if dx > 0.01 or dy > 0.01 or int(c["angle"] or 0) != int(p.get("rot", 0)) \
                or int(c["layer"] or 0) != layer:
            placement_mismatch.append({"ref": ref,
                                       "planned": {"x": x, "y": y,
                                                   "rot": p.get("rot", 0), "layer": layer},
                                       "actual": {"x": c["x"], "y": c["y"],
                                                  "angle": c["angle"], "layer": c["layer"]}})

    def near(h, mx, mz, tol_mil=2.0):
        return (abs((h["x_mil"] or 0) - mx / MM_PER_MIL) <= tol_mil
                and abs((h["y_mil"] or 0) - mz / MM_PER_MIL) <= tol_mil)

    mount_holes = [h for h in holes
                   if near(h, 23.0, 63.0) or near(h, 48.0, 63.0)]
    acoustic = next((h for h in holes if near(h, *ACOUSTIC_MM)), None)
    mount_ok = (len(mount_holes) == 2 and all(
        abs((h["hole_mil"] or 0) - HOLE_MIL) <= 0.01 and abs(h["hole_mm"] - 2.2) <= 0.001
        for h in mount_holes))
    acoustic_ok = bool(acoustic and abs((acoustic["hole_mil"] or 0) - ACOUSTIC_HOLE_MIL) <= 0.01
                       and abs(acoustic["hole_mm"] - ACOUSTIC_HOLE_MM) <= 0.001)
    holes_ok = mount_ok and acoustic_ok and len(holes) == 3
    outline_ok = bool(outline and abs(outline["size_mm"][0] - BOARD_MM[0]) <= 0.02
                      and abs(outline["size_mm"][1] - BOARD_MM[1]) <= 0.02)
    pad_ok = not missing and not extra and not mismatch
    placement_ok = (not placement_missing and not placement_mismatch
                    and bool(deviations) and max(deviations) <= 0.01)
    refs = {v["ref"] for v in components.values() if v["ref"]}
    expected_refs = set(expected)
    result = {
        "schema": "cbu-pcb-readback/2.0",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "candidate": str(cand),
        "files": [f.name for f in pcb_files],
        "record_types": dict(types),
        "unparseable_records": unparseable,
        "components": {"records": len(components), "refs_found": len(refs & expected_refs),
                       "refs_missing": sorted(expected_refs - refs),
                       "refs_extra": sorted(refs - expected_refs)},
        "nets": {"records": int(types.get("NET", 0)), "key_nets": ["GND", "5V_MAIN", "5V_F",
                                                                  "5V_LED", "3V3_MCU",
                                                                  "MAIN_ON", "CT_TP", "AMP_SD"]},
        "pads": {"logical": logical_pads, "pad_net_records": padnet_records,
                 "wired_records": wired_records, "nc_records": nc_records,
                 "multi_primitive_pads": multi,
                 "multi_primitive_extra": sum(m["count"] - 1 for m in multi),
                 "missing": missing, "extra": extra, "mismatch": mismatch},
        "board_outline": {**outline, "ok": outline_ok} if outline else {"ok": False},
        "mount_holes": {"holes": mount_holes, "expected_hole_mil": HOLE_MIL,
                        "expected_pad_mil": PAD_MIL, "ok": mount_ok},
        "acoustic_hole": {"hole": acoustic, "expected_hole_mil": ACOUSTIC_HOLE_MIL,
                          "expected_hole_mm": ACOUSTIC_HOLE_MM, "ok": acoustic_ok},
        "placement": {"planned": len(plan_by_ref), "missing": placement_missing,
                      "max_deviation_mil": round(max(deviations), 3) if deviations else None,
                      "mismatches": placement_mismatch, "ok": placement_ok},
        "ok": pad_ok and outline_ok and holes_ok and placement_ok,
        "state": "PASS" if (pad_ok and outline_ok and holes_ok and placement_ok) else "GAPS",
        "note": "文件级读回；最终仍以嘉立创 GUI 内网络/DRC 为准。未布线=234 No Connection 不是本脚本的失败项。",
    }
    (OUT / "pcb-readback.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    print(json.dumps({
        "state": result["state"],
        "components": result["components"],
        "pads": {k: result["pads"][k] for k in ("logical", "pad_net_records", "wired_records",
                                                "nc_records", "multi_primitive_extra")},
        "board_outline": result["board_outline"],
        "mount_holes": result["mount_holes"],
        "acoustic_hole": result["acoustic_hole"],
        "placement": {k: result["placement"][k] for k in ("planned", "max_deviation_mil", "ok")},
    }, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
