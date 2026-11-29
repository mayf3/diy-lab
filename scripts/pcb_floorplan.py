#!/usr/bin/env python3
"""从 mech/pcb-layout-prep.json 生成参数化布局规划图（SVG）+ 坐标表（md）。

这是"规划图"（EDA 内实际摆放按 16 号 GUI 操作单执行），不是 EDA 导出图；
SVG 数据全部来自 JSON 契约，不手画。
运行：python3 scripts/pcb_floorplan.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
PREP = json.loads((BASE / "mech/pcb-layout-prep.json").read_text(encoding="utf-8"))
OUT = BASE / "mech/outputs"
W, H = 58.0, 66.0
SCALE = 12  # px/mm
PAD = 40


def rect_svg(x, y, w, h, fill, stroke, dash=None, label=None, lx=None, ly=None, fs=9):
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    parts = [f'<rect x="{PAD+x*SCALE:.1f}" y="{PAD+(H-y-h)*SCALE:.1f}" width="{w*SCALE:.1f}" height="{h*SCALE:.1f}"'
             f' fill="{fill}" stroke="{stroke}"{dash_attr}/>']
    if label:
        tx = PAD + (lx if lx is not None else x + w / 2) * SCALE
        ty = PAD + (H - (ly if ly is not None else y + h / 2)) * SCALE + fs * 0.35
        parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{fs}" text-anchor="middle" fill="#333">{label}</text>')
    return "\n".join(parts)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W*SCALE+2*PAD}" height="{H*SCALE+2*PAD}" '
         f'font-family="Helvetica, Arial, sans-serif">']
    s.append(f'<rect x="0" y="0" width="{W*SCALE+2*PAD}" height="{H*SCALE+2*PAD}" fill="white"/>')
    s.append(f'<text x="{PAD}" y="22" font-size="14">Christmas Buddy V1 · PCB 布局规划图 v2（参数化，非 EDA 导出）· '
             f'58×66mm · 上=顶边螺丝柱方向（+Z）</text>')
    s.append(f'<text x="{PAD}" y="36" font-size="10" fill="#777">front=+Y 实线；back/through=虚线；'
             f'坐标：局部 mm，(0,0)=左下；契约见 mech/pcb-layout-prep.json</text>')
    # board outline
    s.append(rect_svg(0, 0, W, H, "#f7f7f7", "#222"))
    # mounting holes
    for hx, hz in ((23, 63), (48, 63)):
        s.append(f'<circle cx="{PAD+hx*SCALE:.1f}" cy="{PAD+(H-hz)*SCALE:.1f}" r="{2.25*SCALE:.1f}" '
                 f'fill="#fff" stroke="#c00" stroke-width="1.5"/>')
        s.append(f'<circle cx="{PAD+hx*SCALE:.1f}" cy="{PAD+(H-hz)*SCALE:.1f}" r="{4.5*SCALE:.1f}" '
                 f'fill="none" stroke="#c00" stroke-dasharray="3,2"/>')
        s.append(f'<text x="{PAD+hx*SCALE:.1f}" y="{PAD+(H-hz)*SCALE+3:.1f}" font-size="8" fill="#c00" '
                 f'text-anchor="middle">M2.5 CSK</text>')
    # bottom slot band
    s.append(rect_svg(0, 0, W, 2.0, "#ffe9c9", "#e6a23c", dash="4,2", label="底座插槽区（禁器件）", fs=8))
    # antenna keepout
    s.append(rect_svg(0, 58, 18, 8, "#ffd9d9", "#d0021b", dash="5,3", label="ESP32 天线 Keepout（禁铜/器件）", fs=8))
    # zones
    for z in PREP["zones"]:
        x, x2, zb, zt = z["rect"]
        side = z.get("side", "front")
        dash = None if side == "front" else "5,3"
        fill = "#dcefff" if side == "front" else "#eef4ff"
        label = z["name"] + "｜" + ",".join(z["refs"][:6]) + ("…" if len(z["refs"]) > 6 else "")
        s.append(rect_svg(x, zb, x2 - x, zt - zb, fill, "#4a90d9", dash=dash, label=label, fs=8.5))
    # mic acoustic hole marker
    s.append(f'<circle cx="{PAD+53*SCALE:.1f}" cy="{PAD+(H-60)*SCALE:.1f}" r="{1.1*SCALE:.1f}" '
             f'fill="#fff" stroke="#d0021b" stroke-width="1.2"/>')
    s.append(f'<text x="{PAD+53*SCALE:.1f}" y="{PAD+(H-60)*SCALE-8:.1f}" font-size="8" fill="#d0021b" '
             f'text-anchor="middle">声孔 Ø2.2</text>')
    s.append('</svg>')
    (OUT / "pcb-floorplan.svg").write_text("\n".join(s) + "\n", encoding="utf-8")

    md = ["# PCB 布局规划坐标表（B7 契约版）", "",
          "来源 `mech/pcb-layout-prep.json` v2；图为 `pcb-floorplan.svg`。局部坐标 (0,0)=左下，mm。", "",
          "| 区块 | 位号 | 局部矩形 [x1,x2,z1,z2] | 面 | 说明 |", "|---|---|---|---|---|"]
    for z in PREP["zones"]:
        md.append(f"| {z['name']} | {','.join(z['refs'])} | {z['rect']} | {z.get('side','front')} | {z['note'][:60]} |")
    md += ["", "## 安装契约", "",
           f"- 顶边：{(23,63)}、{(48,63)} M2.5 沉头（孔 Ø2.2，沉头 Ø4.5×90°），背塑料柱 Ø5×6",
           "- 底边：插入底座槽（2.0mm vs 1.6+0.4 公差——临界，打印轮冻结）；z_local 0–2 禁器件",
           "- 四角螺丝假设（B6 版 prep）已作废；mech_params.pcb.mount_holes 已同步"]
    (OUT / "pcb-floorplan.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"floorplan → {OUT/'pcb-floorplan.svg'} + .md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
