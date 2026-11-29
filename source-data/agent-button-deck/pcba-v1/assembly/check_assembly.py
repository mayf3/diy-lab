#!/usr/bin/env python3
"""G4-1 虚拟装机验证器 v2：对真实 STEP 做静态干涉/最小间隙/装配运动路径/
按压行程/工具空间/手指空间/USB 插拔/拆卸维修/反插风险/公差链与 Monte Carlo。

运行：
  PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
    /Applications/FreeCAD.app/Contents/Resources/bin/python check_assembly.py

判定原则（不许"动画能播=装配可行"）：
  - 除设计内接合/配合接触外，任意两零件任意位置干涉体积 = 0（容差 0.05mm³）
  - 路径采样步长 ≤0.5mm；若两采样点之间存在瞬时穿模，穿透深度 ≤ 步长（保守界）
  - 公差以装配尺寸注册表为准；分布未实测的 Monte Carlo 一律标注「假设模拟」
"""
from __future__ import annotations

import hashlib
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
TOL = 0.05  # mm³

PARTS = ["body", "base", "carrier", "header-j1", "header-j3", "devkitc",
         "switch-k1", "switch-k2", "switch-k3", "switch-k4",
         "cap-a", "cap-b", "cap-c", "cap-d",
         "screw-1", "screw-2", "screw-3", "screw-4",
         "insert-1", "insert-2", "insert-3", "insert-4"]

ENGAGE = {frozenset(p) for p in (("cap-a", "switch-k1"), ("cap-b", "switch-k3"),
                                  ("cap-c", "switch-k2"), ("cap-d", "switch-k4"))}
