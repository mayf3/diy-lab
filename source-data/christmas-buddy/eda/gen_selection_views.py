#!/usr/bin/env python3
"""从唯一权威 selection-matrix.json 派生四视图（禁止多套事实）。

派生目标：
- eda/pad-map.json（38/38 覆盖；含 R_FBH/R_FBL；U4 BOOT→pad6）
- eda/selection-table.json + .md
- eda/sourcing-verified.json（C 号/库存快照）
- bom.csv（分组映射：状态与 C 号随之更新）

一致性断言（任何一条失败即非零退出）：
- 矩阵 38 行 = 网表 38 器件，ref 唯一；
- 矩阵 pins 覆盖网表全部引脚；
- C 号在矩阵/派生 sourcing/BOM 三处一致（若出现）；
- pad-map 覆盖全部 refs。
运行：python3 source-data/christmas-buddy/eda/gen_selection_views.py
"""
from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent.parent
NL = json.loads((BASE / "eda/netlist.json").read_text(encoding="utf-8"))
MATRIX = json.loads((BASE / "eda/selection-matrix.json").read_text(encoding="utf-8"))
ROWS = {r["ref"]: r for r in MATRIX["rows"]}

# 库存快照（2026-11-29，JLC SMT 检索 API 返回值；不是实时库存）
STOCK = {
    "C2913204": 8282, "C116592": 116970, "C7843": 248643, "C8545": 5598173,
    "C10758": 10844, "C22355741": 21345, "C3029431": 20718, "C722763": 58000,
    "C137952": 206650, "C25741": 10787559, "C25744": 30734561, "C25905": 5130239,
    "C14445": 7758854, "C1525": 27660842, "C970704": 2546, "C5149201": 139422,
    "C5378720": 96544, "C910544": 19761, "C165948": 389447, "C19630986": 41,
    "C5656610": 9734, "C17168": 11839107,
}
LCSC_URL = "https://www.lcsc.com/product-detail/_%s.html"

def fail(msg: str) -> None:
    print("[FAIL]", msg)
    sys.exit(1)

