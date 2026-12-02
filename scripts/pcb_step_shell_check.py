#!/usr/bin/env python3.14
"""用 EDA 导出的真实 PCB STEP 检查壳体间隙，并导出联合装配预览。

与 `mech_pcb_assembly.py` 的区别：后者用 `build_common_core()` 里的简化包络
（PCB 板 + ESP32 18×25.5 盒），本脚本读 `pcb_ManufactureData.get3DFile` 的真实
STEP，因此能抓到包络没覆盖的器件悬出/天线端。

坐标映射（与 `mech_params.json` / `pcb-placement.json` 对齐）：
    x_mech = x_eda - w/2
    y_mech = z_eda - t/2      # EDA 顶面 z>0 → 机器人正面 y>0
    z_mech = y_eda + z0
该映射的线性部分行列式为 -1；OCCT 用 gp_Trsf.SetMirror 实现，不是普通旋转。

只读：不写 EDA 工程、不改 STEP、不采购；输出仅 PNG/SVG/JSON。
运行：python3.14 scripts/pcb_step_shell_check.py --step /tmp/cb_formal_b6_pcb.step
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
OUT = BASE / "mech/outputs/pcb-assembly"
PARAMS = BASE / "mech/mech_params.json"
CONTACT_MM3 = 0.01
PREVIEW_MIN_MM3 = 50.0


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rbb(bb) -> dict:
    return {k: round(getattr(bb, k), 3) for k in
            ("xmin", "xmax", "ymin", "ymax", "zmin", "zmax", "xlen", "ylen", "zlen")}


def solids_of(shape) -> list:
    if shape is None:
        return []
    if hasattr(shape, "Solids"):
        return list(shape.Solids())
    return [shape]


def intersect_volume(shape, cavity) -> tuple[float, list[dict]]:
    inter = shape.intersect(cavity)
    hits = []
    total = 0.0
    for s in solids_of(inter):
        vol = s.Volume()
        if vol <= CONTACT_MM3:
            continue
        total += vol
        hits.append({"interference_mm3": round(vol, 3), "bbox": rbb(s.BoundingBox())})
    hits.sort(key=lambda h: -h["interference_mm3"])
    return round(total, 3), hits


def load_cavity(scheme: str):
    parts = []
    for name in ("body_front", "body_rear", "base"):
        p = BASE / f"mech/outputs/{scheme}/{name}.step"
        if not p.exists():
            raise SystemExit(f"缺少 {p}；先运行 mech/build_mech.py")
        parts.append(cq.importers.importStep(str(p)).val())
    return parts[0].fuse(parts[1]).fuse(parts[2])


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--step", type=Path, default=Path("/tmp/cb_formal_b6_pcb.step"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--schemes", default="scheme_a,scheme_b")
    parser.add_argument("--preview-scheme", default="scheme_a")
    args = parser.parse_args(argv[1:])

    if not args.step.exists():
        raise SystemExit(f"缺少 {args.step}；先运行 scripts/pcb_eda_render.py")
    p = json.loads(PARAMS.read_text(encoding="utf-8"))["params"]["pcb"]
    w, h, t, z0 = float(p["w"]), float(p["h"]), float(p["t"]), float(p["z0"])

    tr = gp_Trsf()
    tr.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 1, -1)))
    tr.SetTranslationPart(gp_Vec(-w / 2, -t / 2, z0))

    step = cq.importers.importStep(str(args.step))
    total = 0
    board = None
    comps = []
    for so in step.solids().vals():
        total += 1
        if so.Volume() <= 0.05:
            continue
        sh = cq.Shape.cast(BRepBuilderAPI_Transform(so.wrapped, tr, True).Shape())
        bb = sh.BoundingBox()
        if (abs(bb.xlen - w) < 0.5 and abs(bb.zlen - h) < 0.5 and bb.ylen < 2.5):
            board = sh
        else:
            comps.append(sh)
    if board is None:
        raise SystemExit("STEP 里找不到 58×66×1.6 的板体，拒绝继续（不猜）")

    used = [board] + comps
    comp = cq.Compound.makeCompound(used)
    boxes = [(s, s.BoundingBox()) for s in comps]
    antenna = next((s for s, bb in boxes
                    if bb.xmin < -w / 2 - 1 and bb.ymax > t / 2
                    and s.Volume() > 500), None)

    stats = {
        "board_bbox": rbb(board.BoundingBox()),
        "front_max_y": round(max(bb.ymax for _, bb in boxes), 3),
        "back_min_y": round(min(bb.ymin for _, bb in boxes), 3),
        "overhang_x": [round(min(bb.xmin for _, bb in boxes), 3),
                       round(max(bb.xmax for _, bb in boxes), 3)],
        "overhang_z": [round(min(bb.zmin for _, bb in boxes), 3),
                       round(max(bb.zmax for _, bb in boxes), 3)],
        "tallest_front": sorted(
            [{"bbox": rbb(bb), "volume_mm3": round(s.Volume(), 1)} for s, bb in boxes],
            key=lambda e: -e["bbox"]["ymax"])[:5],
        "deepest_back": sorted(
            [{"bbox": rbb(bb), "volume_mm3": round(s.Volume(), 1)} for s, bb in boxes],
            key=lambda e: e["bbox"]["ymin"])[:5],
    }
    if antenna is not None:
        stats["esp32_antenna"] = {"bbox": rbb(antenna.BoundingBox()),
                                  "volume_mm3": round(antenna.Volume(), 1)}

    schemes = {}
    cavities = {}
    for scheme in args.schemes.split(","):
        scheme = scheme.strip()
        cavity = load_cavity(scheme)
        cavities[scheme] = cavity
        vol, hits = intersect_volume(comp, cavity)
        schemes[scheme] = {"interference_mm3": vol, "hits": hits,
                           "result": "CONTACT_REVIEW" if vol > CONTACT_MM3 else "PASS"}

    clearance = []
    if antenna is not None and "scheme_a" in cavities:
        for dx in (0.0, 0.5, 1.0, 1.5, 2.0):
            vol, _ = intersect_volume(antenna.translate(cq.Vector(dx, 0, 0)), cavities["scheme_a"])
            clearance.append({"shift_x_mm": dx, "interference_mm3": vol})

    args.out.mkdir(parents=True, exist_ok=True)
    preview_svg = args.out / f"real-pcb-{args.preview_scheme}-iso.svg"
    preview_png = args.out / f"real-pcb-{args.preview_scheme}-iso.png"
    preview = {"svg": None, "png": None, "note": "前壳移除；只保留板体与体积≥50mm³的器件；"
                                                   "线框是 CAD 几何预览，不是实物照片"}
    keep = [board] + [s for s in comps if s.Volume() >= PREVIEW_MIN_MM3]
    rear = cq.importers.importStep(str(BASE / f"mech/outputs/{args.preview_scheme}/body_rear.step")).val()
    base = cq.importers.importStep(str(BASE / f"mech/outputs/{args.preview_scheme}/base.step")).val()
    asm = rear.fuse(base).fuse(cq.Compound.makeCompound(keep))
    cq.exporters.export(
        cq.Workplane(obj=asm), str(preview_svg),
        opt={"projectionDir": (1.0, 1.4, 0.9), "width": 900, "height": 760,
             "showAxes": False, "showHidden": False, "marginLeft": 20, "marginTop": 20})
    preview["svg"] = preview_svg.relative_to(ROOT).as_posix()
    ql = shutil.which("qlmanage")
    if ql:
        proc = subprocess.run([ql, "-t", "-s", "1000", "-o", str(args.out), str(preview_svg)],
                              capture_output=True, text=True)
        produced = args.out / (preview_svg.name + ".png")
        if proc.returncode == 0 and produced.exists():
            produced.replace(preview_png)
            preview["png"] = preview_png.relative_to(ROOT).as_posix()

    result = "CONTACT_REVIEW" if any(v["result"] != "PASS" for v in schemes.values()) else "PASS"
    receipt = {
        "schema": "cbu-pcb-step-shell/1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "step": {"path": str(args.step), "bytes": args.step.stat().st_size,
                 "sha256": sha256(args.step)},
        "transform": {"x": "x_eda - w/2", "y": "z_eda - t/2", "z": "y_eda + z0",
                      "w_mm": w, "h_mm": h, "t_mm": t, "z0_mm": z0,
                      "note": "线性部分为镜射（det=-1），OCCT gp_Trsf.SetMirror 实现"},
        "solids": {"total": total, "used_volume_gt_0.05": len(used),
                   "board_found": True},
        "stats": stats,
        "schemes": schemes,
        "antenna_clearance": clearance,
        "preview": preview,
        "result": result,
        "caveats": [
            "模型级检查，不是实物测量；0.146mm³ 量级接触需首板/卡尺复核",
            "build_common_core() 的 ESP32 盒未按 rot=90 旋转（18×25.5 vs 真实 25.5×18，"
            "中心约差 2.45mm）；本回执只报告真实 STEP，未改该模型",
            "U1 排母/J1 USB-C 的 STEP 3D 模型与机械包络存在高度/深度差异，需按 C 编号核对",
            "STEP 为 EDA 4.1.105 导出，含器件 3D 模型；模型与实物可能有公差",
            "未检查丝印/铜层（体积≈0），只检查板体 + 器件实体",
            "机械侧 speaker/button_board/star_module/mic 仍是简化包络；"
            "其中 mic/esp32 与真实 STEP 的同名实体重叠属重复表示，不记为碰撞",
            "不改变 PCB/外壳；不构成制造授权，仍 HOLD",
        ],
    }
    out_json = args.out / "real-step-check.json"
    out_json.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "result": result, "schemes": schemes,
                      "clearance": clearance, "stats": stats,
                      "preview": preview, "receipt": out_json.relative_to(ROOT).as_posix()},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
