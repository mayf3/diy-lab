#!/usr/bin/env python3
"""选型矩阵一致性门禁（v0.4；PR #48 Review #4730129450 / #4730129455 修复）。

设计原则：**按 Ref/BOM ID → MPN/C 编号/封装 的映射逐项比较**，禁止只比较 C 号集合
（交换两个器件的 C 编号必须被拒绝）。数量一律从网表/矩阵动态推导，不硬编码 38/150。

检查层次：
1. 矩阵 ↔ 网表：ref 集、行数、每器件引脚集全等；
2. pad-map：覆盖全部 ref；verified 项的引脚映射逐项等于矩阵；封装一致；HOLD 不得带 pins；
3. selection-table：每 ref 的 C 编号/MPN/封装/引脚数与矩阵逐字段相等；non_devices 行集一致；
4. sourcing-verified：每个 C 号的 ref 关联集与矩阵推导值相等（防交换）；
5. BOM：C 号必须在矩阵内；每一 bom_groups 组的 C 号集合 = 已验证成员 C 集；
   **混组（含 HOLD 成员）必须整组 HOLD 或存在独立 `<id>H` HOLD 行列出未核验成员**
   —— 不得用 any_verified 把 HOLD 器件提升为 CHECK 隐藏；
6. counts：总数/verified/hold/五维 footprint 统计与矩阵实际内容一致。

运行：python3 scripts/check_selection_matrix.py；非零即 FAIL。
"""
from __future__ import annotations

import csv
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
C_RE = re.compile(r"\bC\d{4,}\b")
DIMS = ("procurement", "pinmap", "footprint_geom", "model_3d", "assembly")


def load(root: Path) -> dict:
    base = root / "source-data/christmas-buddy"
    def j(name: str):
        return json.loads((base / name).read_text(encoding="utf-8"))
    return {"base": base, "nl": j("eda/netlist.json"), "matrix": j("eda/selection-matrix.json"),
            "pad": j("eda/pad-map.json"), "table": j("eda/selection-table.json"),
            "sourcing": j("eda/sourcing-verified.json")}


