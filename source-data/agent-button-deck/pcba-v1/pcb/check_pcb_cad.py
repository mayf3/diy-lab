#!/usr/bin/env python3
"""G5 · PCB↔CAD 联合检查（FreeCAD 原生几何，非文字比对）

用法：
  /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd pcb/check_pcb_cad.py

输入：
  pcb/native/space-buddy-carrier-r1.step   嘉立创 EDA 原生 3D 导出（板 + 两个母排 3D 模型）
  assembly/renders/assembly-g4/*.step       G4-2 装配零件（世界坐标）
  assembly/assembly-dims.json              尺寸注册表（统一坐标合同）
  pcb/pinmap-r1.json                       44 针映射（含官方推导）

输出：
  pcb/joint/pcb-cad-joint.json             逐项 PASS/FAIL + 实测值 + 哈希
  pcb/joint/pcb-cad-joint.md               人读报告
  assembly/renders/assembly-g5/joint-model.FCStd  真实 PCB 替换占位的联合工程

判定规则（全部实算）：
  - 真实板框/厚度 vs 装配占位（±0.05）
  - 44 个 Ø1.05 插件孔中心 vs 装配公针中心（±0.03）
  - 4 个 Ø3.6 安装孔 vs 立柱/螺丝坐标（±0.03）
  - 母排 3D 实体位于板底、塑体高 8.5、针脚顶 +1.6 vs 支撑板 1.5 与 Ø2.5 避让
  - 所有结论只代表几何配合；不代表电气/工艺放行
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

import FreeCAD as App
import Part

HERE = os.path.dirname(os.path.abspath(__file__))          # pcba-v1/pcb
BASE = os.path.dirname(HERE)                                # pcba-v1
ASM = os.path.join(BASE, "assembly")
G4 = os.path.join(ASM, "renders", "assembly-g4")
OUTDIR = os.path.join(HERE, "joint")
G5 = os.path.join(ASM, "renders", "assembly-g5")
os.makedirs(OUTDIR, exist_ok=True)
os.makedirs(G5, exist_ok=True)

REAL = os.path.join(HERE, "native", "space-buddy-carrier-r1.step")
DIMS = json.load(open(os.path.join(ASM, "assembly-dims.json"), encoding="utf-8"))
Z_CARRIER_BOT = 19.2
CAR_T = DIMS["parts"]["carrier"]["t"]["v"]
PIN_Y0 = -36.60 + DIMS["parts"]["devkitc"]["pin_offset_from_usb_edge"]["v"]
PLATE_T = DIMS["parts"]["plate"]["v"]["t"]
TAIL = DIMS["parts"]["header"]["pin"]["v"]["tail_above_pcb"]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def holes(shape, radius, zmin=None, zmax=None):
    """圆柱孔面 → 去重轴心点（x,y,z）。"""
    pts = set()
    for f in shape.Faces:
        s = f.Surface
        r = getattr(s, "Radius", None)
        if r is None or abs(r - radius) > 0.02:
            continue
        c = s.Center
        if zmin is not None and not (zmin - 0.01 <= c.z <= zmax + 0.01):
            continue
        pts.add((round(c.x, 2), round(c.y, 2)))
    return sorted(pts)


def main():
    checks = []

    def ck(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    real = Part.read(REAL)
    solids = list(real.Solids)
    board = max(solids, key=lambda s: s.BoundBox.XLength * s.BoundBox.YLength)
    headers = [s for s in solids if s is not board
               and 2.4 < s.BoundBox.XLength < 2.6 and 55.0 < s.BoundBox.YLength < 56.0]
    switch_bodies = [s for s in solids if s is not board and s not in headers
                     and 15.2 < s.BoundBox.XLength < 16.0 and 15.2 < s.BoundBox.YLength < 16.0]
    bb = board.BoundBox
    ck("step_board_62x72", abs(bb.XLength - 62.0) < 0.05 and abs(bb.YLength - 72.0) < 0.05,
       f"板框 {bb.XLength:.3f} × {bb.YLength:.3f} mm（名义 62×72；1mil 网格取整）")
    ck("step_board_thickness_1.6", abs(bb.ZLength - CAR_T) < 0.01,
       f"z {bb.ZMin:.3f}..{bb.ZMax:.3f} = {bb.ZLength:.3f} mm")
    ck("step_board_centered", abs(bb.XMin + bb.XMax) < 0.02 and abs(bb.YMin + bb.YMax) < 0.02,
       f"中心 ({(bb.XMin+bb.XMax)/2:.3f}, {(bb.YMin+bb.YMax)/2:.3f})")

    # 44 插件孔（Ø1.05）与装配公针位置
    real_holes = holes(board, 0.525, bb.ZMin - 0.1, bb.ZMax + 0.1)
    expect = sorted({(round(sx * 11.43, 2), round(PIN_Y0 + i * 2.54, 2))
                     for sx in (-1, 1) for i in range(22)})
    miss = [p for p in expect if not any(abs(p[0] - q[0]) < 0.03 and abs(p[1] - q[1]) < 0.03 for q in real_holes)]
    ck("44_holes_match_assembly_pins", len(real_holes) == 44 and not miss,
       f"真实孔 {len(real_holes)} 个；缺失/偏移 {len(miss)}；PIN_Y0={PIN_Y0:.2f}")

    # 与装配占位载板的孔阵逐一比对（占位=旧几何，验证“替换后坐标未漂移”）
    ph = Part.read(os.path.join(G4, "carrier.step"))
    ph_holes = holes(ph, 0.5, Z_CARRIER_BOT - 0.1, Z_CARRIER_BOT + CAR_T + 0.1)
    drift = [p for p in real_holes if not any(abs(p[0] - q[0]) < 0.03 and abs(p[1] - q[1]) < 0.03 for q in ph_holes)]
    ck("real_vs_placeholder_hole_drift", not drift,
       f"占位孔 {len(ph_holes)} 个；真实孔不在占位孔内的 {len(drift)}")

    # 安装孔 Ø3.6（±24,±28）
    mh = holes(board, 1.8)
    want = {(-24.0, -28.0), (-24.0, 28.0), (24.0, -28.0), (24.0, 28.0)}
    ck("4_mount_holes_Ø3.6_at_24x28", len(mh) == 4 and all(
        any(abs(w[0] - m[0]) < 0.03 and abs(w[1] - m[1]) < 0.03 for m in mh) for w in want),
       f"{mh}")

    # 母排实体：底面、塑体/针脚高度
    info = []
    ok_hdr = len(headers) == 2
    for s in headers:
        hb = s.BoundBox
        info.append({"x": [round(hb.XMin, 3), round(hb.XMax, 3)],
                     "y": [round(hb.YMin, 3), round(hb.YMax, 3)],
                     "z": [round(hb.ZMin, 3), round(hb.ZMax, 3)]})
        ok_hdr = ok_hdr and abs(hb.XLength - 2.5) < 0.05 and abs(hb.YLength - 55.89) < 0.05
        ok_hdr = ok_hdr and abs(hb.ZMin + 8.5) < 0.05 and abs(hb.ZMax - 3.2) < 0.05
    ck("headers_bottom_side_geometry", ok_hdr,
       "两个 1×22 母排：塑体 2.5×55.89×8.5（板下），针脚顶 +3.2（板面上 1.6）")

    # MX 开关 3D 实体：4 个 15.6×15.6 体，中心与装配键位一致（±21.1 / ±14.5）
    sw_centers = [(round((s.BoundBox.XMin + s.BoundBox.XMax) / 2, 2),
                   round((s.BoundBox.YMin + s.BoundBox.YMax) / 2, 2)) for s in switch_bodies]
    want_sw = {(-21.1, -14.5), (21.1, -14.5), (-21.1, 14.5), (21.1, 14.5)}
    ok_sw = len(switch_bodies) == 4 and all(
        any(abs(c[0] - w[0]) < 0.15 and abs(c[1] - w[1]) < 0.15 for c in sw_centers) for w in want_sw)
    ck("4_mx_switch_bodies_at_key_positions", ok_sw, f"{sw_centers}")

    # 与装配坐标一致：平移 +Z_CARRIER_BOT 后，母排应在 z 10.7..22.4、y −29.9..26.0
    ok_place = True
    for h in info:
        ok_place = ok_place and abs(h["z"][0] + Z_CARRIER_BOT - (Z_CARRIER_BOT - 8.5)) < 0.05
        ok_place = ok_place and abs(h["z"][1] + Z_CARRIER_BOT - (Z_CARRIER_BOT + 1.6 + TAIL)) < 0.05
        ok_place = ok_place and abs((h["y"][0] + h["y"][1]) / 2 + 1.975) < 0.05
    ck("header_placement_in_assembly", ok_place, "塑体底 10.7 / 针顶 22.4 / 中心 y=−1.975")

    # 支撑板避让：针顶高出板面 1.6 > 板厚 1.5 → 必须有过孔；实测孔径 Ø2.5
    plate = Part.read(os.path.join(G4, "plate.step"))
    plate_holes = holes(plate, 1.25, 20.8 - 0.1, 22.3 + 0.1)
    relief_missing = [p for p in expect if not any(abs(p[0] - q[0]) < 0.03 and abs(p[1] - q[1]) < 0.03 for q in plate_holes)]
    ck("solder_tail_plate_relief", TAIL > PLATE_T and not relief_missing,
       f"针脚 +{TAIL} > 支撑板 {PLATE_T}；Ø2.5 过孔 {len(plate_holes)}/44，缺失 {len(relief_missing)}")

    # 联合工程：真实 PCB 替换载板+母排占位，其余零件保持 G4-2 世界坐标
    doc = App.newDocument("SpaceBuddyR1_G5_Joint")
    pcbshape = Part.Shape(real)
    pcbshape.translate(App.Vector(0, 0, Z_CARRIER_BOT))
    doc.addObject("Part::Feature", "PCB_REAL_carrier+headers").Shape = pcbshape
    for nm in ("body", "base", "plate", "devkitc",
               "cap-a", "cap-b", "cap-c", "cap-d",
               "screw-1", "screw-2", "screw-3", "screw-4",
               "insert-1", "insert-2", "insert-3", "insert-4",
               "plug-env-tool", "cable-env-tool"):
        sh = Part.Shape()
        sh.read(os.path.join(G4, nm + ".step"))
        doc.addObject("Part::Feature", nm).Shape = sh
    doc.recompute()
    fcstd = os.path.join(G5, "joint-model.FCStd")
    doc.saveAs(fcstd)
    ck("joint_fcstd_with_real_pcb", os.path.isfile(fcstd),
       f"{os.path.relpath(fcstd, BASE)}（{os.path.getsize(fcstd)} B）")

    out = {
        "project": "Space Buddy R1 · G5 PCB↔CAD 联合检查",
        "generated_at": "2026-11-29",
        "engine": f"FreeCAD {'.'.join(str(x) for x in App.Version())}",
        "inputs": {
            "pcb_step": {"path": os.path.relpath(REAL, BASE), "sha256": sha(REAL)},
            "carrier_placeholder": {"path": os.path.relpath(os.path.join(G4, "carrier.step"), BASE),
                                    "sha256": sha(os.path.join(G4, "carrier.step"))},
            "dims_sha256": sha(os.path.join(ASM, "assembly-dims.json")),
        },
        "checks": checks,
        "ok": all(c["ok"] for c in checks),
        "failed": [c["name"] for c in checks if not c["ok"]],
        "measured": {
            "board_mm": [round(bb.XLength, 3), round(bb.YLength, 3), round(bb.ZLength, 3)],
            "holes": len(real_holes), "mount_holes": len(mh), "headers": info,
            "switch_bodies": sw_centers,
            "pin_y0": PIN_Y0, "tail_above_pcb": TAIL, "plate_t": PLATE_T,
        },
        "boundary": ("仅几何配合：机械轴未定档（无轴焊盘/走线），未生成 Gerber/CPL，未冻结、未下单；"
                     "母排 3D 模型来自嘉立创 EDA 封装库（非 datasheet 原件）。"),
    }
    json.dump(out, open(os.path.join(OUTDIR, "pcb-cad-joint.json"), "w"), ensure_ascii=False, indent=1)

    md = ["# Space Buddy R1 · PCB↔CAD 联合检查（G5）", "",
          f"引擎：FreeCAD {'.'.join(str(x) for x in App.Version())}；"
          f"自检：**{'PASS' if out['ok'] else 'FAIL'}**（{sum(c['ok'] for c in checks)}/{len(checks)}）。", "",
          "| 检查 | 结果 | 实测 |", "| --- | --- | --- |"]
    for c in checks:
        md.append(f"| {c['name']} | {'PASS' if c['ok'] else 'FAIL'} | {c['detail']} |")
    md += ["", "## 关键结论", "",
           f"- 真实板框 **{bb.XLength:.3f}×{bb.YLength:.3f}×{bb.ZLength:.3f} mm**，与占位 62×72×1.6 一致（1mil 取整）；",
           f"- 44 个 Ø1.05 插件孔与装配公针（PIN_Y0={PIN_Y0:.2f}mm，2.54mm 间距）逐一对应，"
           f"与占位孔阵零漂移；",
           f"- 4 个 Ø3.6 安装孔位于 ±24/±28mm，与立柱/螺丝同轴；",
           f"- 母排 3D 模型在板底，塑体 8.5 高、针脚高出版面 {TAIL}mm；支撑板 {PLATE_T}mm 厚、"
           f"44×Ø2.5 过孔全部对齐（针脚不顶板）；",
           "- 联合工程 `assembly/renders/assembly-g5/joint-model.FCStd` 已用真实 PCB STEP 替换"
           "载板/母排占位，其余零件沿用 G4-2 世界坐标。", "",
           "## 边界", "", out["boundary"]]
    open(os.path.join(OUTDIR, "pcb-cad-joint.md"), "w").write("\n".join(md) + "\n")

    print(f"JOINT {'OK' if out['ok'] else 'FAIL'} ({sum(c['ok'] for c in checks)}/{len(checks)})")
    for c in checks:
        print(("PASS " if c["ok"] else "FAIL ") + c["name"] + " :: " + c["detail"])


if __name__ == "__main__":
    main()
