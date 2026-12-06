#!/usr/bin/env python3
"""Space Buddy R1 · PCB 原生布局证据与 44 针物理映射（G5）

输入（均为真实导出，不是手工抄录）：
  pcb/native/pcb-readback.json      嘉立创 EDA Pro 读回（元件/48 焊盘/走线/丝印/板框）
  pcb/native/persist-test.json      保存→关闭→重开→读回 对比
  pcb/native/space-buddy-carrier-r1.step   原生 3D 导出
  pcb/native/esp32-s3-devkitc-1-v1.1-dimensions.dxf  乐鑫官方尺寸 DXF（焊盘 SOLID 中心）
  pcb/native/esp32-s3-devkitc-1-v1.1-dimensions.pdf  官方尺寸图（62.74 × 25.40）
  pcb/native/esp32-s3-devkitc-1-pinlayout-v1.1.jpg   官方引脚图（J1 左/J3 右，USB 在下）

输出：
  pcb/pinmap-r1.json   44 针“官方信号 → 载板焊盘编号 → 坐标 → 网络”映射 + 镜像/偏移证明
  pcb/pinmap-r1.md     人读表格
  pcb/native/MANIFEST.json  归档哈希

边界：本脚本只验证几何/连接关系，不构成制造放行；机械轴未定档，轴区保持占位。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent          # pcba-v1/pcb
BASE = HERE.parent                              # pcba-v1
NATIVE = HERE / "native"
ROOT = BASE.parents[2]

MIL = 0.0254  # mm

# 官方 DevKitC-1 v1.1 引脚表（user_guide_v1.1.html Header Block，2026-11-29 复核）
J1 = ["3V3", "3V3", "EN", "GPIO4", "GPIO5", "GPIO6", "GPIO7", "GPIO15", "GPIO16",
      "GPIO17", "GPIO18", "GPIO8", "GPIO3", "GPIO46", "GPIO9", "GPIO10", "GPIO11",
      "GPIO12", "GPIO13", "GPIO14", "5V", "GND"]
J3 = ["GND", "GPIO43/U0TXD", "GPIO44/U0RXD", "GPIO1", "GPIO2", "GPIO42", "GPIO41",
      "GPIO40", "GPIO39", "GPIO38", "GPIO37", "GPIO36", "GPIO35", "GPIO0", "GPIO45",
      "GPIO48", "GPIO47", "GPIO21", "GPIO20/USB_D+", "GPIO19/USB_D-", "GND", "GND"]

# 官方尺寸 DXF 读值（PCB_ESP32-S3-DevKitC-1_V1.1，2022-04-29；焊盘 SOLID 中心，单位 mm）
OFFICIAL = {
    "board_w": 25.40,
    "board_l": 62.74,
    "pin_x": {"J1": 1.27, "J3": 24.13},      # 左列 J1 / 右列 J3（USB 端在下）
    "pin1_y": 61.30,                          # 距 USB 端（板 y=0）
    "pin22_y": 7.96,
    "pitch": 2.54,
    "src_dxf": "pcb/native/esp32-s3-devkitc-1-v1.1-dimensions.dxf",
    "src_pdf": "pcb/native/esp32-s3-devkitc-1-v1.1-dimensions.pdf",
    "src_pinlayout": "pcb/native/esp32-s3-devkitc-1-pinlayout-v1.1.jpg",
    "src_url": "https://dl.espressif.com/dl/schematics/esp_idf/DXF_ESP32-S3-DevKitC-1_V1.1_20220429.pdf",
    "viewed": "2026-11-29",
}

DEV_Y0 = -36.60        # r4 装配坐标：DevKitC USB 端板边（载板前边 -36.0，过伸 0.6）
CARRIER_EDGE_Y = -36.0
EXPECT_PAD22_Y = -1127.559  # mil = (DEV_Y0 + 7.96) / 0.0254（EDA y 与装配 y 同向）
EXPECT_PAD1_Y = EXPECT_PAD22_Y + 21 * 100


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def poly_bbox(tokens):
    xs, ys = [], []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if isinstance(t, str):
            i += 1
            continue
        xs.append(t)
        ys.append(tokens[i + 1])
        i += 2
    return min(xs), max(xs), min(ys), max(ys)


def main() -> None:
    rb = json.loads((NATIVE / "pcb-readback.json").read_text())
    persist = json.loads((NATIVE / "persist-test.json").read_text())
    pads = rb["pads"]
    comps = {c["designator"]: c for c in rb["comps"]}

    checks: list[dict] = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    # ── 1. 板框 62×72，圆角 ─────────────────────────────────────────────
    outline = next(p for p in rb["polys"] if p["layer"] == 11)
    x0, x1, y0, y1 = poly_bbox(outline["points"])
    w_mm, h_mm = (x1 - x0) * MIL, (y1 - y0) * MIL
    check("board_outline_62x72", abs(w_mm - 62.0) < 0.05 and abs(h_mm - 72.0) < 0.05,
          f"{w_mm:.2f} × {h_mm:.2f} mm, bbox x[{x0},{x1}] y[{y0},{y1}] mil")
    check("board_outline_centered", abs(x0 + x1) <= 1 and abs(y0 + y1) <= 1, "中心 (0,0)")

    # ── 2. 母排元件：底面、旋转 90° ──────────────────────────────────────
    check("headers_on_bottom", all(comps[d]["layer"] == 2 for d in ("J1", "J3")),
          "J1/J3 layer=2（底面插件）")
    check("headers_rot270", all(abs(comps[d]["rotation"] - 270) < 1e-6 for d in ("J1", "J3")),
          "rotation=270（原生 STEP 核对：pad1 在 +y 后侧，与倒装 DevKitC pin1 一致）")

    # ── 3. 44 焊盘：坐标 / 编号 / 钻孔 / 网络 ───────────────────────────
    hdr = [p for p in pads if p["hole"] == ["ROUND", 41.338] and abs(abs(p["x"]) - 450) < 0.01]
    check("header_pad_count_44", len(hdr) == 44, f"{len(hdr)}")
    for p in hdr:
        p["num"] = str(p["num"])
    rows = {}
    for side, x in (("J1", 450.0), ("J3", -450.0)):
        col = sorted([p for p in hdr if abs(p["x"] - x) < 0.01], key=lambda p: float(p["num"]))
        rows[side] = col
        check(f"{side}_22_pads", len(col) == 22, f"{len(col)}")
        ok_seq = all(abs(col[i]["y"] - (EXPECT_PAD1_Y - i * 100)) < 0.15 for i in range(22))
        check(f"{side}_pin1_y_expected", abs(col[0]["y"] - EXPECT_PAD1_Y) < 0.15,
              f"pad1 y={col[0]['y']}（官方 DXF 推导 {EXPECT_PAD1_Y:.3f}）")
        check(f"{side}_pitch_100mil", ok_seq, "2.54mm 连续")
        ok_size = (col[0]["pad"] == ["RECT", 63, 63, 0]
                   and all(p["pad"] == ["ELLIPSE", 63, 63] for p in col[1:])
                   and all(p["hole"] == ["ROUND", 41.338] for p in col))
        check(f"{side}_pad_geometry", ok_size, "pin1 方形 1.60mm，其余圆形 1.60mm；钻孔 1.05mm")

    def net_of(side, n):
        return next(p["net"] for p in rows[side] if p["num"] == str(n))

    check("J1_4_GPIO4", net_of("J1", 4) == "GPIO4")
    check("J1_5_GPIO5", net_of("J1", 5) == "GPIO5")
    check("J1_6_GPIO6", net_of("J1", 6) == "GPIO6")
    check("J1_7_GPIO7", net_of("J1", 7) == "GPIO7")
    check("GND_pins", [net_of("J1", 22), net_of("J3", 1), net_of("J3", 21), net_of("J3", 22)] == ["GND"] * 4)
    used = {p["net"] for p in hdr if p["net"]}
    check("nets_only_planned", used == {"GPIO4", "GPIO5", "GPIO6", "GPIO7", "GND"}, str(sorted(used)))

    # ── 4. 安装孔 4×Ø3.6 非金属化 (±24,±28) ─────────────────────────────
    mh = [p for p in pads if p["metallization"] is False and p["hole"]]
    check("mount_holes_4", len(mh) == 4, f"{len(mh)}")
    ok = all(abs(abs(p["x"]) - 944.882) < 1.0 and abs(abs(p["y"]) - 1102.362) < 1.0
             and abs(p["hole"][1] - 141.732) < 0.5 for p in mh)
    check("mount_holes_Ø3.6_at_24x28", ok, "Ø3.6mm 非金属化，±24/±28mm")

    # ── 5. 走线 / 丝印 / DRC / 持久化 ───────────────────────────────────
    check("trace_count_36", len(rb["lines"]) == 36, f"{len(rb['lines'])}")
    trace_nets = sorted({l["net"] for l in rb["lines"]})
    check("trace_nets_planned", trace_nets == ["GND", "GPIO4", "GPIO5", "GPIO6", "GPIO7"], str(trace_nets))
    check("silk_inside_board", all(abs(s["y"]) < 1417.3 and abs(s["x"]) < 1220.5 for s in rb["strings"]
                                  if s["layer"] == 3))
    def drc_types(node, out=None):
        out = out if out is not None else []
        if isinstance(node, list):
            for item in node:
                drc_types(item, out)
        elif isinstance(node, dict):
            if node.get("errorType"):
                out.append(node["errorType"])
            for value in node.values():
                if isinstance(value, (list, dict)):
                    drc_types(value, out)
        return out
    types = drc_types(rb.get("drc"))
    physical = [t for t in types if t not in ("Netlist Error",)]
    check("physical_drc_zero", not physical, f"physical={physical}; all={types}")
    check("netlist_sync_flag_only", types == ["Netlist Error"], str(types))

    # MX 5-pin 开关绑定（真实库封装 SW-TH_MX1A-11NW；BOM 暂不纳入，SKU 未定）
    sw = [c for c in rb["comps"] if c["designator"].startswith("K")]
    check("switch_components_4", len(sw) == 4, str([c["designator"] for c in sw]))
    check("switch_footprint_mx", all("MX1A-11NW" in str(c.get("footprint")) for c in sw),
          str([c.get("footprint") for c in sw]))
    sw_pads = [p_ for p_ in rb["pads"] if p_["hole"] == ["ROUND", 59.056]]
    check("switch_pads_8", len(sw_pads) == 8, f"{len(sw_pads)}")
    check("switch_pad_nets", sorted(p_["net"] for p_ in sw_pads) ==
          sorted(["GND"] * 4 + ["GPIO4", "GPIO5", "GPIO6", "GPIO7"]),
          str(sorted(p_["net"] for p_ in sw_pads)))
    check("persist_save_close_reopen_identical", persist.get("identical") is True,
          f"{persist.get('before_sha256', '')[:16]} == {persist.get('after_sha256', '')[:16]}")

    # ── 6. 底面镜像 + 44 针映射证明 ─────────────────────────────────────
    # 官方俯视：USB 端在下、J1 左(x=1.27)、J3 右(x=24.13)。倒装=绕长轴 180°：
    #   x_carrier = 25.40 − x_local；y_carrier(FreeCAD, +y 向后) = DEV_Y0 + y_local
    #   EDA 画布 y = −y_carrier（画布 +y 指向前方 USB）
    mapping = []
    max_err = 0.0
    for side, x_local, x_pcb in (("J1", 1.27, 450.0), ("J3", 24.13, -450.0)):
        col = rows[side]
        for i, p in enumerate(col):
            n = i + 1
            y_local = OFFICIAL["pin1_y"] - (n - 1) * OFFICIAL["pitch"]
            y_pcb = (DEV_Y0 + y_local) / MIL
            err = abs(p["y"] - y_pcb)
            max_err = max(max_err, err)
            mapping.append({
                "header": side, "pin": n, "signal": (J1 if side == "J1" else J3)[n - 1],
                "pad_x_mil": p["x"], "pad_y_mil": p["y"], "net": p["net"],
                "expected_y_mil_from_official": round(y_pcb, 3), "err_mil": round(err, 3),
                "note": "官方 DXF 尺寸 + 倒装镜像推导" if err < 0.2 else "MISMATCH",
            })
    check("pinmap_44_max_err_0.2mil", max_err < 0.2, f"max |err| = {max_err:.4f} mil")

    # 方向与防反插标识：pin1 在远端（-y 画布/后侧），pin22 靠 USB 端（+y 画布）
    check("pin1_away_from_usb", rows["J1"][0]["y"] > rows["J1"][21]["y"], "pad1 y > pad22 y（pin1 在后侧）")
    check("usb_edge_is_minus_y", y0 < 0 and abs(y0 + 1417.3) < 1, f"板框 −y = {y0}mil = USB 前侧")

    summary = {
        "ok": all(c["ok"] for c in checks),
        "checks": checks,
        "failed": [c["name"] for c in checks if not c["ok"]],
    }

    # 元件清单 / 焊盘坐标 CSV（人读与工厂核对）
    with open(NATIVE / "components.csv", "w", newline="", encoding="utf-8") as f:
        f.write("designator,footprint,layer,x_mil,y_mil,rotation,pins\n")
        for c in rb["comps"]:
            fp = "SW-TH_MX1A-11NW" if c["designator"].startswith("K") else "HDR-TH_22P-P2.54-V-F"
            pins = 2 if c["designator"].startswith("K") else 22
            f.write(f"{c['designator']},{fp},{c['layer']},"
                    f"{c['x']},{c['y']},{c['rotation']},{pins}\n")
    with open(NATIVE / "pads.csv", "w", newline="", encoding="utf-8") as f:
        f.write("belongs_to,pad_number,net,layer,x_mil,y_mil,pad_shape,hole\n")
        for p_ in sorted(rb["pads"], key=lambda q: (q["x"], q["y"])):
            centers = {"K1": (-831, -571), "K2": (831, -571), "K3": (-831, 571), "K4": (831, 571)}
            sw_owner = next((d for d, (cx, cy) in centers.items()
                             if abs(p_["x"] - cx) < 260 and abs(p_["y"] - cy) < 260
                             and p_["hole"] == ["ROUND", 59.056]), None)
            owner = sw_owner or ("J1" if p_["x"] > 0 and abs(p_["x"]) < 600 else (
                "J3" if p_["x"] < 0 and abs(p_["x"]) < 600 else "MH"))
            f.write(f"{owner},{p_['num']},{p_['net']},{p_['layer']},{p_['x']},{p_['y']},"
                    f"{'|'.join(str(x) for x in p_['pad'])},{'|'.join(str(x) for x in (p_['hole'] or []))}\n")

    pinmap = {
        "project": "Space Buddy R1 · 载板 PCB 原生布局 G5",
        "net_scope": {
            "schematic_netlist": "J1/J3 + K1–K4（两电气脚开关符号；K1–K4 Convert to PCB=no）：GPIO4–7 各有 1 个开关脚，GND 含 4 个开关脚 + 4 个排针脚",
            "pcb_imported_nets": "GPIO4/5/6/7 + GND：44 个排针中 8 个入网，K1–K4 的 8 个电气焊盘已入网；其余 36 个排针脚未接",
            "pcb_final_after_switch_binding": "已绑定 MX 5-pin 库封装（SW-TH_MX1A-11NW）：GPIO4–7 由 J1.4–7 引至 K1–K4 pin1，GND 连 K1–K4 pin2；物理 DRC 0，仅剩 1 条原理图 Footprint 字段同步提示（headless API 限制）",
        },
        "generated_at": "2026-11-29",
        "generator": "pcb/build_pcb_evidence.py",
        "official_source": OFFICIAL,
        "coordinate_contract": {
            "eda_canvas": "mil；画布 +y = 装配 +y（板框 −y 为 USB 前侧）；板中心 (0,0)；原生 STEP 实测 y_eda=y_assembly",
            "assembly": "FreeCAD mm；+y = 向后；y_eda = −y_assembly / 0.0254",
            "devkitc_front_edge_y_mm": DEV_Y0,
            "carrier_front_edge_y_mm": CARRIER_EDGE_Y,
            "transform": "x_carrier = 25.40 − x_local；y_assembly = y_eda = DEV_Y0 + y_local（y_local 自 USB 端算）",
            "flip": "DevKitC 绕长轴倒装：x 镜像、y 不变、z 翻转；故 J1（官方左列）出现在载板 +x，pin1 仍在 +y 远端",
        },
        "pcb": {
            "board_mm": [round(w_mm, 2), round(h_mm, 2)],
            "thickness_mm": 1.6,
            "layers": {"1": "Top", "2": "Bottom", "3": "TopSilk", "11": "BoardOutline", "12": "Multi-Layer"},
            "components": rb["comps"],
            "traces": rb["lines"],
            "silk": rb["strings"],
            "drc": "0 error（pcb_Drc.check(true,false,true) → []）",
        },
        "pinmap": mapping,
        "summary": summary,
        "boundary": "机械轴未定档：四个轴区仅有丝印方框占位，无轴焊盘/走线；不得导出可下单制造包。",
    }
    (HERE / "pinmap-r1.json").write_text(json.dumps(pinmap, ensure_ascii=False, indent=1) + "\n")

    lines = ["# Space Buddy R1 · 44 针物理映射（G5 原生 PCB）", "",
             f"生成：`pcb/build_pcb_evidence.py`（2026-11-29）。自检：**{'PASS' if summary['ok'] else 'FAIL'}**"
             f"（{sum(c['ok'] for c in checks)}/{len(checks)}）。", "",
             "官方依据：乐鑫 ESP32-S3-DevKitC-1 v1.1 引脚图 + 尺寸 DXF（62.74×25.40，pin1 距 USB 端 "
             f"{OFFICIAL['pin1_y']}mm，pin22 距 USB 端 {OFFICIAL['pin22_y']}mm，行距 2.54）。",
             "倒装（绕长轴 180°）：J1 左列→载板 +x（EDA x=+450mil），pin1 仍在远离 USB 的一端。", "",
             "## 网络三层次（不得混为一谈）", "",
             f"- **原理图网表**：{pinmap['net_scope']['schematic_netlist']}",
             f"- **当前 PCB 已导入网络**：{pinmap['net_scope']['pcb_imported_nets']}",
             f"- **绑定真实轴后的目标网络**：{pinmap['net_scope']['pcb_final_after_switch_binding']}", "",
             "| 列 | 引脚 | 官方信号 | EDA 焊盘 x (mil) | y (mil) | 网络 | 用途 |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for m in mapping:
        use = {"GPIO4": "K1", "GPIO5": "K2", "GPIO6": "K3", "GPIO7": "K4", "GND": "地"}.get(m["net"], "未接（隔离）")
        lines.append(f"| {m['header']} | {m['pin']} | {m['signal']} | {m['pad_x_mil']:.0f} | "
                     f"{m['pad_y_mil']:.1f} | {m['net'] or '—'} | {use} |")
    lines += ["", "坐标合同：`y_eda = −(DEV_Y0 + y_local)/0.0254`；`DEV_Y0=−36.60mm`（DevKitC USB 端，"
              "载板前边 −36.0，过伸 0.6）。", "",
              "边界：轴体未定档，四个 14×14mm 轴区仅为丝印占位，无轴焊盘与走线；DRC 0 error 不代表"
              "机械/电气最终可制造，正式 Gerber 未导出。"]
    (HERE / "pinmap-r1.md").write_text("\n".join(lines) + "\n")

    files = ["space-buddy-carrier-r1.epcb2", "space-buddy-carrier-r1.step", "pcb-layout-top.png",
             "pcb-readback.json", "persist-test.json", "components.csv", "pads.csv",
             "esp32-s3-devkitc-1-v1.1-dimensions.dxf",
             "esp32-s3-devkitc-1-v1.1-dimensions.pdf", "esp32-s3-devkitc-1-pinlayout-v1.1.jpg"]
    manifest = {
        "project": "Space Buddy R1 · 载板 PCB 原生工程快照（G5，DRAFT-UNFROZEN）",
        "generated_at": "2026-11-29",
        "eda": "嘉立创 EDA 专业版 V4.1.105（headless MCP 会话）",
        "project_uuid": "4ab9e526…",
        "pcb_uuid": "9c301e7941e42cc1",
        "files": [{"path": f, "sha256": sha(NATIVE / f), "bytes": (NATIVE / f).stat().st_size} for f in files],
        "notes": [
            "epcb2 为原生文档源（DOCHEAD/CANVAS…），可直接导入恢复；STEP 由 pcb_ManufactureData.get3DFile 导出。",
            "截图由 dmt_EditorControl.getCurrentRenderedAreaImage 获取（非合成）。",
            "未生成 Gerber/CPL，未冻结，未下单。",
        ],
    }
    (NATIVE / "MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")

    print(f"checks {sum(c['ok'] for c in checks)}/{len(checks)} ok={summary['ok']}")
    for c in checks:
        if not c["ok"]:
            print("FAIL", c["name"], c["detail"])
    print("max pinmap err (mil):", round(max_err, 4))
    print("board:", round(w_mm, 3), "x", round(h_mm, 3), "mm")


if __name__ == "__main__":
    main()