def collect_errors(root: Path) -> list[str]:
    d = load(root)
    nl, matrix, pad, table, sourcing = (d["nl"], d["matrix"], d["pad"],
                                          d["table"], d["sourcing"])
    errors: list[str] = []
    rows = {r["ref"]: r for r in matrix["rows"]}
    refs = [dev["ref"] for dev in nl["devices"]]
    total = len(refs)
    if len(rows) != len(matrix["rows"]):
        errors.append("矩阵存在重复 ref")
    if set(rows) != set(refs):
        errors.append(f"矩阵↔网表 ref 集不一致: {sorted(set(refs) ^ set(rows))}")
    if len(rows) != total:
        errors.append(f"矩阵行数 {len(rows)} != 网表器件数 {total}")

    for dev in nl["devices"]:
        r = rows.get(dev["ref"])
        if r is None:
            continue
        if set(r["pins"]) != set(dev["pins"]):
            errors.append(f"{dev['ref']} 引脚集不一致: {sorted(set(dev['pins']) ^ set(r['pins']))}")
        st = r.get("statuses") or {}
        if set(st) != set(DIMS):
            errors.append(f"{dev['ref']} 五维状态缺项: {sorted(set(DIMS) - set(st))}")
        if r["status"] == "VERIFIED" and not r["c_number"]:
            errors.append(f"{dev['ref']} 标 VERIFIED 但无 C 编号")

    # counts 自洽
    cnt = matrix.get("counts", {})
    stat_verified = sum(1 for r in rows.values() if r["status"] == "VERIFIED")
    stat_hold = sum(1 for r in rows.values() if r["status"] == "HOLD")
    fg_verified = sum(1 for r in rows.values()
                       if (r.get("statuses") or {}).get("footprint_geom") == "VERIFIED")
    for key, actual in (("total", total), ("verified", stat_verified), ("hold", stat_hold),
                         ("footprint_geom_verified", fg_verified)):
        if cnt.get(key) != actual:
            errors.append(f"counts.{key}={cnt.get(key)} 与实际 {actual} 不一致")

    # pad-map
    if set(pad["devices"]) != set(refs):
        errors.append(f"pad-map 覆盖 {len(pad['devices'])}/{total}，"
                       f"差异 {sorted(set(refs) ^ set(pad['devices']))}")
    for ref, r in rows.items():
        p = pad["devices"].get(ref)
        if p is None:
            continue
        if r["pad_map"]:
            if p.get("pins") != r["pad_map"]:
                errors.append(f"{ref} pad-map 引脚映射与矩阵不一致")
            if p.get("package") != r["package"]:
                errors.append(f"{ref} pad-map 封装 {p.get('package')!r} != 矩阵 {r['package']!r}")
        else:
            if p.get("pins"):
                errors.append(f"{ref} 矩阵无 pad_map 但 pad-map 声称映射")
            if p.get("status") != "HOLD":
                errors.append(f"{ref} 无核验映射却非 HOLD")

    # selection-table：ref 级映射逐字段
    trows = {t["ref"]: t for t in table["rows"] if t.get("ref") not in
             {n.get("bom_id") for n in matrix.get("non_devices", [])}}
    for ref, r in rows.items():
        t = trows.get(ref)
        if t is None:
            errors.append(f"selection-table 缺 {ref}")
            continue
        for field, expected in (("c_number", r["c_number"]), ("mpn", r["final_mpn"]),
                                 ("footprint", r["package"]), ("pins", len(r["pins"]))):
            if t.get(field) != expected:
                errors.append(f"{ref} table.{field}={t.get(field)!r} != 矩阵 {expected!r}")
    nd_ids = {n.get("bom_id") for n in matrix.get("non_devices", [])}
    # 非网表 BOM 项逐项比较采购身份（Review #4730386570：不得只比较 ID 集合）
    trows_nd = {t["ref"]: t for t in table["rows"] if t.get("ref") in nd_ids}
    for n in matrix.get("non_devices", []):
        t = trows_nd.get(n.get("bom_id"))
        if t is None:
            errors.append(f"selection-table 缺非网表项 {n.get('bom_id')}")
            continue
        for field, expected in (("c_number", n.get("c_number")),
                                 ("mpn", n.get("item")), ("c_status", n.get("status"))):
            if t.get(field) != expected:
                errors.append(f"{n.get('bom_id')} table.{field}={t.get(field)!r}"
                              f" != 矩阵 {expected!r}（非网表项身份漂移）")
        if (t.get("note") or "") != (n.get("note") or ""):
            errors.append(f"{n.get('bom_id')} table.note 与矩阵不一致（非网表项）")

    # sourcing：C 号 → ref 关联集逐项相等
    expected: dict[str, set] = {}
    for ref, r in rows.items():
        if r["c_number"]:
            expected.setdefault(r["c_number"], set()).add(ref)
    for n in matrix.get("non_devices", []):
        if n.get("c_number"):
            expected.setdefault(n["c_number"], set()).add(n.get("bom_id"))
    actual = {c: set(v.get("refs", [])) for c, v in sourcing["verified"].items()}
    if set(actual) != set(expected):
        errors.append(f"sourcing C 号集漂移: +{sorted(set(actual) - set(expected))} "
                       f"-{sorted(set(expected) - set(actual))}")
    for c in sorted(set(actual) & set(expected)):
        if actual[c] != expected[c]:
            errors.append(f"sourcing {c} ref 关联 {sorted(actual[c])} != {sorted(expected[c])}")
    matrix_cs = set(expected)

    # BOM
    bom_rows = {r["id"]: r for r in csv.DictReader(
        io.StringIO((d["base"] / "bom.csv").read_text(encoding="utf-8")))}
    for rid, row in bom_rows.items():
        for c in C_RE.findall(row.get("采购链接或来源") or ""):
            if c not in matrix_cs:
                errors.append(f"BOM {rid} 含矩阵外 C 号 {c}")
    groups = matrix.get("bom_groups") or {}
    if not groups:
        errors.append("矩阵缺少 bom_groups（BOM 分组单一权威）")
    for bid, members in groups.items():
        b = bom_rows.get(bid)
        if b is None:
            errors.append(f"BOM 缺分组行 {bid}")
            continue
        ver = [m for m in members if rows.get(m, {}).get("status") == "VERIFIED"]
        holdm = [m for m in members if rows.get(m, {}).get("status") == "HOLD"]
        tokens = set(C_RE.findall(b.get("采购链接或来源") or ""))
        expected_cs = {rows[m]["c_number"] for m in ver if rows[m]["c_number"]}
        status = (b.get("采购状态") or "").strip().upper()
        if status == "CHECK":
            if tokens != expected_cs:
                errors.append(f"BOM {bid} CHECK 行 C 号 {sorted(tokens)} != 已验证成员 "
                               f"{sorted(expected_cs)}")
            if holdm:
                hid = bid + "H"
                h = bom_rows.get(hid)
                if h is None:
                    errors.append(f"BOM {bid} 含 HOLD 成员 {holdm} 但无 {hid} 行（隐藏未核验器件）")
                else:
                    if (h.get("采购状态") or "").strip().upper() != "HOLD":
                        errors.append(f"BOM {hid} 必须是 HOLD")
                    htext = (h.get("材料") or "") + (h.get("型号或规格") or "")
                    missing = [m for m in holdm if m not in htext]
                    if missing:
                        errors.append(f"BOM {hid} 未列出未核验成员 {missing}")
        elif status == "HOLD":
            btext = (b.get("材料") or "") + (b.get("型号或规格") or "")
            if holdm and any(m not in btext for m in holdm):
                errors.append(f"BOM {bid} 整组 HOLD 但未列出 {holdm}")
        else:
            errors.append(f"BOM {bid} 采购状态 {status!r} 非法（CHECK/HOLD）")
    return errors


def main() -> int:
    errors = collect_errors(ROOT)
    if errors:
        print(f"[FAIL] 选型矩阵一致性: {len(errors)} 项")
        for e in errors[:20]:
            print("  !", e)
        return 1
    d = load(ROOT)
    total = len(d["nl"]["devices"])
    matrix = d["matrix"]
    print(f"[PASS] 选型矩阵一致性：{total} 器件 / "
          f"{sum(len(x['pins']) for x in d['nl']['devices'])} 引脚，"
          f"verified={matrix['counts']['verified']} hold={matrix['counts']['hold']} "
          f"footprint_geom_verified={matrix['counts']['footprint_geom_verified']}，"
          f"pad 覆盖 {len(d['pad']['devices'])}/{total}，ref 级 C/封装映射一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
