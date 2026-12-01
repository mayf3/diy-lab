#!/usr/bin/env python3
"""参数化 PCB 初始布局（B7-D2）。

输入：
  - eda/netlist.json            61 位号（权威）
  - mech/pcb-layout-prep.json   分区契约 v3（每区 refs 必须覆盖网表且不重）
  - eda/pcb-bbox.json           导入后真实焊盘包络（mil）
输出：
  - mech/outputs/pcb-placement.json  局部 mm + mil 坐标、旋转、面、碰撞/keepout 报告

规则：
  - 大件/边缘连接器用 MANUAL 坐标（出线方向按契约）；
  - 其余按 zone 做货架装箱（0.5mm 间距），先 0° 后 90°；
  - 同面 AABB 碰撞检查；through 件与两面都检查；
  - keepout：z<2、安装孔 r=2.25+3mm、ESP32 天线区、mic 声孔区（排除自身）。

这是“规划+写回前校验”，不直接改 EDA；写回由 scripts/pcb_layout_apply.py 执行。
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
OUT = BASE / "mech/outputs/pcb-placement.json"

BOARD_W, BOARD_H = 58.0, 66.0
CLEAR = 0.7          # 件间最小间距 mm
EDGE_PAD = 0.5       # 距 zone 边 mm

# 大件/连接器实际外形（mm，未旋转）。0402/0603 等默认用焊盘包络+余量。
COURTYARD = {
    "U1": (51.0, 5.1),
    "U3": (25.5, 18.0),
    "U2": (3.6, 3.6),
    "U4": (3.8, 2.5),
    "U6": (3.8, 2.5),
    "U8": (2.4, 2.0),
    "U5": (3.5, 2.7),
    "Q1": (3.0, 2.6),
    "L1": (7.2, 5.7),
    "C_BULK": (8.84, 6.3),
    "D1": (6.4, 2.6),
    "F1": (4.1, 1.7),
    "F2": (4.1, 1.7),
    "F3": (4.1, 1.7),
    "J1": (9.85, 3.5),
    "J4": (8.2, 5.0),
    "J5": (8.5, 5.0),
    "J6": (8.5, 5.0),
    "J7": (8.5, 5.0),
    "J8": (8.5, 5.0),
    "J9": (6.4, 5.5),
    "J10": (12.0, 5.5),
    "SW5": (8.8, 3.9),
    "SW1": (7.0, 4.45),
    "SW2": (7.0, 4.45),
    "SW3": (7.0, 4.45),
    "SW4": (7.0, 4.45),
    "SW6": (7.0, 4.45),
    "C_OUT1": (4.7, 1.7),
    "C_OUT2": (4.7, 1.7),
    "C_IN": (3.4, 1.35),
    "C_AMP1": (3.4, 1.35),
    "C_ESP1": (3.4, 1.35),
}

# ref -> (x, z, rot, side)  side: top/bottom/through
MANUAL = {
    "U1": (25.0, 31.5, 90, "through"),
    "U3": (10.2, 48.6, 90, "top"),
    "J1": (12.0, 3.75, 0, "bottom"),
    "SW5": (3.0, 7.0, 90, "bottom"),
    "J9": (3.5, 15.0, 90, "bottom"),
    "J5": (56.0, 10.5, 0, "top"),
    "J6": (56.0, 19.0, 0, "top"),
    "J7": (56.0, 27.5, 0, "top"),
    "J8": (56.0, 33.0, 0, "bottom"),
    "J10": (56.0, 45.0, 0, "top"),
    "J4": (39.5, 29.5, 0, "top"),
    "SW6": (35.0, 62.0, 0, "top"),
    "SW1": (32.0, 13.0, 0, "top"),
    "SW2": (39.6, 13.0, 0, "top"),
    "SW3": (32.0, 18.5, 0, "top"),
    "SW4": (39.6, 18.5, 0, "top"),
    "U2": (46.2, 25.6, 0, "top"),
    "C_AMP1": (48.0, 34.5, 0, "top"),
    "C_AMP2": (40.0, 25.0, 0, "top"),
    "R_MODE": (49.0, 32.0, 0, "top"),
    "U7": (49.0, 30.0, 0, "top"),
    # 底端口麦：U5/C_MIC/R_MIC_SD 全部背面，正面留给声管法兰；端口在封装 +X 侧 0.781mm
    "U5": (53.0, 60.0, 0, "bottom"),
    "C_MIC": (50.8, 57.4, 0, "bottom"),
    "R_MIC_SD": (55.5, 58.0, 0, "bottom"),
    "Q1": (33.0, 40.0, 0, "top"),
    "R_G": (31.0, 38.0, 0, "top"),
    "S3": (35.0, 38.0, 0, "top"),
    "F1": (7.6, 7.0, 0, "top"),
    "U8": (11.5, 7.0, 0, "top"),
    "C_CT": (14.3, 7.0, 0, "top"),
    "R_ON_PD": (17.0, 7.0, 0, "top"),
    "R_CC1": (6.5, 9.5, 0, "top"),
    "R_CC2": (9.5, 9.5, 0, "top"),
    "D1": (14.5, 11.5, 0, "top"),
    "C_BULK": (13.5, 16.6, 0, "top"),
    "L1": (13.1, 23.2, 0, "top"),
    "C_OUT1": (11.85, 27.6, 0, "top"),
    "C_OUT2": (17.25, 27.6, 0, "top"),
    "C_IN": (11.2, 29.8, 0, "top"),
    "R_FBL": (14.62, 29.7, 0, "top"),
    "R_EN2": (17.35, 29.7, 0, "top"),
    "R_FBH": (20.08, 29.7, 0, "top"),
    "U4": (20.5, 21.0, 0, "top"),
    "C_BST": (14.0, 15.0, 0, "bottom"),
    "C_INHF": (16.0, 15.0, 0, "bottom"),
    "U6": (46.5, 10.0, 0, "top"),
    "F2": (45.0, 14.0, 90, "top"),
    "F3": (47.5, 14.0, 90, "top"),
    "C_U6A": (44.8, 19.0, 0, "top"),
    "C_U6B": (47.2, 19.0, 0, "top"),
    "C_LED1": (44.8, 20.5, 0, "top"),
    "C_LED2": (47.2, 20.5, 0, "top"),
    "C_LED3": (44.8, 22.0, 0, "top"),
    "C_LED4": (47.2, 22.0, 0, "top"),
    "S1": (44.8, 17.3, 0, "top"),
    "S2": (47.2, 17.3, 0, "top"),
}

# zone -> 实际装箱矩形（缺省用 zone.rect）；用于排除已手工放置的大件
PACK_RECT = {
    "esp32": (0.0, 18.0, 31.5, 36.0),
    "usb_c_power": (0.0, 16.0, 2.5, 11.0),
    "led_buffer_power": (44.0, 49.0, 8.0, 24.0),
}

# 特殊：THT/背面条目
BACK_REFS = {"J1", "J8", "J9", "SW5"}
THROUGH_REFS = {"U1"}


def load() -> tuple[list[str], list[dict], dict]:
    nl = json.loads((BASE / "eda/netlist.json").read_text(encoding="utf-8"))
    refs = [d["ref"] for d in nl["devices"]]
    prep = json.loads((BASE / "mech/pcb-layout-prep.json").read_text(encoding="utf-8"))
    bbox = json.loads((BASE / "eda/pcb-bbox.json").read_text(encoding="utf-8"))
    sizes = {d["ref"]: tuple(d["size_mm"]) for d in bbox["devices"]}
    return refs, prep["zones"], sizes


def courtyard(ref: str, sizes: dict) -> tuple[float, float]:
    if ref in COURTYARD:
        return COURTYARD[ref]
    if ref not in sizes:
        raise SystemExit(f"no bbox for {ref}")
    w, h = sizes[ref]
    return (max(w + 0.6, 1.2), max(h + 0.6, 0.8))


def rotated(w: float, h: float, rot: int) -> tuple[float, float]:
    return (h, w) if rot % 180 == 90 else (w, h)


def pack(zone: dict, refs: list[str], sizes: dict) -> tuple[list[dict], list[str]]:
    x1, x2, z1, z2 = PACK_RECT.get(zone["name"], zone["rect"])
    x1 += EDGE_PAD; x2 -= EDGE_PAD; z1 += EDGE_PAD; z2 -= EDGE_PAD
    items = sorted(refs, key=lambda r: -(courtyard(r, sizes)[0] * courtyard(r, sizes)[1]))
    placed, overflow = [], []
    cx, cz, row_h = x1, z1, 0.0
    for ref in items:
        w, h = courtyard(ref, sizes)
        chosen = None
        for rot in (0, 90):
            rw, rh = rotated(w, h, rot)
            if rw <= x2 - x1 + 1e-9 and rh <= z2 - z1 + 1e-9:
                # 当前行放得下
                if cx + rw <= x2 + 1e-9:
                    chosen = (rot, rw, rh, cx, cz)
                    break
                # 换行放得下
                nz = cz + row_h + CLEAR
                if nz + rh <= z2 + 1e-9:
                    chosen = (rot, rw, rh, x1, nz)
                    break
        if chosen is None:
            overflow.append(ref)
            continue
        rot, rw, rh, px, pz = chosen
        if px == x1 and pz > cz:
            cx, cz, row_h = x1, pz, rh
        else:
            row_h = max(row_h, rh)
        placed.append({"ref": ref, "x": round(px + rw / 2, 2), "z": round(pz + rh / 2, 2),
                       "rot": rot, "side": "top", "courtyard": [round(rw, 2), round(rh, 2)],
                       "source": "packed"})
        cx = px + rw + CLEAR
        row_h = max(row_h, rh)
    return placed, overflow


def rect_of(p: dict) -> tuple[float, float, float, float]:
    w, h = p["courtyard"]
    return (p["x"] - w / 2, p["x"] + w / 2, p["z"] - h / 2, p["z"] + h / 2)


def overlap(a: tuple, b: tuple) -> bool:
    return a[0] < b[1] - 1e-9 and b[0] < a[1] - 1e-9 and a[2] < b[3] - 1e-9 and b[2] < a[3] - 1e-9


def sides(p: dict) -> set[str]:
    if p["ref"] in THROUGH_REFS:
        return {"top", "bottom"}
    return {p.get("side", "top")}


def main() -> int:
    refs, zones, sizes = load()
    zone_refs = [r for z in zones for r in z["refs"]]
    missing = sorted(set(refs) - set(zone_refs))
    extra = sorted(set(zone_refs) - set(refs))
    dup = sorted({r for r in zone_refs if zone_refs.count(r) > 1})
    coverage_ok = not missing and not extra and not dup

    placements, overflows = [], {}
    for zone in zones:
        todo = [r for r in zone["refs"] if r not in MANUAL]
        packed, over = pack(zone, todo, sizes)
        placements += packed
        if over:
            overflows[zone["name"]] = over
    for ref, (x, z, rot, side) in MANUAL.items():
        w, h = courtyard(ref, sizes)
        rw, rh = rotated(w, h, rot)
        placements.append({"ref": ref, "x": x, "z": z, "rot": rot, "side": side,
                           "courtyard": [round(rw, 2), round(rh, 2)], "source": "manual"})
    placements.sort(key=lambda p: p["ref"])

    collisions = []
    for i, a in enumerate(placements):
        for b in placements[i + 1:]:
            if sides(a) & sides(b) and overlap(rect_of(a), rect_of(b)):
                collisions.append({"a": a["ref"], "b": b["ref"],
                                   "rect_a": [round(v, 2) for v in rect_of(a)],
                                   "rect_b": [round(v, 2) for v in rect_of(b)]})

    keepout, warnings = [], []
    holes = [(23.0, 63.0), (48.0, 63.0)]
    for p in placements:
        x1, x2, z1, z2 = rect_of(p)
        if z1 < 2.0 - 1e-9:
            keepout.append({"ref": p["ref"], "rule": "bottom_slot_z<2", "rect": [round(v, 2) for v in rect_of(p)]})
        for hx, hz in holes:
            dx = max(x1 - hx, 0, hx - x2)
            dz = max(z1 - hz, 0, hz - z2)
            d = math.hypot(dx, dz)
            if d < 2.25 + 1.0 - 1e-9:
                keepout.append({"ref": p["ref"], "rule": f"mount_hole({hx},{hz}) r+1 hard", "dist": round(d, 2)})
            elif d < 2.25 + 3.0 - 1e-9:
                warnings.append({"ref": p["ref"], "rule": f"mount_hole({hx},{hz}) r+3 preferred", "dist": round(d, 2)})
        if p["ref"] != "U3" and overlap(rect_of(p), (0, 18, 58, 66)):
            keepout.append({"ref": p["ref"], "rule": "esp32_antenna_keepout"})
        if p["ref"] != "U5" and overlap(rect_of(p), (51.2, 54.8, 58.6, 61.4)):
            keepout.append({"ref": p["ref"], "rule": "mic_acoustic_keepout"})

    ok = coverage_ok and not overflows and not collisions and not keepout
    out = {
        "schema": "cbu-pcb-placement/1.1",
        "date": "2026-12-02",
        "board": {"w_mm": BOARD_W, "h_mm": BOARD_H, "origin": "left-bottom", "units": "mm"},
        "coverage": {"netlist": len(refs), "zone_refs": len(zone_refs), "placed": len(placements),
                     "missing": missing, "extra": extra, "duplicates": dup, "ok": coverage_ok},
        "placements": [dict(p, x_mil=round(p["x"] / 0.0254, 2), z_mil=round(p["z"] / 0.0254, 2)) for p in placements],
        "mic_port": {"x_mm": 53.781, "z_mm": 60.0, "u5_origin_mm": [53.0, 60.0],
                     "port_offset_mm": 0.781, "pcb_hole_d_mm": 0.5,
                     "note": "端口中心 = U5 原点 + 0.781mm（真实封装 GND 环读回）；U5 翻面后需按 EDA 镜像方向复核"},
        "overflows": overflows,
        "collisions": collisions,
        "keepout_violations": keepout,
        "keepout_warnings": warnings,
        "ok": ok,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": ok, "coverage": out["coverage"], "overflows": overflows,
                      "collisions": len(collisions), "keepout": len(keepout),
                      "warnings": len(warnings)}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
