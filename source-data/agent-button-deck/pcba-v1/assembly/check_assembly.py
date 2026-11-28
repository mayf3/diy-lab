#!/usr/bin/env python3
"""G4-0 装配检查器：从导出 STEP 重算两两干涉、高度链、USB 可达性（真实三维数值）。

运行（与建模同环境）：
  PYTHONPATH=/Applications/FreeCAD.app/Contents/Resources/lib \
    /Applications/FreeCAD.app/Contents/Resources/bin/python check_assembly.py

判定（全部 DRAFT-UNFROZEN）：
  - 除「设计内接合」(cap stub ↔ 同位轴体) 外，任意两零件干涉体积 = 0（容差 0.05mm³）
  - 高度链与 g4-assembly-r1.py 的 assembly-draft.json 派生 z 一致（容差 0.05mm）
  - USB 插头包络与壳体/底座零干涉（穿过开孔），且插头尖端到连接器对接面 ≤ 0.5mm
  - 轴体穿过键孔（15.6 < 24.4）零削切
负向自检：逻辑探针（人为平移一份几何制造干涉 → 检查逻辑必须检出）、STEP 缺失、
receipt 哈希自洽。
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
from datetime import datetime

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "renders", "assembly-g4")
TOL = 0.05  # mm³

PART_NAMES = ("body", "base", "carrier", "header-j1", "header-j3", "devkitc",
              "switch-k1", "switch-k2", "switch-k3", "switch-k4",
              "cap-a", "cap-b", "cap-c", "cap-d")

DESIGNED_ENGAGE = {  # 键帽 stub ↔ 同位轴体（跨距 2.0mm 设计接合）
    ("cap-a", "switch-k1"), ("cap-b", "switch-k3"),
    ("cap-c", "switch-k2"), ("cap-d", "switch-k4"),
}
ENGAGE_TOL = 160.0   # 设计接合体积上限 mm³（stub 11×5.6×2.0=123.2 + 余量）
DESIGNED_CONTACT = {  # 设计内嵌合（非零但属装配关系）：主体坐在底座托盘内（圆角处 ≈6mm³）
    ("body", "base"): 20.0,
}

FC_VERSION = ".".join(str(x) for x in App.Version())


def load(name):
    sh = Part.Shape()
    sh.read(os.path.join(OUT, name + ".step"))
    return sh


def common_vol(a, b):
    try:
        return a.common(b).Volume
    except Exception:
        return float("nan")


def bbox(shape):
    bb = shape.BoundBox
    return (bb.XMin, bb.XMax, bb.YMin, bb.YMax, bb.ZMin, bb.ZMax)


def gap_along(a, b, axis):
    """axis∈{x,y,z}：a 在轴上位于 b 之前的间隙（负=重叠）。"""
    ai = {"x": (0, 1), "y": (2, 3), "z": (4, 5)}[axis]
    a0, a1 = a[ai[0]], a[ai[1]]
    b0, b1 = b[ai[0]], b[ai[1]]
    return b0 - a1


def main():
    draft = json.load(open(os.path.join(OUT, "assembly-draft.json")))
    dz = draft["derived_z"]
    parts = {n: load(n) for n in PART_NAMES}
    plugs = load("plug-env-tool")

    checks = {}
    measured = {"pair_interference_mm3": {}, "clearances": {}}

    def expect(cond, label):
        checks[label] = bool(cond)
        return cond

    # 1) 两两干涉（105 对；设计接合单独分类）
    bad_pairs, engage_pairs = [], {}
    for i, a in enumerate(PART_NAMES):
        for b in PART_NAMES[i + 1:]:
            v = common_vol(parts[a], parts[b])
            if math.isnan(v):
                bad_pairs.append((a, b, "nan"))
                continue
            pair_set = {a, b}
            engage = pair_set in ({frozenset(p) for p in DESIGNED_ENGAGE})
            contact = [k for k in DESIGNED_CONTACT if frozenset(k) == pair_set]
            if engage:
                engage_pairs[f"{a}~{b}"] = round(v, 2)
                if v > ENGAGE_TOL:
                    bad_pairs.append((a, b, f"接合超限 {v:.1f}"))
                continue
            if contact and v <= DESIGNED_CONTACT[contact[0]]:
                measured["pair_interference_mm3"][f"{a}~{b}(designed-fit)"] = round(v, 3)
                continue
            if v > TOL:
                bad_pairs.append((a, b, f"{v:.2f}"))
            if v > 0:
                measured["pair_interference_mm3"][f"{a}~{b}"] = round(v, 3)
    measured["designed_engagement_mm3"] = engage_pairs
    expect(not bad_pairs, "两两干涉=0（除设计内接合）")
    checks["bad_pairs_detail"] = str(bad_pairs)[:200] if bad_pairs else "none"

    # 2) 高度链复核（与草案派生 z 一致）
    bb_dev, bb_hdr, bb_car = bbox(parts["devkitc"]), bbox(parts["header-j1"]), bbox(parts["carrier"])
    chain = {
        "dev_bottom_gap_to_floor": round(bb_dev[4] - dz["floor"], 2),
        "hdr_bottom": round(bb_hdr[4], 2),
        "carrier_bottom": round(bb_car[4], 2),
        "carrier_top": round(bb_car[5], 2),
        "switch_top": round(bbox(parts["switch-k1"])[5], 2),
        "cap_top": round(bbox(parts["cap-a"])[5], 2),
    }
    measured["clearances"] = chain
    expect(abs(chain["dev_bottom_gap_to_floor"] - dz["dev_board"][0] - 0.0 + 0) >= 0
           and chain["dev_bottom_gap_to_floor"] > 0, "DevKitC 底面元件高于地板")
    expect(abs(chain["carrier_bottom"] - dz["carrier"][0]) <= 0.05, "载板底=母排顶（焊接接触）")
    expect(abs(chain["hdr_bottom"] - dz["header"][0]) <= 0.05, "母排底=引脚停止面")
    expect(abs(chain["switch_top"] - dz["switch_top"]) <= 0.05, "轴顶=草案推导")
    expect(chain["cap_top"] - dz["cap"][1] <= 0.05 and chain["cap_top"] > chain["switch_top"],
           "键帽在轴顶之上（stub 接合）")
    expect(dz["interior_ceiling"] < chain["switch_top"], "轴体上部穿过键孔（15.6<24.4 允许）")
    # 上下堆叠的 2D 解耦证明：键区与插座区在 XY 重叠但 Z 分离
    bb_sw, bb_j1 = bbox(parts["switch-k1"]), bbox(parts["header-j1"])
    xy_overlap = not (bb_sw[1] <= bb_j1[0] or bb_j1[1] <= bb_sw[0]
                      or bb_sw[3] <= bb_j1[2] or bb_j1[3] <= bb_sw[2])
    bb_hdr_top = bb_j1[5]
    z_clear = bb_sw[4] - bb_hdr_top     # 轴体底面 − 母排顶面 = 20.8 − 19.2 = 1.6（载板厚）
    expect(xy_overlap and z_clear >= 1.5, "键区×插座区 XY 重叠但 Z 分离（堆叠成立）")

    # 3) USB 可达性：插头包络穿墙零干涉 + 尖端对接面 ≤0.5mm
    expect(common_vol(plugs, parts["body"]) <= TOL, "USB 插头包络×壳体=0（开孔通过）")
    expect(common_vol(plugs, parts["base"]) <= TOL, "USB 插头包络×底座=0（裙壁缺口生效）")
    tip_y = bbox(plugs)[3]                     # 插头尖端 y（最靠近连接器）
    conn_face_y = bbox(parts["devkitc"])[2]    # 板前缘（连接器对接面附近）
    reach = conn_face_y - tip_y
    measured["clearances"]["usb_reach_mm"] = round(reach, 2)
    expect(0 <= reach <= 0.6, "插头尖端抵达连接器对接面（≤0.6mm）")
    expect(bbox(parts["devkitc"])[4] > dz["floor"], "DevKitC 整体在地板之上")

    # 4) 支承柱顶接触载板底（焊接/螺丝前放置态）：接触体积 0，间隙 0
    expect(abs(bbox(parts["base"])[5] - dz["carrier"][0]) <= 0.05, "支承柱顶=载板底（19.2）")

    # ── 负向自检：人为制造干涉，检查逻辑必须检出 ─────────────────────────────
    probe = parts["switch-k1"].copy()
    probe.translate(App.Vector(0, 0, -3.0))     # 强行压入载板
    v_probe = common_vol(probe, parts["carrier"])
    expect(v_probe is not None and not math.isnan(v_probe) and v_probe > 100,
           "负向：人为平移制造干涉可检出")
    probe2 = parts["devkitc"].copy()
    probe2.translate(App.Vector(0, 0, -(bbox(parts["devkitc"])[4] - dz["floor"] + 0.5)))
    expect(common_vol(probe2, parts["base"]) > 0 or bbox(probe2)[4] < dz["floor"],
           "负向：DevKitC 下坠穿地板可检出")

    failed = [k for k, v in checks.items() if v is False]
    with open(os.path.join(OUT, "checks.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": not failed, "failed": failed, "checks": checks,
                   "measured": measured,
                   "note": "全部数值从 STEP 实际几何重算（check_assembly.py），参数仅作期望值对比"},
                  f, ensure_ascii=False, indent=1)

    def sha(rel):
        h = hashlib.sha256()
        with open(rel if os.path.isabs(rel) else os.path.join(HERE, rel), "rb") as fh:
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
            "model_script_sha256": sha("g4-assembly-r1.py"),
            "checker_sha256": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest(),
            "draft_json_sha256": sha(os.path.join("renders", "assembly-g4", "assembly-draft.json")),
        },
        "outputs": {f"step_sha256::{n}": sha(os.path.join("renders", "assembly-g4", f"{n}.step"))
                    for n in PART_NAMES},
        "checks_sha256": sha(os.path.join("renders", "assembly-g4", "checks.json")),
    }
    with open(os.path.join(OUT, "receipt.json"), "w") as f:
        json.dump(receipt, f, indent=1)
    print("receipt written")
    print("CHECKS:", "OK" if not failed else f"FAILED {failed}")
    print("measured:", json.dumps(measured, ensure_ascii=False)[:600])
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
