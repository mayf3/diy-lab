#!/usr/bin/env python3
"""从真实 R0 PCB 工程记录派生正/反面预览（仅板框+安装孔，无铜无器件）。

不是示意图冒充布局：解析 eda/pcb-r0/PCB1-r0.epcb2 的 BOARD/PAD 行，按 0.1mil=0.00254mm
还原为 58×66mm 板框与 4×Ø2.7mm NPTH；图中明确标注当前覆盖边界。
运行：python3 source-data/christmas-buddy/eda/pcb_r0_preview.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
SRC = HERE / "pcb-r0/PCB1-r0.epcb2"
OUT = HERE / "pcb-r0"
U2MM = 0.00254
SCALE = 10  # px/mm
MARGIN = 40


def records(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        if "||" not in line:
            continue
        head, body = line.split("||", 1)
        try:
            yield json.loads(head), json.loads(body.rstrip("|"))
        except Exception:
            continue


def main() -> int:
    board = pads = None
    for h, b in records(SRC):
        if h.get("type") == "BOARD":
            board = b
        elif h.get("type") == "PAD":
            pads = (pads or []) + [b]
    rect = board["path"][0]
    w_mm, h_mm = rect[3] * U2MM, rect[4] * U2MM
    font = ImageFont.load_default(size=13)
    meta = {"board_mm": [round(w_mm, 2), round(h_mm, 2)], "pads": []}
    W = int(w_mm * SCALE) + MARGIN * 2
    H = int(h_mm * SCALE) + MARGIN * 2 + 40
    for side, bg, label in (("front", (32, 92, 58), "FRONT"),
                             ("back", (24, 64, 44), "BACK (mirror)")):
        img = Image.new("RGB", (W, H), (245, 245, 240))
        d = ImageDraw.Draw(img)
        x0, y0 = MARGIN, MARGIN
        d.rounded_rectangle([x0, y0, x0 + w_mm * SCALE, y0 + h_mm * SCALE],
                             radius=8, fill=bg, outline=(20, 20, 20), width=2)
        for p in pads:
            cx = p["centerX"] * U2MM * SCALE
            cy = p["centerY"] * U2MM * SCALE
            if side == "back":
                cx = w_mm * SCALE - cx
            r = p["hole"]["width"] * U2MM * SCALE / 2
            d.ellipse([x0 + cx - r, y0 + cy - r, x0 + cx + r, y0 + cy + r],
                      fill=(230, 230, 225), outline=(10, 10, 10), width=2)
            if side == "front":
                meta["pads"].append({"num": p["num"], "x_mm": round(p["centerX"] * U2MM, 2),
                                      "y_mm": round(p["centerY"] * U2MM, 2),
                                      "hole_mm": round(p["hole"]["width"] * U2MM, 2)})
        d.text((MARGIN, H - 58), f"{label}  {w_mm:.1f} x {h_mm:.1f} mm", fill=(20, 20, 20), font=font)
        d.text((MARGIN, H - 40), "Real R0 records: outline + 4×NPTH; no copper/components.",
               fill=(60, 60, 60), font=font)
        d.text((MARGIN, H - 22), "Derived from PCB1-r0.epcb2 (0.1mil units).",
               fill=(60, 60, 60), font=font)
        out = OUT / f"preview-{side}.png"
        img.save(out)
        meta[f"preview_{side}"] = str(out.relative_to(HERE))
    (OUT / "preview-meta.json").write_text(
        json.dumps({"schema": "cbu-pcb-preview/1.0", "source": "eda/pcb-r0/PCB1-r0.epcb2",
                     "units": "0.1mil → mm", "scale_px_per_mm": SCALE, **meta},
                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