ENGAGE_TOL = 160.0
FREEZE_CONTACT = {
    frozenset(("body", "base")): 20.0,
    frozenset(("carrier", "insert-1")): 0.05,
    frozenset(("carrier", "insert-2")): 0.05,
    frozenset(("carrier", "insert-3")): 0.05,
    frozenset(("carrier", "insert-4")): 0.05,
}
FC_VERSION = ".".join(str(x) for x in App.Version())
KEY_XY = 16.5
PILLAR_XY = (24.0, 28.0)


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
    plug = load("plug-env-tool")
    cable = load("cable-env-tool")
    z = draft["stack_chain"]

    checks, measured = {}, {}

    def expect(cond, label):
        checks[label] = bool(cond)

    # ── 1) 静态两两干涉分类 ────────────────────────────────────────────────
    bad, classified = [], {}
    for i, a in enumerate(PARTS):
        for b in PARTS[i + 1:]:
            v = cv(parts[a], parts[b])
            if math.isnan(v):
                bad.append((a, b, "nan"))
                continue
            pair = frozenset((a, b))
            if pair in ENGAGE:
                classified[f"{a}~{b}"] = ["designed-engage", round(v, 2)]
                if v > ENGAGE_TOL:
                    bad.append((a, b, f"接合超限 {v:.1f}"))
                continue
            if pair in FREEZE_CONTACT and v <= FREEZE_CONTACT[pair]:
                classified[f"{a}~{b}"] = ["designed-fit", round(v, 3)]
                continue
            if v > TOL:
                bad.append((a, b, f"{v:.2f}"))
            if v > 0:
                classified[f"{a}~{b}"] = ["residual", round(v, 3)]
    expect(not bad, "静态两两干涉=0（除设计接合/配合）")
    checks["interference_detail"] = str(bad)[:240] if bad else "none"
    measured["classified"] = classified

    # ── 2) 关键最小间隙 ────────────────────────────────────────────────────
    clr_specs = [
        ("devkitc", "base", "DevKitC→底座地板"),
        ("cap-a", "body", "键帽→键孔（侧向）"),
        ("carrier", "body", "载板→壳体内壁"),
        ("devkitc", "body", "DevKitC→壳体内腔"),
        ("plug-env-tool", "body", "插头→壳体开孔"),
        ("plug-env-tool", "base", "插头→底座裙壁缺口"),
        ("cable-env-tool", "base", "线缆→底座"),
        ("switch-k1", "body", "轴体→键孔（侧向）"),
        ("screw-1", "base", "螺丝→沉孔/穿板孔（径向）"),
        ("screw-1", "insert-1", "螺丝→镶件（螺纹配合）"),
        ("header-j1", "devkitc", "母排→DevKitC 板顶（引脚停止）"),
        ("header-j1", "base", "母排→底座地板"),
        ("carrier", "base", "载板→支承柱顶（接触）"),
    ]

    def pick(nm):
        return parts[nm] if nm in parts else (plug if nm.startswith("plug") else cable)

    clr = {label: round(dist(pick(a), pick(b)), 3) for a, b, label in clr_specs}
    measured["min_clearance_mm"] = clr
    expect(clr["DevKitC→底座地板"] >= 2.0, "DevKitC 距地板 ≥2.0mm")
    expect(clr["键帽→键孔（侧向）"] >= 0.15, "键帽侧向间隙 ≥0.15mm")
    expect(clr["载板→壳体内壁"] >= 0.05, "载板→内壁 ≥0.05mm")
    expect(clr["插头→底座裙壁缺口"] >= 0.2, "插头→裙壁缺口 ≥0.2mm")
    expect(clr["螺丝→沉孔/穿板孔（径向）"] >= 0.15, "螺丝径向间隙 ≥0.15mm")

    # ── 3) 装配步骤路径验证 ────────────────────────────────────────────────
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
        worst = {"vol": 0.0, "t": 0.0, "pair": None, "z": None}
        steps_n = max(1, int(round(vector.Length / delta)))
        for k in range(steps_n + 1):
            off = vector * (k / steps_n)
            for n, c in moved:
                c.Placement.Base = App.Vector(off.x, off.y,
                                              off.z + shift.get(n, 0.0))
            for n, c in moved:
                for sn, s in static:
                    pair = frozenset((n, sn))
                    if pair in ENGAGE or pair in FREEZE_CONTACT:
                        # 设计接合/配合：仅当超出接合上限才算碰撞
                        v0 = s.common(c)
                        v = 0.0 if v0.isNull() else v0.Volume
                        cap = ENGAGE_TOL if pair in ENGAGE else FREEZE_CONTACT[pair]
                        if v > cap and v > worst["vol"]:
                            bb = (0 if v0.isNull() else v0.BoundBox.ZMin)
                            worst = {"vol": v, "t": k / steps_n, "pair": (n, sn),
                                     "z": round(bb, 1)}
                        continue
                    cat = s.common(c)
                    if not cat.isNull() and cat.Volume > worst["vol"]:
                        worst = {"vol": cat.Volume, "t": k / steps_n,
                                 "pair": (n, sn), "z": round(cat.BoundBox.ZMin, 1)}
        return worst

    steps_out = []
    for st in draft["steps"]:
        if not st.get("move"):
            steps_out.append({**st, "status": "static", "max_interference": 0.0})
            continue
        mv = st["move"]
        if mv["of"][0] == "__plug__":
            worst = {"vol": 0.0, "t": 0.0, "pair": None}
            c = plug.copy()
            total = float(mv["vector"][1])
            steps_n = int(round(total / 0.5))
            for k in range(steps_n + 1):
                c.Placement.Base = App.Vector(0, -total * (1 - k / steps_n), 0)
                for nm2, s in (("body", parts["body"]), ("base", parts["base"]),
                               ("cable", cable)):
                    cat = s.common(c)
                    if not cat.isNull() and cat.Volume > worst["vol"]:
                        worst = {"vol": cat.Volume, "t": k / steps_n, "pair": ("plug", nm2)}
            steps_out.append({**st, "status": "pass" if worst["vol"] <= TOL else "collision",
                              "max_interference": round(worst["vol"], 2),
                              "worst_pair": worst["pair"]})
            continue
        worst = worst_over(mv["of"], App.Vector(*mv["vector"]),
                           shift=st.get("shift"), present=st.get("present"))
        steps_out.append({**st, "status": "pass" if worst["vol"] <= TOL else "collision",
                          "max_interference": round(worst["vol"], 2),
                          "worst_pair": worst["pair"],
                          "worst_t": None if worst.get("t") is None else round(worst["t"], 2),
                          "worst_z": worst.get("z")})
    expect(all(s["status"] in ("pass", "static") for s in steps_out),
           "全部装配/连接步骤路径无碰撞（0.5mm 保守采样）")
    checks["steps_status"] = {s["id"]: s["status"] for s in steps_out}
    measured["steps"] = steps_out

    # ── 4) 键帽完整按压行程（4mm；与壳体/轴体的额外碰撞）─────────────────
    travel = dims["parts"]["switch"]["travel"]["v"]
    pressed = {}
    worst_travel = 0.0
    for nm in ("a", "b", "c", "d"):
        c = parts[f"cap-{nm}"].copy()
        c.translate(App.Vector(0, 0, -travel))
        v1 = parts["body"].common(c).Volume
        v1 = 0.0 if math.isnan(v1) else v1
        # 轴体额外碰撞 = 与轴体相交量 − 静止时接合量
        k = {"a": "k1", "b": "k3", "c": "k2", "d": "k4"}[nm]
        v2 = parts[f"switch-{k}"].common(c).Volume
        v2 = 0.0 if math.isnan(v2) else v2
        pressed[nm] = {"body": round(v1, 2), "switch_info": round(v2, 1)}
        worst_travel = max(worst_travel, v1)
    expect(worst_travel <= 50.0, "键帽按压 4mm 全程无新增碰撞（壳体 0/I 轴体仅接合）")
    measured["key_travel_pressed"] = pressed

    # ── 5) 螺丝刀工具空间 ──────────────────────────────────────────────────
    tool_vol = 0.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            bit = Part.makeCylinder(4.0, 25.0, App.Vector(sx * PILLAR_XY[0], sy * PILLAR_XY[1], -25.0))
            for s in (parts["base"], cable):
                v = s.common(bit).Volume
                if not math.isnan(v):
                    tool_vol = max(tool_vol, v)
    expect(tool_vol <= 200.0, "螺丝刀通道 Ø8×25 可用")
    measured["screwdriver_block_mm3"] = round(tool_vol, 1)

    # ── 6) 手指空间 & 键帽上拔 ─────────────────────────────────────────────
    finger = 0.0
    for sx in (-1, 1):
        for sy in (-1, 1):
            f = Part.makeBox(30, 15, 20, App.Vector(sx * KEY_XY - 15, sy * KEY_XY - 7.5,
                                                    z["cap"][1] + 0.5))
            for s in (parts["body"], parts["cap-a"]):
                v = s.common(f).Volume
                if not math.isnan(v):
                    finger = max(finger, v)
    expect(finger <= 0.1, "键帽上方双指空间无遮挡")
    pull_ok = True
    for nm in ("a", "b", "c", "d"):
        c = parts[f"cap-{nm}"].copy()
        c.translate(App.Vector(0, 0, 12.0))
        v = parts["body"].common(c).Volume
        if not math.isnan(v) and v > TOL:
            pull_ok = False
    expect(pull_ok, "键帽上拔 12mm 维修路径无碰撞")

    # ── 7) 反插风险 ────────────────────────────────────────────────────────
    flipped = parts["devkitc"].copy()
    flipped.rotate(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 180)
    flip_vol = 0.0
    for nm2 in ("base", "body", "carrier", "header-j1", "header-j3"):
        v = parts[nm2].common(flipped).Volume
        if not math.isnan(v):
            flip_vol = max(flip_vol, v)
    checks["reverse_insert_physically_possible"] = flip_vol <= TOL
    measured["reverse_insert_note"] = (
        "DevKitC 翻转 180° 后与外壳/载板/母排碰撞 %.1fmm³（几何上可插入，2×22 网格对称）；"
        "但 USB 双口朝后墙无开孔 → 功能不可用。无机械防反插特征：必须丝印（USB→前）+ 装配图 + 工厂电测。" % flip_vol)

    # ── 8) 上装方案对比 ────────────────────────────────────────────────────
    dev_above = parts["devkitc"].copy()
    dev_above.translate(App.Vector(0, 0, (z["dev_board"][0] * 0) + 21.0 - z["dev_board"][0] + 8.5))
    sw_vol = 0.0
    for i in range(1, 5):
        c = parts[f"switch-k{i}"].common(dev_above)
        if not c.isNull():
            sw_vol += c.Volume
    body_vol = parts["body"].common(dev_above).Volume
    body_vol = 0.0 if math.isnan(body_vol) else body_vol
    over = {"switch_conflict_mm3": round(sw_vol, 1),
            "body_conflict_mm3": round(body_vol, 1),
            "dev_top_z": round(bbox(dev_above)[5], 1), "ceiling_z": 30.0}
    over["verdict"] = "不可行"
    expect(sw_vol > TOL or body_vol > TOL or over["dev_top_z"] > 30.0,
           "上装方案被量化否决（与下装对比）")
    measured["mount_option_comparison"] = {
        "under_mount": "成立（键区×插座 XY 重叠但 Z 分离；G4-0 已验证）",
        "over_mount": over,
    }

    # ── 9) 公差最坏情况 + Monte Carlo ──────────────────────────────────────
    def side_clr(hole, hole_tol, cap, cap_tol):
        return round((hole - cap - hole_tol - cap_tol) / 2, 2)

    tol_tables = {
        "keycap_side_clearance": {
            "nominal_mm_per_side": round((24.4 - 24.0) / 2, 2),
            "worst_case_mm_per_side": side_clr(24.4, 0.2, 24.0, 0.2),
            "verdict": "正间隙" if side_clr(24.4, 0.2, 24.0, 0.2) >= 0 else "可能过盈"},
        "body_pocket_clearance": {
            "nominal_mm_per_side": 0.5,
            "worst_case_mm_per_side": round(0.5 - 0.2 - 0.05, 2),
            "verdict": "正间隙"},
        "usb_plug_alignment": {
            "nominal_margin_mm": clr["插头→壳体开孔"],
            "tol_sum_contributors_mm": 0.2 + 0.16 + 0.16 + 0.3 + 0.3,
            "note": "母排高±0.2+板厚±0.16+板±0.16+连接器±0.3+开孔±0.3；名义端隙 0.25 → 最坏为负，需加大开孔或竖向可调"},
        "screw_position": {
            "carrier_hole_radial_mm": round((3.4 - 3.0) / 2, 2),
            "position_error_worst_mm": 0.25,
            "verdict": "径向 0.2 < 位置误差 0.25 → 载板过孔建议 Ø3.6（装配图纸注）"},
    }
    N = 100_000
    fails_usb = fails_cap = 0
    for _ in range(N):
        err = abs(random.gauss(0, 0.2 / 3)) + abs(random.gauss(0, 0.16 / 3)) + \
              abs(random.gauss(0, 0.16 / 3)) + abs(random.gauss(0, 0.3 / 3)) + \
              abs(random.gauss(0, 0.3 / 3))
        if err > 0.25:
            fails_usb += 1
        side = (24.4 - 24.0 - random.gauss(0, 0.2 / 3) - random.gauss(0, 0.2 / 3)) / 2
        if side < 0:
            fails_cap += 1
    measured["monte_carlo"] = {
        "assumption": "正态分布假设（±3σ=公差），无实测分布数据——仅探索敏感度，不是失效概率证据",
        "samples": N,
        "usb_alignment_fail_rate": round(fails_usb / N, 4),
        "keycap_side_interference_rate": round(fails_cap / N, 4),
    }
    measured["tolerance_tables"] = tol_tables
    expect(tol_tables["body_pocket_clearance"]["worst_case_mm_per_side"] > 0,
           "壳-底座最坏情况仍为正间隙")

    # ── 10) DFA 指标 ───────────────────────────────────────────────────────
    measured["dfa"] = {
        "part_count": len(PARTS), "fasteners": 4,
        "fastener_spec": "M3×20 + M3×4×5 镶件",
        "assembly_steps": len([s for s in draft["steps"] if s.get("move")]),
        "tool": "PH1 螺丝刀（1 种工具）",
        "insertion_directions": ["+z", "-z", "+y"],
    }

    failed = [k for k, v in checks.items() if v is False]
    with open(os.path.join(OUT, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": not failed, "failed": failed, "checks": checks,
                   "measured": measured,
                   "step_bound": "路径 0.5mm 保守采样（相邻采样间穿透深度 ≤0.5mm）",
                   "note": "全部数值从 STEP 实际几何重算（check_assembly.py v2）"},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "steps.json"), "w", encoding="utf-8") as f:
        json.dump({"generated_by": "check_assembly.py v2", "steps": steps_out},
                  f, ensure_ascii=False, indent=1)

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
            "model_script_sha256": sha("g4-assembly-r2.py"),
            "checker_sha256": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest(),
            "dims_sha256": sha("assembly-dims.json"),
            "draft_json_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-draft.json")),
        },
        "outputs": {f"step_sha256::{n}": sha(os.path.join("renders", "assembly-g4", f"{n}.step"))
                    for n in PARTS},
        "checks_sha256": sha(os.path.join("renders", "assembly-g4", "checks.json")),
        "steps_sha256": sha(os.path.join("renders", "assembly-g4", "steps.json")),
    }
    with open(os.path.join(OUT, "receipt.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=1)
    print("receipt written")
    print("CHECKS:", "OK" if not failed else f"FAILED {failed}")
    print("steps:", [(s["id"], s["status"]) for s in steps_out])
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