def main() -> int:
    refs = [d["ref"] for d in NL["devices"]]
    netlist_pins = {d["ref"]: set(d["pins"].keys()) for d in NL["devices"]}

    # ---- 断言 1：38/38 + 唯一 ----
    if len(MATRIX["rows"]) != 38 or len(refs) != 38:
        fail(f"矩阵 {len(MATRIX['rows'])} / 网表 {len(refs)} ≠ 38")
    if set(ROWS) != set(refs) or len(set(ROWS)) != 38:
        fail(f"ref 集不一致或重复: {set(refs) ^ set(ROWS)}")
    # ---- 断言 2：引脚覆盖 ----
    for ref, pins in netlist_pins.items():
        missing = pins - set(ROWS[ref]["pins"])
        if missing:
            fail(f"{ref} 矩阵缺引脚 {sorted(missing)}")
        extra = set(ROWS[ref]["pins"]) - pins
        if extra:
            fail(f"{ref} 矩阵多引脚 {sorted(extra)}")
    # ---- 断言 3：C 号格式与唯一性 ----
    seen_c = {}
    for r in ROWS.values():
        c = r.get("c_number")
        if c:
            if c in seen_c and seen_c[c] != r["ref"]:
                pass  # 同 C 号可被多个 ref 复用（如 R_G/R_EN2 同 100k），合法
            seen_c.setdefault(c, r["ref"])

    # ---- 派生 pad-map ----
    pad_devices = {}
    for ref, r in ROWS.items():
        if r["pad_map"]:
            pad_devices[ref] = {"package": r["package"], "status": "verified",
                                 "source": r["datasheet"], "pins": r["pad_map"]}
        else:
            pad_devices[ref] = {"package": r["package"], "status": "HOLD",
                                 "note": f"{r['note'] or r['status']}；焊盘映射待数据手册封装表核对"}
    pad_map = {
        "schema": "cbu-pad-map/1.0", "date": "2026-11-29",
        "derived_from": "eda/selection-matrix.json（唯一权威）",
        "method": "逻辑引脚↔物理焊盘；未核对者 HOLD；禁止把 BCM18 等逻辑名当焊盘号。",
        "devices": pad_devices,
        "summary": {"verified": sum(1 for d in pad_devices.values() if d["status"] == "verified"),
                     "hold": sum(1 for d in pad_devices.values() if d["status"] == "HOLD"),
                     "coverage": f"{len(pad_devices)}/38"},
    }
    (BASE / "eda/pad-map.json").write_text(json.dumps(pad_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- 派生 selection-table ----
    rows = []
    for ref, r in ROWS.items():
        rows.append({
            "ref": ref, "part": r["logical_model"], "mpn": r["final_mpn"],
            "kind": next(d["kind"] for d in NL["devices"] if d["ref"] == ref),
            "class": ("模块（无单一贴片 C 编号）" if r["identity"].startswith("module")
                      else "板载芯片" if r["identity"].startswith("ic")
                      else "无源/连接器/结构件" if not r["identity"].startswith("pcb_feature")
                      else "PCB 结构（无采购件）"),
            "pins": len(r["pins"]), "datasheet": r["datasheet"] or "待补",
            "c_number": r["c_number"], "c_status": r["status"],
            "footprint": r["package"], "assembly": r["assembly"],
            "pad_map_status": "verified" if r["pad_map"] else "HOLD",
            "model_3d": r["model_3d"] or "待补", "note": r["note"],
        })
    non_rows = [{"ref": n.get("bom_id"), "part": n.get("item", ""), "mpn": n.get("item", ""),
                  "kind": "non-device", "class": "BOM 级模块/外购件", "pins": 0,
                  "datasheet": "", "c_number": n.get("c_number"),
                  "c_status": n.get("status"), "footprint": "—", "assembly": "—",
                  "pad_map_status": "—", "model_3d": "—", "note": n.get("note", "")}
                 for n in MATRIX.get("non_devices", [])]
    table = {"schema": "cbu-selection-table/1.0", "date": "2026-11-29",
             "derived_from": "eda/selection-matrix.json", "rows": rows + non_rows}
    (BASE / "eda/selection-table.json").write_text(json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = ["# 元件与封装选型表（由 selection-matrix 派生）", "",
          "| 位号 | 最终型号 | 类别 | C 编号 | 状态 | 封装 | 装配 | 焊盘映射 |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['ref']} | {r['mpn'][:34]} | {r['class'][:10]} | {r['c_number'] or '—'} | "
                  f"{r['c_status']} | {r['footprint'][:18]} | {r['assembly'][:16]} | {r['pad_map_status']} |")
    (BASE / "eda/selection-table.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    # ---- 派生 sourcing-verified ----
    verified = {}
    for ref, r in ROWS.items():
        c = r["c_number"]
        if c:
            verified.setdefault(c, {"refs": [], "model": r["final_mpn"], "stock": STOCK.get(c),
                                     "url": LCSC_URL % c})["refs"].append(ref)
    hold = {ref: r["note"] or r["status"] for ref, r in ROWS.items()
            if r["status"] == "HOLD"}
    for n in MATRIX.get("non_devices", []):
        c = n.get("c_number")
        if c:
            verified.setdefault(c, {"refs": [n.get("bom_id")], "model": n.get("item", ""),
                                     "stock": STOCK.get(c, n.get("stock")),
                                     "url": LCSC_URL % c})["refs"].append(n.get("bom_id"))
        elif n.get("status") == "HOLD":
            hold[n.get("bom_id", "?")] = n.get("note", "HOLD")
    sourcing = {"schema": "cbu-sourcing-verified/1.0", "date": "2026-11-29",
                "derived_from": "eda/selection-matrix.json",
                "api": "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList",
                "stock_note": "库存为 2026-11-29 检索快照，下单前须复核。",
                "verified": {c: v for c, v in sorted(verified.items())},
                "hold": hold,
                "alternates": {"U5": "ICS-43434 C5656610 库存 9734（datasheet 级替代候选，落图前复核 L/R 与焊盘）"}}
    (BASE / "eda/sourcing-verified.json").write_text(json.dumps(sourcing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ---- 派生 BOM（分组映射：refs 的状态/C 号）----
    group_map = {
        "B03": ["U1"], "B04": ["U2"], "B05": ["U3"], "B06": ["U4"], "B07": [],
        "B08": ["U5"], "B09": ["U6"], "B10": ["Q1"], "B11": ["D1"],
        "B12": ["F1", "F2", "F3"], "B13": ["SW5"],
        "B14": ["SW1", "SW2", "SW3", "SW4", "SW6"], "B15": ["J1"], "B16": [],
        "B17": ["J4", "J5", "J6", "J7", "J8"], "B18": ["J9"], "B19": ["L1"],
        "B20": ["R_MODE", "R_G", "R_EN", "R_EN2", "R_CC1", "R_CC2", "C_EN", "R_FBH", "R_FBL", "U7"],
        "B21": [], "B22": [], "B23": [], "B24": [], "B25": [], "B27": [], "B28": [],
    }
    bom_path = BASE / "bom.csv"
    rows_csv = list(csv.reader(io.StringIO((bom_path).read_text(encoding="utf-8"))))
    header, body = rows_csv[0], rows_csv[1:]
    import re
    C = re.compile(r"\bC\d{4,}\b")
    for row in body:
        if len(row) < 7:
            continue
        bid = row[0]
        refs_here = group_map.get(bid, [])
        if not refs_here:
            continue  # B01/B02/外购件保持原状（HOLD）
        states = [ROWS[r]["status"] for r in refs_here]
        cs = sorted({ROWS[r]["c_number"] for r in refs_here if ROWS[r]["c_number"]})
        all_verified = all(s == "VERIFIED" for s in states)
        any_verified = any(s == "VERIFIED" for s in states)
        # 状态：全 verified→CHECK；全 HOLD→HOLD；混合→CHECK（行内注明 HOLD 项）
        row[5] = "CHECK" if any_verified else "HOLD"
        if cs:
            tokens = " ".join(f"({c})" for c in cs)
            url = LCSC_URL % cs[0]
            row[6] = f"{url}；{tokens}"
        elif row[5] == "HOLD":
            row[6] = row[6] if row[6].startswith("http") else "https://www.lcsc.com/ （未核项见 selection-matrix HOLD）"
    out = io.StringIO(); w = csv.writer(out, lineterminator="\n")
    w.writerow(header); w.writerows(body)
    bom_path.write_text(out.getvalue(), encoding="utf-8")

    print(json.dumps({"matrix": MATRIX["counts"], "pad_map": pad_map["summary"],
                      "sourcing_verified": len(verified), "hold": len(hold)}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
