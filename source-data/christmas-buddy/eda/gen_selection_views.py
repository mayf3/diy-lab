#!/usr/bin/env python3
"""从唯一权威 selection-matrix.json 派生四视图 + BOM（v0.4；动态器件数）。

规则（PR #48 Review 修复）：
- 数量从 netlist 动态推导（禁止硬编码 38/150）。
- BOM 混组拆分（#4730129450）：组成员全 VERIFIED → CHECK 行；存在未核验成员 → 该成员
  进入独立 `<组>H` HOLD 行（明确列出 ref 与原因），已验证成员留在主行——不得隐藏。
- 全部派生关系由矩阵 bom_groups 驱动（单一权威）。
运行：python3 source-data/christmas-buddy/eda/gen_selection_views.py
"""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sys
from pathlib import Path

BASE = Path(os.environ.get("CBU_BASE", Path(__file__).parent.parent))
NL = json.loads((BASE / "eda/netlist.json").read_text(encoding="utf-8"))
MATRIX = json.loads((BASE / "eda/selection-matrix.json").read_text(encoding="utf-8"))
ROWS = {r["ref"]: r for r in MATRIX["rows"]}
GROUPS = MATRIX["bom_groups"]

STOCK = {
 "C2913204": 8282, "C116592": 116970, "C7843": 248643, "C8545": 5598173, "C10758": 10844,
 "C22355741": 21345, "C3029431": 20718, "C722763": 58000, "C137952": 206650, "C25741": 10787559,
 "C25744": 30734561, "C25905": 5130239, "C14445": 7758854, "C1525": 27660842, "C970704": 2546,
 "C5149201": 139422, "C5378720": 96544, "C910544": 19761, "C165948": 389447, "C19630986": 41,
 "C5656610": 9734, "C17168": 11839107, "C6119932": 57616, "C109314": 16907, "C25779": 1920193,
 "C131394": 8983740, "C207840": 15175, "C70170": 3052, "C70078": 9702, "C53055320": 20911, "C722765": 840, "C5656610": 8960, "C318884": 558579, "C135363": 3392,
}
LCSC = "https://www.lcsc.com/product-detail/_%s.html"
C_RE = re.compile(r"\bC\d{4,}\b")

def fail(msg: str) -> None:
    print("[FAIL]", msg); sys.exit(1)

