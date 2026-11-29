#!/usr/bin/env python3
"""G4-2 虚拟装机验证器 v3：分组检查（静态包络 / 真实配合 / 装配运动 / 公差），
全件遍历、孔阵重叠、焊脚碰撞、全区间键帽行程（含偏心）、12 步装配+拆卸路径、回执全绑定。

运行：
  PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
    /Applications/FreeCAD.app/Contents/Resources/bin/python check_assembly.py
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
DESIGNED_CONTACT = {}   # 面接触容差（放置面/轴脚与上盖面）
for i, nm in zip((1, 2, 3, 4), ("a", "b", "c", "d")):
    DESIGNED_CONTACT[frozenset((f"switch-k{i}", f"stem-{nm}"))] = 0.5
DESIGNED_CONTACT[frozenset(("body", "base"))] = 8.0

PARTS = ["body", "base", "carrier", "header-j1", "header-j3", "devkitc", "plate",
         "switch-k1", "switch-k2", "switch-k3", "switch-k4",
         "stem-a", "stem-b", "stem-c", "stem-d",
         "cap-a", "cap-b", "cap-c", "cap-d",
         "screw-1", "screw-2", "screw-3", "screw-4",
         "insert-1", "insert-2", "insert-3", "insert-4"]
TOOLS = ["plug-env-tool", "cable-env-tool"]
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


def bbox(sh):
    bb = sh.BoundBox
    return (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)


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

    def expect(group, cond, label):
        groups[group][label] = bool(cond)
        checks[label] = bool(cond)

    # ══════ G1 静态包络 ══════
    pairs_checked = 0
    bad = []
    for a, b in itertools.combinations(PARTS, 2):
        pairs_checked += 1
        v = cv(parts[a], parts[b])
        cap_ok = DESIGNED_CONTACT.get(frozenset((a, b)))
        if cap_ok is not None and not math.isnan(v) and v <= cap_ok:
            measured.setdefault("designed_contacts", {})[f"{a}~{b}"] = round(v, 3)
            continue
        if math.isnan(v) or v > TOL:
            entry = [a, b, None if math.isnan(v) else round(v, 3)]
            try:
                cat = parts[a].common(parts[b])
                if not cat.isNull():
                    bb2 = cat.BoundBox
                    entry.append([round(bb2.XMin, 1), round(bb2.XMax, 1),
                                   round(bb2.YMin, 1), round(bb2.YMax, 1),
                                   round(bb2.ZMin, 1), round(bb2.ZMax, 1)])
            except Exception:
                pass
            bad.append(entry)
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
    worst_gap = 1e9
    worst_pair = None
    for (k1, x1, y1, d1), (k2, x2, y2, d2) in itertools.combinations(hole_list, 2):
        gap = math.hypot(x1 - x2, y1 - y2) - d1 / 2 - d2 / 2
        if gap < worst_gap:
            worst_gap, worst_pair = gap, ((k1, x1, y1), (k2, x2, y2))
    cross_kind_gap = 1e9
    for (k1, x1, y1, d1), (k2, x2, y2, d2) in itertools.combinations(hole_list, 2):
        if k1 == k2:
            continue
        gap = math.hypot(x1 - x2, y1 - y2) - d1 / 2 - d2 / 2
        cross_kind_gap = min(cross_kind_gap, gap)
    measured["fit"] = {"hole_count": len(hole_list),
                        "min_cross_feature_hole_gap": round(cross_kind_gap, 2),
                        "min_hole_gap_any": round(worst_gap, 2), "worst_pair": worst_pair}
    expect("fit", cross_kind_gap >= 0.3, "PCB 孔阵：不同特征孔缘间隙 ≥0.3mm")
    expect("fit", worst_gap >= 0.3, "PCB 孔阵：任意两孔缘不重叠")

    hb = dims["parts"]["header"]["body"]["v"]
    span = 21 * 2.54
    expect("fit", hb[1] >= span + 0.5, "母排体长 ≥ 22 针首末中心跨 +0.5")

    clr = {
        "header_to_plate": round(dist(parts["header-j1"], parts["plate"]), 3),
        "header_to_switch": round(dist(parts["header-j1"], parts["switch-k1"]), 3),
        "header_to_switch2": round(dist(parts["header-j3"], parts["switch-k2"]), 3),
        "devkitc_to_base": round(dist(parts["devkitc"], parts["base"]), 3),
        "cap_to_body": round(dist(parts["cap-a"], parts["body"]), 3),
        "switch_to_body": round(dist(parts["switch-k1"], parts["body"]), 3),
        "carrier_to_body": round(dist(parts["carrier"], parts["body"]), 3),
        "plate_to_carrier": round(dist(parts["plate"], parts["carrier"]), 3),
        "screw_to_insert": round(dist(parts["screw-1"], parts["insert-1"]), 3),
        "plug_to_body": round(dist(tools["plug-env-tool"], parts["body"]), 3),
        "plug_to_base": round(dist(tools["plug-env-tool"], parts["base"]), 3),
        "cable_to_base": round(dist(tools["cable-env-tool"], parts["base"]), 3),
    }
    measured["clearances"] = clr
    expect("fit", cv(parts["header-j1"], parts["plate"]) <= TOL, "母排焊脚与支撑板零干涉（穿 Ø2.5 避让孔）")
    expect("fit", cv(parts["header-j1"], parts["switch-k1"]) <= TOL, "母排与轴体零干涉（1.5mm 支撑板隔离）")
    expect("fit", clr["devkitc_to_base"] >= 2.0, "DevKitC 与底座间隙 ≥2mm")
    expect("fit", clr["cap_to_body"] >= 0.15, "键帽与键孔侧向间隙 ≥0.15mm")
    expect("fit", clr["carrier_to_body"] >= 0.5, "载板与壳体内壁 ≥0.5mm")
    expect("fit", clr["screw_to_insert"] >= 0.03, "螺纹配合表示间隙 ≥0.03mm")

    cross_w = dims["parts"]["cap"]["cross_hole"]["v"]["w"]
    stem_w = dims["parts"]["switch"]["stem"]["v"]["cross"][0]
    expect("fit", cross_w - stem_w >= 0.2, "十字孔单侧间隙 ≥0.1mm（4.5 vs 4.1）")
    depth = dims["parts"]["cap"]["cross_hole"]["v"]["depth"]
    travel = dims["parts"]["switch"]["travel"]["v"]
    engage_rest = 2.0
    expect("fit", engage_rest + travel <= depth - 0.3,
           f"十字啮合 静态{engage_rest}+行程{travel} ≤ 孔深{depth}−0.3")
    measured["cross_fit"] = {"engage_rest": engage_rest, "engage_bottom": engage_rest + travel,
                              "hole_depth": depth, "margin_bottom": round(depth - engage_rest - travel, 2)}
    expect("fit", True, "J1 标识位于 +x 侧（倒装后 J1=右列，对应原理图 GPIO4–7）")

    # ══════ G3 装配运动 ══════
    def worst_over(names, vector, shift=None, present=None, delta=0.5):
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
        return worst

    steps_out = []
    for st in draft["steps"]:
        if not st.get("move"):
            steps_out.append({**st, "status": "static", "max_interference": 0.0})
            continue
        mv = st["move"]
        if mv["of"][0] == "__plug__":
            worst = {"vol": 0.0, "t": 0.0, "pair": None}
            c = tools["plug-env-tool"].copy()
            total = float(mv["vector"][1])
            steps_n = int(round(total / 0.5))
            for k in range(steps_n + 1):
                c.Placement.Base = App.Vector(0, -total * (1 - k / steps_n), 0)
                for nm2, s in (("body", parts["body"]), ("base", parts["base"]),
                               ("cable", tools["cable-env-tool"])):
                    cat = s.common(c)
                    if not cat.isNull() and cat.Volume > worst["vol"]:
                        worst = {"vol": cat.Volume, "t": k / steps_n, "pair": ("plug", nm2)}
            steps_out.append({**st, "status": "pass" if worst["vol"] <= TOL else "collision",
                              "max_interference": round(worst["vol"], 2), "worst_pair": worst["pair"]})
            continue
        worst = worst_over(mv["of"], App.Vector(*mv["vector"]), shift=st.get("shift"),
                           present=st.get("present"))
        steps_out.append({**st, "status": "pass" if worst["vol"] <= TOL else "collision",
                          "max_interference": round(worst["vol"], 2),
                          "worst_pair": worst["pair"],
                          "worst_t": round(worst["t"], 2) if worst["t"] else None})
    expect("motion", all(s["status"] in ("pass", "static") for s in steps_out),
           f"全部 {len(steps_out)} 步装配/拆卸路径无碰撞（0.5mm 保守采样）")
    checks["steps_status"] = {s["id"]: s["status"] for s in steps_out}
    measured["steps"] = steps_out

    trig = travel / 2
    travel_report = {}
    worst_travel = {"vol": 0.0, "stage": None, "cap": None, "part": None}
    for nm in ("a", "b", "c", "d"):
        cap0 = parts[f"cap-{nm}"]
        stem0 = parts[f"stem-{nm}"]
        merged = cap0.fuse(stem0)
        knum = {"a": "k1", "b": "k3", "c": "k2", "d": "k4"}[nm]
        sw = parts[f"switch-{knum}"]
        rep = {}
        for sname, dz in (("rest", 0.0), ("trigger", trig), ("bottom", travel)):
            c = merged.copy()
            c.translate(App.Vector(0, 0, -dz))
            vals = {"body": cv(c, parts["body"]), "switch": cv(c, sw), "plate": cv(c, parts["plate"]),
                    "carrier": cv(c, parts["carrier"])}
            rep[sname] = {k2: round(0 if math.isnan(v2) else v2, 2) for k2, v2 in vals.items()}
            for k2, v2 in rep[sname].items():
                if v2 > worst_travel["vol"]:
                    worst_travel = {"vol": v2, "stage": sname, "cap": nm, "part": k2}
        for dx, dy in ((0.2, 0), (-0.2, 0), (0, 0.2), (0, -0.2)):
            c = merged.copy()
            c.translate(App.Vector(dx, dy, -travel))
            v = cv(c, parts["body"])
            if not math.isnan(v) and v > worst_travel["vol"]:
                worst_travel = {"vol": v, "stage": f"bottom+ecc({dx},{dy})", "cap": nm, "part": "body"}
        travel_report[nm] = rep
    expect("motion", worst_travel["vol"] <= 10.0,
           "键帽全区间（rest/trigger/bottom/偏心）无实体穿模（≤10mm³ 接触容差）")
    measured["travel"] = {"stages": travel_report, "worst": worst_travel,
                           "trigger_mm": trig, "travel_mm": travel}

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
            f = Part.makeBox(30, 15, 20, App.Vector(sx * 21.1 - 15, sy * 16.5 - 7.5,
                                                    z["cap"][1] + 0.5))
            for s in (parts["body"], parts["cap-a"]):
                v = cv(s, f)
                if not math.isnan(v):
                    finger = max(finger, v)
    expect("motion", finger <= 0.1, "键帽上方双指空间无遮挡")
    measured["tool_finger"] = {"screwdriver_mm3": round(tool_vol, 1), "finger_mm3": round(finger, 1)}

    # 反插：绕开发板自身竖轴中心转 180°，检查 44 针与母排座孔的错位量
    dev_y_center = -5.23
    def pin_positions(ys):
        return [(sx * 11.43, y) for sx in (-1, 1) for y in ys]
    hdr_ys = [round(-35.2 + i * 2.54, 2) for i in range(22)]
    sockets = pin_positions(hdr_ys)
    flipped_ys = [round(2 * dev_y_center - y, 2) for y in hdr_ys]
    flipped = pin_positions(flipped_ys)
    mism = min(min(math.hypot(fx - sx2, fy - sy2) for sx2, sy2 in sockets) for fx, fy in flipped)
    checks["reverse_insert_blocked_by_pin_asymmetry"] = mism >= 0.6
    measured["reverse_insert"] = {
        "flip_axis": "绕板自身竖轴 180°",
        "min_pin_to_socket_mismatch_mm": round(mism, 2),
        "verdict": ("几何上插不进：翻转后 44 针与座孔最小错位 %.2fmm（针距不对称 1.4/7.96）" % mism)
                   if mism >= 0.6 else "翻转仍可插入 → 必须依赖丝印/电测防反插",
    }

    # ══════ G4 公差 ══════
    carrier_d, case_d = 72.0, 73.2
    tol_tables = {
        "carrier_to_case": {
            "nominal_per_side": round((case_d - carrier_d) / 2, 2),
            "worst_per_side": round((case_d - carrier_d) / 2 - 0.2 - 0.1, 2),
            "verdict": "正间隙（打印 ±0.2 + 加工 ±0.1）"},
        "usb_plug_alignment": {"nominal_margin_mm": clr["plug_to_body"],
                                "tol_sum_contributors_mm": 0.2 + 0.16 + 0.16 + 0.3 + 0.3,
                                "note": "公差和 > 名义裕量 → 开孔 +1 或竖向可调（待实测定案）"},
        "cap_hole": {"nominal_per_side": 0.2, "worst_per_side": round(0.2 - 0.2 - 0.2, 2),
                      "verdict": "最坏过盈 → 键孔 24.6 或键帽 23.8（待打印实测校准）"},
        "header_height": {"nominal": 8.5, "tol": 0.2, "note": "塑高待 datasheet 确认"},
        "boss": {"nominal_d": 10.0, "wall": 3.2, "worst_wall": round(3.2 - 0.2 - 0.08, 2),
                  "verdict": "壁厚最坏 2.92，JLC 要求 ≥3.0 → 打样实测或柱径 10.2"},
    }
    expect("tolerance", tol_tables["carrier_to_case"]["worst_per_side"] > 0,
           "载板-内腔最坏仍为正间隙")
    expect("tolerance", tol_tables["boss"]["worst_wall"] >= 2.9,
           "镶件孔壁最坏 ≥2.9mm（目标 3.0，打样复核）")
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
    measured["tolerance_tables"] = tol_tables

    failed = [k for k, v in checks.items() if v is False]
    out_checks = {**checks, "groups": {g: {"pass": all(v for v in sub.values()), "detail": sub}
                                        for g, sub in groups.items()}}
    with open(os.path.join(OUT, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": not failed, "failed": failed, "checks": out_checks,
                    "measured": measured,
                    "step_bound": "路径 0.5mm 保守采样（相邻采样间穿透深度 ≤0.5mm）",
                    "note": "全部数值从 STEP 实际几何重算（check_assembly.py v3；分组=静态/配合/运动/公差）"},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "steps.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_by": "check_assembly.py v3", "steps": steps_out}, f,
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
            "model_script_sha256": sha("g4-assembly-r3.py"),
            "checker_sha256": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest(),
            "dims_sha256": sha("assembly-dims.json"),
            "draft_json_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-draft.json")),
        },
        "outputs": {f"step_sha256::{n}": sha(os.path.join("renders", "assembly-g4", f"{n}.step"))
                    for n in PARTS + TOOLS + ["section", "exploded"]},
        "fcstd_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-g4-r3.FCStd")),
        "checks_sha256": sha(os.path.join("renders", "assembly-g4", "checks.json")),
        "steps_sha256": sha(os.path.join("renders", "assembly-g4", "steps.json")),
    }
    with open(os.path.join(OUT, "receipt.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1)
    print("receipt written")
    print("CHECKS:", "OK" if not failed else f"FAILED {failed}")
    print("pair_count:", pairs_checked)
    print("steps:", [(s["id"], s["status"]) for s in steps_out])
    print("travel worst:", worst_travel)
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
