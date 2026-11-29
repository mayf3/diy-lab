#!/usr/bin/env python3
"""PCB + 元件包络 与机器人壳体的真实 3D 装配预览（B7 验收 5）。

用 CadQuery/OCCT 对 scheme_A 的真实壳体 STEP 与 PCB/包络实体做布尔求交——
不是贴图/示意。输出：
- mech/outputs/pcb-assembly/assembly.json（干涉体积表，单位 mm³，阈值 5）
- mech/outputs/pcb-assembly/front-section.svg（X-Z 剖视）
- mech/outputs/pcb-assembly/iso.svg（等轴测）
运行：python3.14 scripts/mech_pcb_assembly.py（需要 cadquery 2.8）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cadquery as cq
from cadquery import Vector

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
MECH = BASE / "mech"
STEP = MECH / "outputs/scheme_a"
OUT = MECH / "outputs/pcb-assembly"
THRESH_MM3 = 5.0


def box(x1, x2, z1, z2, y1, y2, note=""):
    return (cq.Workplane("XY").box(x2 - x1, abs(y2 - y1), z2 - z1)
            .translate(((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)), note)


def cyl_y(x, z, r, y1, y2, note=""):
    return (cq.Workplane(obj=cq.Solid.makeCylinder(r, abs(y2 - y1), Vector(x, min(y1, y2), z), Vector(0, 1, 0))), note)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # --- PCB 本体（竖装，z 10..76，y ±0.8，x −29..29）---
    pcb, _ = box(-29, 29, 10, 76, -0.8, 0.8, "PCB 58×66×1.6")
    parts = [("pcb", pcb)]
    # --- 元件包络（真实外形尺寸；只建“大件”，小件不计入干涉）---
    # Pi Zero 2 W：65×30×4.2 反扣背面，经 2×20 排母 stack_gap 5.8（mech_params.pi）
    y0 = -(0.8 + 5.8)          # Pi 正面贴排母底
    parts.append(("pi_module", box(-29 + 0.2, 29 + 6.2, 14, 44, y0 - 4.2, y0,
                                   "Pi 65×30×4.2 反扣（x 偏 8.6 内缩弦长已由 mech 校）")[0]))
    parts.append(("pi_header", box(15 - 29 + 29, 25 - 29 + 29, 16, 57, -0.8, 0.8 + 8.5, "2×20 排母 8.5mm")[0]))
    # ESP32-S3 模组 25.5×18×2.4 正面，天线朝上
    parts.append(("esp32_module", box(-29, -11, 46, 71.5, 0.8, 0.8 + 2.4, "ESP32 18×25.5×2.4")[0]))
    # 470µF Ø6.3×7.7（立式圆柱，front）
    parts.append(("c_bulk", cyl_y(-20, 16, 3.15, 0.8, 0.8 + 7.7, "470µF Ø6.3×7.7")[0]))
    # 功率电感 6×6×4.5
    parts.append(("l1", box(-22, -16, 22, 28, 0.8, 0.8 + 4.5, "L1 6×6×4.5")[0]))
    # USB-C（背面前伸 7.35，包络宽 8.94 高 3.26，z_g 13.5 中心）
    parts.append(("usb_c", box(-17 - 4.5, -17 + 4.5, 13.5 - 1.8, 13.5 + 1.8, -0.8 - 7.35, -0.8, "USB-C 8.94×3.26×7.35")[0]))
    # 喇叭 Ø28×5.2（前壳内壁 z=38 朝前）
    parts.append(("speaker", cyl_y(0, 38, 14.0, 30.0, 35.2, "喇叭 Ø28×5.2")[0]))
    # 按键卫星板 26×16×1.6（前壳内壁 z=52）
    parts.append(("key_sat", box(-13, 13, 44, 60, 30.0, 31.6, "按键卫星板 26×16")[0]))

    shells = {}
    for name in ("body_front", "body_rear", "base"):
        p = STEP / f"{name}.step"
        shells[name] = cq.importers.importStep(str(p))
    cavity = shells["body_front"].union(shells["body_rear"]).union(shells["base"])

    report = {"schema": "cbu-pcb-assembly-preview/1.0", "date": "2026-11-29",
              "shell": "scheme_a（真实 STEP 导入）", "threshold_mm3": THRESH_MM3,
              "items": []}
    ok = True
    for name, solid in parts:
        inter = solid.intersect(cavity)
        vol = inter.val().Volume() if inter.val() else 0.0
        item = {"part": name, "interference_mm3": round(vol, 2),
                "result": "PASS" if vol < THRESH_MM3 else "FAIL"}
        report["items"].append(item)
        if vol >= THRESH_MM3:
            ok = False
    # PCB 安装孔位置在壳弦内（z=73 处内半径）
    r73 = 37.0 - 2.8  # profile 在 z=72 为 37
    for hx in (-6.0, 19.0):
        inside = abs(hx) + 2.25 <= r73
        report["items"].append({"part": f"mount_hole x={hx}", "limit_radius": r73,
                                "result": "PASS" if inside else "FAIL"})
        ok = ok and inside

    (OUT / "assembly.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 视图
    asm = pcb
    for _, s in parts[1:]:
        asm = asm.union(s)
    try:
        cq.exporters.export(asm, str(OUT / "iso.svg"),
                            opt={"projectionDir": (1.0, -1.4, 0.9), "width": 520, "height": 460,
                                 "showAxes": False, "marginLeft": 20, "marginTop": 20})
        cq.exporters.export(asm, str(OUT / "front-section.svg"),
                            opt={"projectionDir": (0.0, -1.0, 0.0), "width": 420, "height": 520,
                                 "showAxes": False})
        report["views"] = ["iso.svg", "front-section.svg"]
    except Exception as exc:  # noqa: BLE001
        report["views"] = []
        report["view_error"] = str(exc)[:200]
        ok = False
    (OUT / "assembly.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": ok, "items": report["items"], "views": report.get("views")},
                     ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