def main() -> int:
    refs = [d["ref"] for d in NL["devices"]]
    if set(ROWS) != set(refs) or len(ROWS) != len(refs):
        fail(f"矩阵 {len(ROWS)} ≠ 网表 {len(refs)} 或 ref 集不一致: {set(refs) ^ set(ROWS)}")
    for d in NL["devices"]:
        if set(d["pins"]) != set(ROWS[d["ref"]]["pins"]):
            fail(f"{d['ref']} 引脚集不一致")

    # pad-map（动态覆盖）
    pad_devices = {}
    for ref, r in ROWS.items():
        if r["pad_map"]:
            pad_devices[ref] = {"package": r["package"], "status": "verified",
                                 "source": r["datasheet"], "pins": r["pad_map"]}
        else:
            pad_devices[ref] = {"package": r["package"], "status": "HOLD",
                                 "note": f"{r['note'] or r['status']}；焊盘映射待数据手册封装表核对"}
    pad = {"schema": "cbu-pad-map/1.1", "date": "2026-11-29",
            "derived_from": "eda/selection-matrix.json（唯一权威）",
            "method": "逻辑引脚↔物理焊盘；未核对者 HOLD；禁止把 BCM18 等逻辑名当焊盘号。",
            "devices": pad_devices,
            "summary": {"verified": sum(1 for v in pad_devices.values() if v["status"] == "verified"),
                         "hold": sum(1 for v in pad_devices.values() if v["status"] == "HOLD"),
                         "coverage": f"{len(pad_devices)}/{len(refs)}"}}
    (BASE / "eda/pad-map.json").write_text(json.dumps(pad, ensure_ascii=False, indent=2) + "\n")

    # selection-table（含五维状态与 non_devices）
    rows = []
    for ref, r in ROWS.items():
        rows.append({"ref": ref, "part": r["logical_model"], "mpn": r["final_mpn"],
                      "class": ("模块（无单一贴片 C 编号）" if r["identity"].startswith("module")
                                else "板载芯片" if r["identity"].startswith("ic")
                                else "PCB 结构（无采购件）" if r["identity"].startswith("pcb_feature")
                                else "无源/连接器/结构件"),
                      "pins": len(r["pins"]), "datasheet": r["datasheet"] or "待补",
                      "c_number": r["c_number"], "c_status": r["status"],
                      "footprint": r["package"], "assembly": r["assembly"],
                      "pad_map_status": "verified" if r["pad_map"] else "HOLD",
                      "statuses": r.get("statuses", {}),
                      "model_3d": r["model_3d"] or "待补", "note": r["note"]})
    non_rows = [{"ref": n.get("bom_id"), "part": n.get("item", ""), "mpn": n.get("item", ""),
                  "class": "BOM 级模块/外购件", "pins": 0, "datasheet": "",
                  "c_number": n.get("c_number"), "c_status": n.get("status"),
                  "footprint": "—", "assembly": "—", "pad_map_status": "—",
                  "statuses": {"procurement": n.get("status"), "pinmap": "NOT_APPLICABLE",
                                "footprint_geom": "NOT_APPLICABLE", "model_3d": "NOT_APPLICABLE",
                                "assembly": "NOT_APPLICABLE"},
                  "model_3d": "—", "note": n.get("note", "")}
                 for n in MATRIX.get("non_devices", [])]
    table = {"schema": "cbu-selection-table/1.1", "date": "2026-11-29",
              "derived_from": "eda/selection-matrix.json", "rows": rows + non_rows}
    (BASE / "eda/selection-table.json").write_text(json.dumps(table, ensure_ascii=False, indent=2) + "\n")

    # sourcing（ref 级关联）
    verified = {}
    for ref, r in ROWS.items():
        if r["c_number"]:
            verified.setdefault(r["c_number"], {"refs": [], "model": r["final_mpn"],
                                                  "stock": STOCK.get(r["c_number"]),
                                                  "url": LCSC % r["c_number"]})["refs"].append(ref)
    for n in MATRIX.get("non_devices", []):
        c = n.get("c_number")
        if c:
            verified.setdefault(c, {"refs": [], "model": n.get("item", ""),
                                      "stock": STOCK.get(c), "url": LCSC % c})["refs"].append(n.get("bom_id"))
    hold = {ref: (r["note"] or r["status"]) for ref, r in ROWS.items() if r["status"] == "HOLD"}
    sourcing = {"schema": "cbu-sourcing-verified/1.1", "date": "2026-11-29",
                 "derived_from": "eda/selection-matrix.json",
                 "api": "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList",
                 "stock_note": "库存为 2026-11-29 检索快照，下单前须复核。",
                 "verified": {c: v for c, v in sorted(verified.items())},
                 "hold": hold,
                 "alternates": {"U5": "ICS-43434 C5656610 库存 9734（datasheet 级替代候选，落图前复核 L/R 与焊盘）"}}
    (BASE / "eda/sourcing-verified.json").write_text(json.dumps(sourcing, ensure_ascii=False, indent=2) + "\n")

    # BOM：按 bom_groups 动态生成/更新（混组拆分）
    bom_path = BASE / "bom.csv"
    header = ["id", "类别", "材料", "型号或规格", "数量", "采购状态", "采购链接或来源"]
    existing = list(csv.reader(io.StringIO(bom_path.read_text(encoding="utf-8"))))
    body = existing[1:]
    by_id = {r[0]: r for r in body if len(r) >= 7}

    def c_tokens(cs):
        return " ".join(f"({c})" for c in sorted(cs))

    def hold_desc(refs_h):
        return "；".join(f"{h}:{ROWS[h]['note'][:30] or 'HOLD'}" for h in refs_h)[:400]

    changed, added = [], []
    for bid, refs_g in GROUPS.items():
        if not refs_g:
            continue
        ver = [r for r in refs_g if ROWS[r]["status"] == "VERIFIED"]
        holdm = [r for r in refs_g if ROWS[r]["status"] == "HOLD"]
        if bid in by_id:
            row = by_id[bid]
        else:
            row = [bid, "被动", "新增加工件", "", "1", "HOLD", ""]
            body.append(row); by_id[bid] = row; added.append(bid)
        if ver:
            cs = {ROWS[r]["c_number"] for r in ver if ROWS[r]["c_number"]}
            row[3] = "含 " + "、".join(ver)[:80] + (f"（{c_tokens(cs)}）" if cs else "")
            row[5] = "CHECK"
            row[6] = (LCSC % sorted(cs)[0]) + "；" + c_tokens(cs) if cs else row[6]
        if not ver and holdm:
            row[3] = "未核验组： " + hold_desc(holdm)
            row[5] = "HOLD"
            if not row[6].startswith("https"):
                row[6] = "https://www.lcsc.com/ （未核验项见 selection-matrix HOLD）"
        if ver and holdm:  # 混组拆分：HOLD 成员独立成行（不隐藏）
            hid = bid + "H"
            hrow = by_id.get(hid)
            if hrow is None:
                hrow = [hid, row[1], row[2], "", "1", "HOLD", ""]
                body.append(hrow); added.append(hid)
            hrow[3] = "未核验成员： " + hold_desc(holdm)
            hrow[5] = "HOLD"
            hrow[6] = "https://www.lcsc.com/ （未核验项见 selection-matrix HOLD）"
        changed.append(bid)
    # 清理已不存在的混组拆分行（例如组内 HOLD 成员全部转正后，旧 BxxH 不得残留）
    needed_h = {bid + "H" for bid, refs_g in GROUPS.items()
                if refs_g and any(ROWS[r]["status"] == "VERIFIED" for r in refs_g)
                and any(ROWS[r]["status"] == "HOLD" for r in refs_g)}
    stale_h = {hid for hid in by_id if hid.endswith("H") and hid not in needed_h
               and hid[:-1] in GROUPS}
    if stale_h:
        body[:] = [r for r in body if r[0] not in stale_h]
    out = io.StringIO(); w = csv.writer(out, lineterminator="\n")
    w.writerow(header); w.writerows(body)
    bom_path.write_text(out.getvalue(), encoding="utf-8")

    print(json.dumps({"devices": len(refs), "pins": sum(len(d["pins"]) for d in NL["devices"]),
                       "matrix": {k: v for k, v in MATRIX["counts"].items()},
                       "pad_map": pad["summary"], "bom_groups_updated": len(changed),
                       "bom_rows_added": added}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    sys.exit(main())
