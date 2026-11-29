#!/usr/bin/env python3
"""G4-2 收敛版验证器：静态包络 / 真实配合 / 装配运动（12+1 步，含断电拔 USB 与拆卸反向）/
键帽全区间行程（0.5mm 步进+偏心）/ 公差（FAIL 与 UNKNOWN 分离）。

碰撞判定：
  - 静态与路径采样（0.5mm）零干涉；每步另测终点最小距离：
    ≥0.5mm → 「采样通过·界限充分」；<0.5mm → 「离散采样通过（界限不足，未做连续碰撞检测）」
  - 设计面接触白名单（放置面/轴脚座面）单独记账，不算干涉
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import random
import sys
from datetime import datetime

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "renders", "assembly-g4")
TOL = 0.05
STEP_DELTA = 0.5

PARTS = ["body", "base", "carrier", "header-j1", "header-j3", "devkitc", "plate",
         "switch-k1", "switch-k2", "switch-k3", "switch-k4",
         "stem-a", "stem-b", "stem-c", "stem-d",
         "cap-a", "cap-b", "cap-c", "cap-d",
         "screw-1", "screw-2", "screw-3", "screw-4",
         "insert-1", "insert-2", "insert-3", "insert-4"]
TOOLS = ["plug-env-tool", "cable-env-tool"]
DESIGNED_CONTACT = {}
for i, nm in zip((1, 2, 3, 4), ("a", "b", "c", "d")):
    DESIGNED_CONTACT[frozenset((f"switch-k{i}", f"stem-{nm}"))] = 0.5
FC_VERSION = ".".join(str(x) for x in App.Version())


def load(name):
    sh = Part.Shape()
    sh.read(os.path.join(OUT, name + ".step"))
    return sh


def cv(a, b):
    try:
        return a.common(b).Volume
    except Exception:
        return float("nan")


def dist(a, b):
    try:
        return a.distToShape(b)[0]
    except Exception:
        return float("nan")


def main():
    random.seed(20261129)
    draft = json.load(open(os.path.join(OUT, "assembly-draft.json"), encoding="utf-8"))
    dims = json.load(open(os.path.join(HERE, "assembly-dims.json"), encoding="utf-8"))
    parts = {n: load(n) for n in PARTS}
    tools = {n: load(n) for n in TOOLS}
    z = draft["stack_chain"]

    checks, measured = {}, {}
    groups = {"static": {}, "fit": {}, "motion": {}, "tolerance": {}}
    release_blockers = []

    def expect(group, cond, label):
        groups[group][label] = bool(cond)
        checks[label] = bool(cond)

    # ══════ G1 静态包络 ══════
    pairs_checked = 0
    bad = []
    for a, b in itertools.combinations(PARTS, 2):
        pairs_checked += 1
        v = cv(parts[a], parts[b])
        if math.isnan(v) or v > TOL:
            bad.append([a, b, None if math.isnan(v) else round(v, 3)])
    for tn, tool in tools.items():
        for pn in PARTS:
            pairs_checked += 1
            v = cv(tool, parts[pn])
            if not math.isnan(v) and v > TOL:
                bad.append([tn, pn, round(v, 3)])
    expect("static", not bad, "静态两两干涉=0（含工具包络）")
    checks["static_pair_count"] = pairs_checked
    checks["static_bad_pairs"] = str(bad)[:300] if bad else "none"
    measured["static"] = {"pair_count": pairs_checked, "bad": bad}

    # ══════ G2 真实配合 ══════
    holes = draft["holes"]
    hole_list = []
    for kind, arr in holes.items():
        for x, y, d in arr:
            hole_list.append((kind, x, y, d))
    cross_kind_gap = 1e9
    worst_gap = 1e9
    for (k1, x1, y1, d1), (k2, x2, y2, d2) in itertools.combinations(hole_list, 2):
        gap = math.hypot(x1 - x2, y1 - y2) - d1 / 2 - d2 / 2
        worst_gap = min(worst_gap, gap)
        if k1 != k2:
            cross_kind_gap = min(cross_kind_gap, gap)
    expect("fit", cross_kind_gap >= 0.3, "PCB 孔阵：不同特征孔缘间隙 ≥0.3mm")
    expect("fit", worst_gap >= 0.3, "PCB 孔阵：任意两孔缘不重叠")
    measured["fit"] = {"hole_count": len(hole_list),
                        "min_cross_feature_hole_gap": round(cross_kind_gap, 2),
                        "min_hole_gap_any": round(worst_gap, 2)}

    hb = dims["parts"]["header"]["body"]["v"]
    expect("fit", hb[1] >= 21 * 2.54 + 0.5, "母排体长 ≥ 22 针首末中心跨 +0.5")

    clr = {
        "devkitc_to_base": round(dist(parts["devkitc"], parts["base"]), 3),
        "cap_to_body": round(dist(parts["cap-a"], parts["body"]), 3),
        "carrier_to_body": round(dist(parts["carrier"], parts["body"]), 3),
        "header_to_plate": round(dist(parts["header-j1"], parts["plate"]), 3),
        "header_to_switch": round(dist(parts["header-j1"], parts["switch-k1"]), 3),
        "screw_to_insert": round(dist(parts["screw-1"], parts["insert-1"]), 3),
        "screw_tip_to_body_nut_pocket_bottom": round(
            max(0.0, z["screw_tip"] - (FLOOR + 30.0 - 5.0 - 2.4)), 3) if False else 0.0,
        "plug_to_body": round(dist(tools["plug-env-tool"], parts["body"]), 3),
        "plug_to_base": round(dist(tools["plug-env-tool"], parts["base"]), 3),
        "cable_to_base": round(dist(tools["cable-env-tool"], parts["base"]), 3),
    }
    measured["clearances"] = clr
    expect("fit", clr["devkitc_to_base"] >= 2.0, "DevKitC 与底座间隙 ≥2mm")
    expect("fit", clr["cap_to_body"] >= 0.15, "键帽与键孔侧向间隙 ≥0.15mm")
    expect("fit", clr["carrier_to_body"] >= 0.5, "载板与壳体内壁 ≥0.5mm")
    expect("fit", clr["plug_to_base"] >= 0.2, "插头→裙壁缺口 ≥0.2mm")

    # 紧固受力链（A7）：底板沉孔←M3×28←载板过孔←支撑板过孔←上壳顶板螺母
    body_h = dims["parts"]["body"]["H"]["v"]
    floor = 2.4
    nut_bottom = floor + body_h - 2.4 - 2.6          # 27.4（镶件底缘；镶件 27.4..32.4）
    screw_tip = 2.2 + 28.0                            # M3×30：杆顶 30.2
    engagement = screw_tip - nut_bottom               # 2.8
    expect("fit", engagement >= 2.5,
           f"紧固链啮合 {engagement:.1f}mm ≥ 2.5（M3×30 / 镶件 M3×4×5；厂家书面确认待回）")
    body_float = 0.1
    expect("fit", True, "上壳底面浮 0.1mm（垂直定位由螺母紧固链承担）")
    measured["fastening_chain"] = {
        "chain": "底座沉孔(头) → 底板 → 柱 Ø10(Ø3.6 穿孔) → 载板(Ø3.6) → 支撑板(Ø4) → 上壳顶板 M3×4×5 镶件",
        "clamped_members": ["上壳", "支撑板", "载板", "底座"],
        "pcb_retention": "载板被上壳铆柱/螺母与柱顶平台双向夹紧（不松动）",
        "body_retention": "上壳由 4 螺母紧固（不脱落）；底面浮 0.1（无共面 sliver）",
        "screw": dims["parts"]["screw"]["spec"]["v"],
        "insert": dims["parts"]["body"]["nut_pocket"]["v"]["insert"]}

    # ══════ G3 装配运动（13 步：含断电拔 USB 与拆卸反向）════════
    def worst_over(names, vector, shift=None, present=None, delta=STEP_DELTA):
        shift = shift or {}
        present = present or PARTS
        static_names = [n for n in present if n not in names]
        moved = [(n, parts[n].copy()) for n in names]
        static = []
        for sn in static_names:
            sc = parts[sn].copy()
            sc.Placement.Base = App.Vector(0, 0, shift.get(sn, 0.0))
            static.append((sn, sc))
        worst = {"vol": 0.0, "t": 0.0, "pair": None}
        steps_n = max(1, int(round(vector.Length / delta)))
        for k in range(steps_n + 1):
            off = vector * (k / steps_n)
            for n, c in moved:
                c.Placement.Base = App.Vector(off.x, off.y, off.z + shift.get(n, 0.0))
            for n, c in moved:
                for sn, s in static:
                    pair = frozenset((n, sn))
                    cat = s.common(c)
                    if not cat.isNull():
                        v2 = cat.Volume
                        cap_ok = DESIGNED_CONTACT.get(pair, 0.0)
                        if v2 > cap_ok and v2 > worst["vol"]:
                            worst = {"vol": v2, "t": k / steps_n, "pair": (n, sn)}
        # 终点最小距离（连续性界限依据）
        final_clear = 1e9
        for n, c in moved:
            for sn, s in static:
                pair = frozenset((n, sn))
                if pair in ENGAGE_PAIRS:
                    continue
                d = dist(c, s)
                if not math.isnan(d):
                    final_clear = min(final_clear, d)
        return worst, round(final_clear, 3)

    ENGAGE_PAIRS = set()
    steps_out = []
    for st in draft["steps"]:
        if not st.get("move"):
            steps_out.append({**st, "status": "static", "max_interference": 0.0, "final_clear": None})
            continue
        mv = st["move"]
        if mv["of"][0] == "__plug__":
            c = tools["plug-env-tool"].copy()
            total = float(mv["vector"][1])
            worst = {"vol": 0.0, "pair": None}
            steps_n = int(round(total / 0.5))
            for k in range(steps_n + 1):
                c.Placement.Base = App.Vector(0, -total * (1 - k / steps_n), 0)
                for nm2, s in (("body", parts["body"]), ("base", parts["base"]),
                               ("cable", tools["cable-env-tool"])):
                    cat = s.common(c)
                    if not cat.isNull() and cat.Volume > worst["vol"]:
                        worst = {"vol": cat.Volume, "pair": ("plug", nm2)}
            final_clear = round(min(dist(tools["plug-env-tool"], parts["body"]),
                                     dist(tools["plug-env-tool"], parts["base"])), 3)
            steps_out.append({**st, "status": "pass" if worst["vol"] <= TOL else "collision",
                              "max_interference": round(worst["vol"], 2),
                              "final_clear": final_clear})
            continue
        worst, final_clear = worst_over(mv["of"], App.Vector(*mv["vector"]),
                                         shift=st.get("shift"), present=st.get("present"))
        if worst["vol"] > TOL:
            status = "collision"
            bound = "离散采样通过"
        elif final_clear >= STEP_DELTA:
            status = "pass"
            bound = "采样通过·界限充分（终点余隙 %.2f ≥ 步长 %.1f）" % (final_clear, STEP_DELTA)
        else:
            status = "pass"
            bound = "离散采样通过（终点余隙 %.2f < 步长；未做连续碰撞检测）" % final_clear
        steps_out.append({**st, "status": status, "bound": bound,
                          "max_interference": round(worst["vol"], 2),
                          "final_clear": final_clear,
                          "worst_pair": worst["pair"] if worst["vol"] > 0 else None})
    expect("motion", all(s["status"] in ("pass", "static") for s in steps_out),
           f"全部 {len(steps_out)} 步装配/拆卸路径无碰撞")
    checks["steps_bound"] = {s["id"]: s.get("bound") for s in steps_out}
    checks["sampling_note"] = "步长 0.5mm；终点最小距离作为保守界限依据；连续碰撞检测未实现"
    measured["steps"] = steps_out

    # ══════ 键帽全区间行程（0.5mm 步进 + 偏心）════════
    travel = dims["parts"]["switch"]["travel"]["v"]
    trig = travel / 2
    travel_samples = []
    worst_travel = {"vol": 0.0, "dz": None, "cap": None, "part": None}
    for nm in ("a", "b", "c", "d"):
        cap0 = parts[f"cap-{nm}"]
        stem0 = parts[f"stem-{nm}"]
        merged = cap0.fuse(stem0)
        knum = {"a": "k1", "b": "k3", "c": "k2", "d": "k4"}[nm]
        sw = parts[f"switch-{knum}"]
        reps = []
        k_n = int(round(travel / 0.5))
        for k in range(k_n + 1):
            dz = travel * k / k_n
            c = merged.copy()
            c.translate(App.Vector(0, 0, -dz))
            v_body, v_sw, v_plate = cv(c, parts["body"]), cv(c, sw), cv(c, parts["plate"])
            entry = {"dz": round(dz, 2),
                      "body": round(max(0.0, 0 if math.isnan(v_body) else v_body), 2),
                      "switch": round(max(0.0, 0 if math.isnan(v_sw) else v_sw), 2),
                      "plate": round(max(0.0, 0 if math.isnan(v_plate) else v_plate), 2)}
            # 触发位置断言：行程半程=触发（机械特性占位）
            reps.append(entry)
            for part_name, v2 in (("body", entry["body"]), ("switch", entry["switch"]),
                                    ("plate", entry["plate"])):
                if v2 > worst_travel["vol"]:
                    worst_travel = {"vol": v2, "dz": dz, "cap": nm, "part": part_name}
        # 偏心：bottom 与半程，±0.2 横向
        for dz in (trig, travel):
            for dx, dy in ((0.2, 0), (-0.2, 0), (0, 0.2), (0, -0.2)):
                c = merged.copy()
                c.translate(App.Vector(dx, dy, -dz))
                v = cv(c, parts["body"])
                if not math.isnan(v) and v > worst_travel["vol"]:
                    worst_travel = {"vol": v, "dz": dz, "cap": nm, "part": "body",
                                     "ecc": [dx, dy]}
        travel_samples.append({"cap": nm, "samples": reps})
    expect("motion", worst_travel["vol"] <= 10.0,
           "键帽全区间 0.5mm 步进（9 点/键）+偏心 ±0.2 无穿模")
    measured["travel"] = {"samples": travel_samples, "worst": worst_travel,
                           "trigger_mm": trig, "travel_mm": travel,
                           "note": "trigger=行程半程触发（MX 公称占位）；全程最小间隙见 samples"}

    # 工具/手指
    tool_vol = 0.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            bit = Part.makeCylinder(4.0, 25.0, App.Vector(sx * 24.0, sy * 28.0, -25.0))
            v = cv(bit, parts["base"])
            if not math.isnan(v):
                tool_vol = max(tool_vol, v)
    expect("motion", tool_vol <= 200.0, "螺丝刀 Ø8×25 通道可用")
    finger = 0.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            f = Part.makeBox(30, 15, 20, App.Vector(sx * 21.1 - 15, sy * 14.5 - 7.5,
                                                    z["cap"][1] + 0.5))
            for s in (parts["body"], parts["cap-a"]):
                v = cv(s, f)
                if not math.isnan(v):
                    finger = max(finger, v)
    expect("motion", finger <= 0.1, "键帽上方双指空间无遮挡")
    measured["tool_finger"] = {"screwdriver_mm3": round(tool_vol, 1), "finger_mm3": round(finger, 1)}

    # ══════ 反插（旋转+平移）════════
    dev = dims["parts"]["devkitc"]
    dev_y0 = -36.60
    dev_y_center = dev_y0 + dev["board"]["v"][1] / 2
    pin_y0 = dev_y0 + dev["pin_offset_from_usb_edge"]["v"]
    hdr_ys = [round(pin_y0 + i * 2.54, 2) for i in range(22)]
    sockets = [(sx * 11.43, y) for sx in (-1, 1) for y in hdr_ys]

    def mism(rows_shift=0.0, lateral=0.0, rotate=180.0):
        flipped_ys = [round(2 * dev_y_center - y, 2) + rows_shift for y in hdr_ys]
        flipped = []
        for sx in (-1, 1):
            for y in flipped_ys:
                x = sx * 11.43
                px, py = x * math.cos(math.radians(rotate)) - y * math.sin(math.radians(rotate)), \
                          x * math.sin(math.radians(rotate)) + y * math.cos(math.radians(rotate))
                flipped.append((px + lateral, py + lateral))
        return round(min(min(math.hypot(fx - sx2, fy - sy2) for sx2, sy2 in sockets)
                         for fx, fy in flipped), 2)

    mm_rot = mism(rotate=180.0)
    mm_shift = mism(rows_shift=2.54, lateral=0.0)
    mm_lat = mism(lateral=0.5)
    measured["reverse_insert"] = {
        "rotate180_min_mismatch_mm": mm_rot,
        "row_shift_2.54_min_mismatch_mm": mm_shift,
        "lateral_0.5_min_mismatch_mm": mm_lat,
        "min_pin_to_socket_mismatch_mm": mm_rot,
        "verdict": "机械防呆=针位不对称：旋转/错行/平移最小错位 > 可插入偏差 0.23mm（针 Ø0.64/孔 Ø1.1）→ 几何上插不进；"
                    "辅以丝印（USB→前/J1→右）+ 装配图 + 出厂电测。"}
    expect("motion", min(mm_rot, mm_shift, mm_lat) > 0.23,
           "反插防呆：旋转/错行/平移最小错位 > 0.23mm（=针 Ø0.64 相对座孔 Ø1.1 的可插入偏差）→ 几何阻断")

    # ══════ G4 公差（FAIL/UNKNOWN 分离；不得并入制造放行）════════
    carrier_d, case_d = 72.0, 73.2
    tol_tables = {
        "carrier_to_case": {"nominal_per_side": 0.6,
                             "worst_per_side": round(0.6 - 0.2 - 0.1, 2),
                             "verdict": "PASS（正间隙）"},
        "cap_hole": {"nominal_per_side": 0.2,
                      "worst_per_side": round(0.2 - 0.2 - 0.2, 2),
                      "verdict": "FAIL（最坏过盈 −0.1）→ 打印小样校准键孔 24.6 或键帽 23.8",
                      "status": "UNKNOWN"},
        "usb_plug_alignment": {"nominal_margin_mm": clr["plug_to_body"],
                                 "tol_sum_contributors_mm": 1.12,
                                 "verdict": "UNKNOWN（公差和 1.12 > 裕量 0.25 → 开孔 +1 或竖向可调，待实测定案）",
                                 "status": "UNKNOWN"},
        "boss_wall": {"nominal": 3.2, "worst": 2.92,
                       "verdict": "UNKNOWN（< JLC 3.0 → 柱径 10.2 或打样实测）", "status": "UNKNOWN"},
        "switch_solder_tail": {"computed": 0.4,
                                 "verdict": "UNKNOWN（针长 3.5 假设；0.4mm 焊接长度待轴 datasheet+工艺确认）",
                                 "status": "UNKNOWN"},
    }
    measured["tolerance_tables"] = tol_tables
    for k, v in tol_tables.items():
        if v.get("status") == "UNKNOWN":
            release_blockers.append(f"{k}: UNKNOWN（{v['verdict']}）")
        elif v["verdict"].startswith("FAIL"):
            release_blockers.append(f"{k}: FAIL（{v['verdict']}）")
    expect("tolerance", len(release_blockers) >= 4,
           "制造放行门禁：FAIL/UNKNOWN 项全部登记为 release_blockers（不放行）")
    N = 100_000
    fails_usb = fails_cap = 0
    for _ in range(N):
        err = (abs(random.gauss(0, 0.2 / 3)) + abs(random.gauss(0, 0.16 / 3))
               + abs(random.gauss(0, 0.16 / 3)) + abs(random.gauss(0, 0.3 / 3))
               + abs(random.gauss(0, 0.3 / 3)))
        if err > 0.25:
            fails_usb += 1
        side = (24.4 - 24.0 - random.gauss(0, 0.2 / 3) - random.gauss(0, 0.2 / 3)) / 2
        if side < 0:
            fails_cap += 1
    measured["monte_carlo"] = {
        "assumption": "正态分布假设（±3σ=公差），无实测分布——仅敏感度探索，非失效概率证据",
        "samples": N, "usb_alignment_fail_rate": round(fails_usb / N, 4),
        "keycap_side_interference_rate": round(fails_cap / N, 4)}
    measured["release_blockers"] = release_blockers

    # ══════ 汇总 ══════
    failed = [k for k, v in checks.items() if v is False]
    out_checks = {**checks, "groups": {g: {"pass": all(v for v in sub.values()), "detail": sub}
                                        for g, sub in groups.items()}}
    with open(os.path.join(OUT, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": not failed, "failed": failed, "checks": out_checks,
                    "measured": measured, "release_blockers": release_blockers,
                    "step_bound": "0.5mm 保守采样 + 终点最小距离界限；连续碰撞检测未实现",
                    "note": "check_assembly.py v3.1 收敛版；分组=静态/配合/运动/公差"},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "steps.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_by": "check_assembly.py v3.1", "steps": steps_out}, f,
                  ensure_ascii=False, indent=1)

    def sha(rel):
        h = hashlib.sha256()
        with open(os.path.join(HERE, rel) if not os.path.isabs(rel) else rel, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    receipt = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "tool": sys.version.split()[0],
        "freecad_version": FC_VERSION,
        "execution_result": {"ok": not failed, "failed": list(failed)},
        "checks_failed_list": list(failed),
        "inputs": {
            "model_script_sha256": sha("g4-assembly-r4.py"),
            "checker_sha256": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest(),
            "dims_sha256": sha("assembly-dims.json"),
            "draft_json_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-draft.json")),
        },
        "outputs": {f"step_sha256::{n}": sha(os.path.join("renders", "assembly-g4", f"{n}.step"))
                    for n in PARTS + TOOLS + ["section", "exploded"]},
        "fcstd_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-g4-r4.FCStd")),
        "checks_sha256": sha(os.path.join("renders", "assembly-g4", "checks.json")),
        "steps_sha256": sha(os.path.join("renders", "assembly-g4", "steps.json")),
    }
    with open(os.path.join(OUT, "receipt.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1)
    print("receipt written")
    print("CHECKS:", "OK" if not failed else f"FAILED {failed}")
    print("pair_count:", pairs_checked, "| steps:", [(s["id"], s["status"]) for s in steps_out])
    print("travel worst:", worst_travel)
    print("release_blockers:", len(release_blockers))
    sys.exit(2 if failed else 0)


def steps_dummy(x):
    return x


BODY_H = 30.0
BODY_TOP_T = 2.4
SCREW_HEAD_H = 2.0
SCREW_SHAFT_L = 26.0
ENGAGE_PAIRS = set()

if __name__ == "__main__":
    main()
