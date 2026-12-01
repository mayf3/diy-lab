#!/usr/bin/env python3
"""PCB + 元件与机器人壳体的真实 3D 装配预览（B7 验收 5，B7-D3 修正）。

用 CadQuery/OCCT 对 scheme_A 的真实壳体 STEP 与真实元件实体做布尔求交——
不是贴图/示意。B7-D3 起，机械侧元件（PCB/Pi/ESP32/喇叭/按键/星星灯/麦克风）
直接复用 `mech/build_mech.py::build_common_core()`，不再在检查脚本里复制一份
坐标；此前复制的包络已与真实 CAD 漂移（喇叭 y=30–35.2 vs 真实 27–32.2），
把 462mm³ 的真实干涉少报成 232mm³。

输出：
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

sys.path.insert(0, str(MECH))
import build_mech as bm  # noqa: E402


def box(x1, x2, z1, z2, y1, y2, note=""):
    return (cq.Workplane("XY").box(x2 - x1, abs(y2 - y1), z2 - z1)
            .translate(((x1 + x2) / 2, (y1 + y2) / 2, (z1 + z2) / 2)), note)


def cyl_y(x, z, r, y1, y2, note=""):
    return (cq.Workplane(obj=cq.Solid.makeCylinder(r, abs(y2 - y1), Vector(x, min(y1, y2), z), Vector(0, 1, 0))), note)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # --- 机械侧真实实体：唯一事实源 build_mech.build_common_core() ---
    core = bm.build_common_core()
    core_order = ("pcb", "pi", "esp32", "speaker", "button_board",
                  "btn_00", "btn_01", "btn_10", "btn_11", "star_module", "mic")
    parts = [(name, core[name]) for name in core_order]
    # --- 电气侧大件包络（来自 PCB 布局，不在机械 CAD 内）---
    # Pi 2×20 排母 8.5mm（背面），Pi PCB 底面贴排母顶
    parts.append(("pi_header", box(-9, 1, 16, 67, -9.3, -0.8, "2×20 排母 8.5mm（背面）")[0]))
    # 470µF Ø6.3×7.7（立式圆柱，front；x_local 13.5,z_local 16.6）
    parts.append(("c_bulk", cyl_y(-15.5, 26.6, 3.15, 0.8, 0.8 + 7.7, "470µF Ø6.3×7.7")[0]))
    # 功率电感 6×6×4.5（x_local 13.1,z_local 23.2）
    parts.append(("l1", box(-18.9, -12.9, 30.2, 36.2, 0.8, 0.8 + 4.5, "L1 6×6×4.5")[0]))
    # USB-C（背面，x_local 12,z_local 3.75；宽 8.94 高 3.26 深 7.35）
    parts.append(("usb_c", box(-21.47, -12.53, 12.12, 15.38, -8.15, -0.8, "USB-C 8.94×3.26×7.35")[0]))

    shells = {}
    for name in ("body_front", "body_rear", "base"):
        p = STEP / f"{name}.step"
        shells[name] = cq.importers.importStep(str(p))
    cavity = shells["body_front"].union(shells["body_rear"]).union(shells["base"])

    report = {"schema": "cbu-pcb-assembly-preview/1.0", "date": "2026-12-02",
              "shell": "scheme_a（真实 STEP 导入）", "threshold_mm3": THRESH_MM3,
              "model_note": ("机械侧实体直接复用 build_mech.build_common_core()（B7-D3），"
                             "电气侧大件为 PCB 布局包络；非 Pi/排母 STEP，小件由 "
                             "scripts/pcb_layout_plan.py 的 61 件 AABB 检查覆盖"),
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
    # 件-件碰撞：全部两两布尔求交；报告所有 >0.01mm³ 的对，不只失败项
    pair_fail = []
    pair_hits = []
    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            a_name, a = parts[i]
            b_name, b = parts[j]
            inter = a.intersect(b)
            vol = inter.val().Volume() if inter.val() else 0.0
            if vol > 0.01:
                hit = {"a": a_name, "b": b_name,
                       "interference_mm3": round(vol, 2),
                       "result": "PASS" if vol < THRESH_MM3 else "FAIL"}
                pair_hits.append(hit)
                if vol >= THRESH_MM3:
                    pair_fail.append(hit)
                    ok = False
    report["part_to_part"] = pair_fail
    report["part_to_part_hits"] = pair_hits
    report["pairs_checked"] = len(parts) * (len(parts) - 1) // 2
    # B7-D3：真实 CAD 暴露的麦克风/PCB 冲突不是公差问题，登记为设计阻塞
    blockers = []
    if any(h["a"] == "pcb" and h["b"] == "mic" for h in pair_fail):
        blockers.append({
            "id": "mic_bottom_port_side",
            "result": "FAIL",
            "detail": ("ICS-43434 是底部拾音孔（TDK 产品页 Port Location=Bottom；DS-000069）；"
                       "当前 mech 模型把 U5 放在 PCB 正面 y=0–1.8，PCB 实体 y=±0.8，"
                       "相交 10.88mm³。底部端口麦在正面无法朝向前壳声孔，必须改到 PCB 背面 + "
                       "板下声孔 + 约 33mm 声学通道/密封；PCB 布局 mic 区当前仍写 side=front，"
                       "两侧未同步。"),
            "source": "https://invensense.tdk.com/products/digital/ics-43434/（2026-12-02 查看）",
            "next": "B8 声学/PCB 轮：U5 移背面 + NPTH 声孔 + 前壳到板面的声管；或改 top-port 器件"
        })
    if blockers:
        report["blockers"] = blockers
    report["unknowns"] = [
        "麦克风从前壳 Ø2.2 声孔到 PCB 板面（y≈0.8）的声学通道/密封未建模；当前约 33mm，不能据此判定声学性能",
        "ICS-43434 在 TDK 产品页标记 EOL；LCSC 现货只够原型，长期采购需替代料/最后订购",
    ]
    # PCB 安装孔位置在壳弦内（z=73 处内半径）
    r73 = 37.0 - 2.8  # profile 在 z=72 为 37
    for hx in (-6.0, 19.0):
        inside = abs(hx) + 2.25 <= r73
        report["items"].append({"part": f"mount_hole x={hx}", "limit_radius": r73,
                                "result": "PASS" if inside else "FAIL"})
        ok = ok and inside

    (OUT / "assembly.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # 视图
    asm = parts[0][1]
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
    print(json.dumps({"ok": ok, "items": report["items"], "part_to_part": report["part_to_part"],
                      "blockers": report.get("blockers", []), "views": report.get("views")},
                     ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
