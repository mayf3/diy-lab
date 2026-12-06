#!/usr/bin/env python3
"""生成唯一的逐位号选型表（P0 交付 3）。

数据来源（全部可追溯）：
- netlist.json devices：位号 / 型号 / kind（逻辑真相）
- eda/designator-map.json：位号 ↔ BOM 项 / 物料分类（受控映射）
- eda/sourcing-verified.json：#47 的嘉立创 SMT 真实库存检索（C 号 + stock + base/expand）
- eda/component-selection.json：#45 云库检索（C 号 + 封装 + 3D）
- eda/pad-map.json / pad-map-v2.json：物理焊盘映射状态

输出：
- eda/selection-table-v2.json（机器）与 .md（人读）
- eda/bom-coverage.json（BOM↔位号覆盖缺口：如 B21 无位号）

状态语义（不混淆）：
- ready：有唯一 C 号且有 stock 证据（或 stock 未核但显式标记）
- blocked_stock：有 C 号但真实库存 0
- blocked_c：无已验证 C 号（bom 待核）
- blocked_value：值待计算（分压/电感等）
- blocked_mapping：位号无法映射到物理焊盘（如 U1 BCM 名）
- external / dnp / mechanical / custom_jumper / service：非板载贴片采购
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
EDA = BASE / "eda"


def load(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def manufacturer_from_url(url: str | None) -> str | None:
    if not url:
        return None
    match = re.search(r"/product-detail/[^/]*?_([a-z0-9-]+)-[a-z0-9-]+_C\d+\.html", url)
    if not match:
        return None
    slug = match.group(1)
    return " ".join(part.capitalize() for part in slug.split("-"))


ALIASES = {
    "B20-R5K1": "B20-5.1k", "B20-R100K": "B20-100k", "B20-R10K": "B20-10k",
    "B20-C1U": "B20-1uF", "B20-C100N": "B20-100nF",
    "B17-2P": "J4", "B17-4P": "B17",
}


def stock_entry(sourcing: dict, ref: str, bom_id: str | None) -> dict | None:
    verified = sourcing.get("verified") or {}
    keys = [ref, bom_id, ALIASES.get(bom_id)]
    for key in keys:
        if key and key in verified:
            return verified[key]
    return None


def hold_reason(sourcing: dict, bom_id: str | None) -> str | None:
    returns = sourcing.get("hold") or {}
    if bom_id:
        return returns.get(bom_id) or returns.get((bom_id or "").split("-")[0])
    return None


def cloud_entry(selection: dict, bom_id: str | None) -> dict | None:
    parts = selection.get("parts") or {}
    if not bom_id:
        return None
    for key in (bom_id, bom_id.split("-")[0]):
        if key in parts:
            return parts[key]
        for k, v in parts.items():
            if k.startswith(key + "-") or key.startswith(k + "-"):
                return v
    return None


def classify(entry: dict, sourcing: dict, selection: dict, padmap: dict, snapshot: dict) -> dict:
    ref = entry["ref"]
    mapping = entry["mapping"]
    kind = mapping.get("class", "unknown")
    bom_id = mapping.get("bom")
    stock = stock_entry(sourcing, ref, bom_id)
    cloud = cloud_entry(selection, bom_id)
    override = mapping.get("c_override")

    result = {
        "ref": ref, "part": entry["part"], "class": kind, "bom_id": bom_id,
        "mpn": mapping.get("mpn") or entry["part"],
        "manufacturer": manufacturer_from_url((stock or {}).get("url")),
        "c_number": None, "stock": None, "stock_url": None, "datasheet": None,
        "library": None, "alternates": [], "symbol": None, "footprint": None,
        "pad_status": (padmap.get("devices", {}).get(ref) or {}).get("status", "unknown"),
        "source": [], "blockers": [], "status": "ready",
    }
    hold_text = hold_reason(sourcing, bom_id)
    if hold_text and "库存 0" in hold_text:
        result["blockers"].append("#47 SMT 库存=0：" + hold_text[:80])
    if override:
        result["c_number"] = override
        result["source"].append("位号级 C 覆盖（designator-map，带理由）")
    if stock and not override:
        result["c_number"] = stock.get("c_number")
        result["stock"] = stock.get("stock")
        result["library"] = stock.get("library")
        result["source"].append("#47 SMT 库存检索")
        if stock.get("stock") == 0:
            result["blockers"].append("真实库存为 0")
    if cloud and cloud.get("chosen") and not override:
        chosen = cloud["chosen"]
        result["symbol"] = chosen.get("symbol")
        result["footprint"] = chosen.get("footprint")
        result["source"].append("#45 云库检索")
        cloud_c = chosen.get("supplierId")
        if cloud_c and cloud_c != result["c_number"]:
            result["alternates"].append({
                "c_number": cloud_c,
                "source": "嘉立创客户端云库（贴片库编号）",
                "note": ("与 #47 SMT 库存编号不同：云库存在 ≠ 有库存" if result["c_number"]
                         else "仅云库存在，库存未核"),
                "stock": None,
            })
            if not result["c_number"]:
                result["c_number"] = cloud_c
    # 位号级 footprint/symbol 覆盖优先于云库旧检索（J10 旧 2P 证据不得再显示）
    if mapping.get("footprint_override"):
        result["footprint"] = mapping["footprint_override"]
    if mapping.get("symbol_override"):
        result["symbol"] = mapping["symbol_override"]
    # 查询日库存快照（LCSC/JLC，按 C 号；未采购/未下单）
    snap = (snapshot.get("parts") or {}).get(result["c_number"] or "")
    if snap:
        result["stock"] = snap.get("stock")
        result["stock_url"] = snap.get("url")
        result["datasheet"] = snap.get("datasheet") or snap.get("url")
        result["package"] = snap.get("package")
        if not result["footprint"]:
            result["footprint"] = snap.get("package")
        if result["stock"] == 0:
            result["blockers"].append("查询日库存为 0")
        else:
            # 旧 #47 检索的“库存 0”若已被查询日快照推翻，不得继续阻塞
            result["blockers"] = [b for b in result["blockers"]
                                  if "库存=0" not in b and "库存 0" not in b]
    # 状态裁决
    if mapping.get("dnp") or kind.endswith("_dnp") or kind == "dnp":
        result["status"] = "dnp"
        result["blockers"].append("V1 不贴装（DNP），保留焊盘/方案")
    elif kind in {"external", "external_module", "external_power", "mechanical", "consumable",
                  "cable", "pcb_fab", "smt_service"}:
        result["status"] = "external" if kind.startswith("external") else kind
    elif kind in {"custom_jumper"}:
        result["status"] = "custom_jumper"
        result["blockers"].append("自绘桥接/接地带：由 PCB 焊盘与走线实现，不采购")
    elif kind.endswith("_missing_ref"):
        result["status"] = "blocked_mapping"
        result["blockers"].append("BOM 有、原理图无位号：需补符号并重导出网表")
    elif mapping.get("note", "").startswith("电感值"):
        result["status"] = "blocked_value"
        result["blockers"].append("电感值/饱和电流待 datasheet 公式核定")
    elif "（值待计算）" in result["mpn"]:
        result["status"] = "blocked_value"
        result["blockers"].append("反馈分压值待计算，封装可先占位")
    elif result["stock"] == 0 or any("库存=0" in b for b in result["blockers"]):
        result["status"] = "blocked_stock"
    elif result["c_number"] and result["stock"] is not None:
        result["status"] = "ready"
    elif override:
        result["status"] = "ready_stock_unverified"
        result["blockers"].append("位号级覆盖 C 号；真实库存/价格未核")
    elif not result["c_number"]:
        result["status"] = "blocked_c"
        result["blockers"].append("无已验证 C 号（不得编造）")
    elif result["stock"] is None:
        result["status"] = "ready_stock_unverified"
        result["blockers"].append("C 号来自云库；真实库存/价格未核")
    return result


def bom_coverage(rows: list[dict], map_data: dict) -> dict:
    designator_boms = {e.get("bom") for e in map_data["entries"].values() if e.get("bom")}
    classified = set((map_data.get("bom_only") or {}).keys())
    prefixes = {b.split("-")[0] for b in designator_boms if b}
    missing = []
    for row in rows:
        rid = row["id"]
        if (rid in designator_boms or rid in prefixes or rid in classified
                or any(b.startswith(rid + "-") for b in designator_boms)
                or any(rid.startswith(b + "-") for b in designator_boms)):
            continue
        info = (map_data.get("bom_only") or {}).get(rid, {})
        missing.append({
            "bom_id": rid, "spec": row.get("型号或规格", ""), "status": row.get("采购状态"),
            "class": info.get("class", "unmapped"),
            "note": info.get("note", "无对应位号/分类，需人工确认"),
        })
    return {"schema": "cbu-bom-coverage/1.0", "checked_on": date.today().isoformat(),
            "bom_without_designator": missing,
            "designator_without_bom": sorted(
                ref for ref, e in map_data["entries"].items()
                if not e.get("bom") and e.get("class") not in {"custom_jumper"})}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv[1:])
    netlist = load(EDA / "netlist.json", {})
    mapping = load(EDA / "designator-map.json", {})
    sourcing = load(EDA / "sourcing-verified.json", {})
    selection = load(EDA / "component-selection.json", {})
    snapshot = load(EDA / "stock-snapshot-20261129.json", {})
    padmap_raw = load(EDA / "pad-map-v2.json") or load(EDA / "pad-map.json", {})
    if isinstance(padmap_raw.get("devices"), list):
        padmap = {"devices": {d["ref"]: d for d in padmap_raw["devices"]}}
    else:
        padmap = padmap_raw
    rows = list(csv.DictReader((BASE / "bom.csv").read_text(encoding="utf-8").splitlines()))

    entries = mapping.get("entries", {})
    table = []
    for dev in netlist.get("devices", []):
        ref = dev["ref"]
        entry = {"ref": ref, "part": dev["part"],
                 "mapping": entries.get(ref, {"bom": None, "class": "unmapped"})}
        table.append(classify(entry, sourcing, selection, padmap, snapshot))

    counts = {}
    for item in table:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    coverage = bom_coverage(rows, mapping)
    out = {
        "schema": "cbu-selection-table/2.0",
        "generated_on": date.today().isoformat(),
        "rule": ("每行必须能回答：位号/型号/C 号/库存/封装/焊盘映射/阻塞原因；"
                 "云库存在与真实库存分开记录；不得编造 C 号。"),
        "counts": counts,
        "designators": table,
        "bom_coverage": coverage,
    }
    target = EDA / "selection-table-v2.json"
    md = EDA / "selection-table-v2.md"
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        print(("PASS" if current == text else "FAIL") + f" selection-table: {len(table)} 位号")
        return 0 if current == text else 1
    target.write_text(text, encoding="utf-8")
    lines = ["# Christmas Buddy 逐位号选型表 v2（生成文件，勿手改）", "",
             f"生成于 {out['generated_on']}；位号 {len(table)}；状态统计：{json.dumps(counts, ensure_ascii=False)}", "",
             "| 位号 | 型号 | 类别 | C 号 | 库存 | 封装 | 焊盘映射 | 状态 | 数据手册 | 阻塞 |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for item in table:
        lines.append("| " + " | ".join([
            item["ref"], item["mpn"][:36], item["class"], item["c_number"] or "—",
            "—" if item["stock"] is None else str(item["stock"]),
            (item["footprint"] or "—")[:28], item["pad_status"], item["status"],
            (item["datasheet"] or "—")[:60], "；".join(item["blockers"])[:60] or "—"]) + " |")
    lines += ["", "## BOM 项无对应位号/分类", ""]
    for item in coverage["bom_without_designator"]:
        lines.append(f"- {item['bom_id']}（{item['class']}）：{item['note']}")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[{'PASS' if not coverage['bom_without_designator'] else 'FAIL'}] "
          f"selection-table: {len(table)} 位号 {json.dumps(counts, ensure_ascii=False)}；"
          f"BOM 缺口 {len(coverage['bom_without_designator'])}")
    for item in table:
        if item["status"].startswith("blocked"):
            print(f"  {item['ref']}: {item['status']} — {'；'.join(item['blockers'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv))
