#!/usr/bin/env python3
"""选型矩阵一致性门禁（B 任务防四套事实）：
1. selection-matrix 38 行 = 网表 38 器件，ref 唯一，pins 覆盖全部网表引脚；
2. pad-map 覆盖 38/38，且 verified 项必须与矩阵一致；
3. selection-table / sourcing-verified 与矩阵的 C 号一致（派生视图不得漂移）；
4. BOM 中矩阵分组的 C 号必须出现在矩阵中（禁止 BOM 独有虚构 C 号）。
运行：python3 scripts/check_selection_matrix.py；非零即 FAIL。
"""
import csv, io, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
errors = []

nl = json.loads((BASE / "eda/netlist.json").read_text(encoding="utf-8"))
matrix = json.loads((BASE / "eda/selection-matrix.json").read_text(encoding="utf-8"))
pad = json.loads((BASE / "eda/pad-map.json").read_text(encoding="utf-8"))
table = json.loads((BASE / "eda/selection-table.json").read_text(encoding="utf-8"))
sourcing = json.loads((BASE / "eda/sourcing-verified.json").read_text(encoding="utf-8"))

refs = [d["ref"] for d in nl["devices"]]
rows = {r["ref"]: r for r in matrix["rows"]}
if sorted(rows) != sorted(refs):
    errors.append(f"矩阵↔网表 ref 集不一致: {set(refs) ^ set(rows)}")
if len(rows) != 38:
    errors.append(f"矩阵行数 {len(rows)} != 38")
for d in nl["devices"]:
    missing = set(d["pins"]) - set(rows[d["ref"]]["pins"])
    if missing:
        errors.append(f"{d['ref']} 缺引脚 {sorted(missing)}")

if set(pad["devices"]) != set(refs):
    errors.append(f"pad-map 覆盖 {len(pad['devices'])}/38，差异 {set(refs) ^ set(pad['devices'])}")
for ref, r in rows.items():
    p = pad["devices"].get(ref, {})
    if r["pad_map"] and p.get("pins") != r["pad_map"]:
        errors.append(f"{ref} pad-map 与矩阵不一致")

matrix_cs = {r["c_number"] for r in rows.values() if r["c_number"]}
matrix_cs |= {n["c_number"] for n in matrix.get("non_devices", []) if n.get("c_number")}
sourcing_cs = set(sourcing["verified"].keys())
if matrix_cs != sourcing_cs:
    errors.append(f"sourcing 与矩阵 C 号漂移: +{sourcing_cs - matrix_cs} -{matrix_cs - sourcing_cs}")
table_cs = {t["c_number"] for t in table["rows"] if t["c_number"]}
if table_cs != matrix_cs:
    errors.append(f"selection-table 与矩阵 C 号漂移: {table_cs ^ matrix_cs}")

C = re.compile(r"\bC\d{4,}\b")
for row in csv.DictReader((BASE / "bom.csv").read_text(encoding="utf-8").splitlines()):
    for c in C.findall(row.get("采购链接或来源") or ""):
        if c not in matrix_cs:
            errors.append(f"BOM {row['id']} 含矩阵外 C 号 {c}（疑似虚构/过期）")

if errors:
    print(f"[FAIL] 选型矩阵一致性: {len(errors)} 项")
    for e in errors[:12]:
        print("  !", e)
    sys.exit(1)
print(f"[PASS] 选型矩阵一致性：38/38，verified={matrix['counts']['verified']}，"
      f"hold={matrix['counts']['hold']}，pad 覆盖 {len(pad['devices'])}/38，C 号三视图一致")
