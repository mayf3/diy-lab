#!/usr/bin/env python3
"""选型门禁负向测试（PR #48 Review #4730129450 / #4730129455 回归）。

每个用例在临时副本上运行，绝不修改真实矩阵/BOM：
1. 交换 U2/U3 的 C 编号（table 派生视图）→ 必须拒绝（ref 级映射，不只比较集合）；
2. 交换 sourcing 中两个 C 号的 ref 关联 → 必须拒绝；
3. 删除 HOLD 记录（矩阵 F1）→ 必须拒绝；
4. 修改具体器件封装（pad-map U4）→ 必须拒绝；
5. 修改 BOM 分组成员（B20 去掉 R_FBH）→ 必须拒绝；
6. 混组隐藏未核验器件（R_MODE 改 HOLD 但不拆 B20H）→ 必须拒绝；
7. 生成器正向拆分：R_MODE 改 HOLD 后运行 gen_selection_views → B20 不含其 C 号且
   出现 B20H HOLD 行，门禁通过（修复 #4730129450 的实际行为）。
运行：python3 scripts/test_selection_gate.py -v
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_selection_matrix as G  # noqa: E402

GEN = ROOT / "source-data/christmas-buddy/eda/gen_selection_views.py"
FILES = ["eda/netlist.json", "eda/selection-matrix.json", "eda/pad-map.json",
         "eda/selection-table.json", "eda/sourcing-verified.json", "bom.csv"]


class Fixture:
    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix="cbu_gate_"))
        base = self.root / "source-data/christmas-buddy"
        for rel in FILES:
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / "source-data/christmas-buddy" / rel, base / rel)
        self.base = base

    def path(self, rel: str) -> Path:
        return self.base / rel

    def json(self, rel: str) -> dict:
        return json.loads(self.path(rel).read_text(encoding="utf-8"))

    def write(self, rel: str, data) -> None:
        self.path(rel).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")

    def bom(self) -> list[dict]:
        return list(csv.DictReader(io.StringIO(self.path("bom.csv").read_text(encoding="utf-8"))))

    def write_bom(self, rows: list[dict]) -> None:
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader(); w.writerows(rows)
        self.path("bom.csv").write_text(out.getvalue(), encoding="utf-8")

    def errors(self) -> list[str]:
        return G.collect_errors(self.root)

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


class GateNegativeTests(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.cleanup()

    def assertRejected(self, needle: str):
        errs = self.fx.errors()
        self.assertTrue(errs, "变异未被门禁拒绝")
        self.assertTrue(any(needle in e for e in errs),
                        f"错误信息未指向 {needle}: {errs[:6]}")

    def test_baseline_passes(self):
        self.assertEqual(self.fx.errors(), [])

    def test_swap_c_numbers_between_refs(self):
        """#4730129455：仅交换两个 ref 的 C 编号（集合不变）必须被拒绝。"""
        t = self.fx.json("eda/selection-table.json")
        rows = {r["ref"]: r for r in t["rows"]}
        a, b = rows["U2"]["c_number"], rows["U3"]["c_number"]
        self.assertNotEqual(a, b)
        rows["U2"]["c_number"], rows["U3"]["c_number"] = b, a
        self.fx.write("eda/selection-table.json", t)
        self.assertRejected("U2")

    def test_swap_sourcing_refs(self):
        s = self.fx.json("eda/sourcing-verified.json")
        c1 = s["verified"]["C910544"]; c2 = s["verified"]["C2913204"]
        c1["refs"], c2["refs"] = c2["refs"], c1["refs"]
        self.fx.write("eda/sourcing-verified.json", s)
        self.assertRejected("ref 关联")

    def test_delete_hold_record(self):
        m = self.fx.json("eda/selection-matrix.json")
        m["rows"] = [r for r in m["rows"] if r["ref"] != "F1"]
        self.fx.write("eda/selection-matrix.json", m)
        self.assertRejected("ref 集不一致")

    def test_modify_device_package(self):
        p = self.fx.json("eda/pad-map.json")
        p["devices"]["U4"]["package"] = "SOT-23-6（篡改）"
        self.fx.write("eda/pad-map.json", p)
        self.assertRejected("U4")

    def test_modify_bom_group_membership(self):
        m = self.fx.json("eda/selection-matrix.json")
        m["bom_groups"]["B20"] = [r for r in m["bom_groups"]["B20"] if r != "R_FBH"]
        self.fx.write("eda/selection-matrix.json", m)
        self.assertRejected("B20")

    def test_mixed_group_hiding_hold_member(self):
        """#4730129450：R_MODE 改 HOLD 但仍留在 CHECK 主行 → 必须拒绝。"""
        m = self.fx.json("eda/selection-matrix.json")
        r = next(x for x in m["rows"] if x["ref"] == "R_MODE")
        r["status"] = "HOLD"; r["c_number"] = None
        self.fx.write("eda/selection-matrix.json", m)
        rows = self.fx.bom()
        b20 = next(x for x in rows if x["id"] == "B20")
        b20["采购链接或来源"] = b20["采购链接或来源"].replace("(C137952)", "")
        self.fx.write_bom(rows)
        self.assertRejected("B20H")

    def test_modify_nondevice_c_number_in_table(self):
        """#4730386570：改非网表项（B23）的 C 号必须被拒绝。"""
        t = self.fx.json("eda/selection-table.json")
        row = next(r for r in t["rows"] if r["ref"] == "B23")
        row["c_number"] = "C999999999"
        self.fx.write("eda/selection-table.json", t)
        self.assertRejected("B23")

    def test_modify_nondevice_c_number_in_matrix(self):
        t = self.fx.json("eda/selection-matrix.json")
        row = next(n for n in t["non_devices"] if n["bom_id"] == "B23")
        row["c_number"] = "C888888888"
        self.fx.write("eda/selection-matrix.json", t)
        self.assertRejected("B23")

    def test_delete_nondevice_row(self):
        t = self.fx.json("eda/selection-table.json")
        t["rows"] = [r for r in t["rows"] if r["ref"] != "B24"]
        self.fx.write("eda/selection-table.json", t)
        self.assertRejected("B24")

    def test_generator_splits_mixed_group(self):
        """生成器必须拆分混组，不隐藏 HOLD 成员（修复后的正向行为）。"""
        m = self.fx.json("eda/selection-matrix.json")
        r = next(x for x in m["rows"] if x["ref"] == "R_MODE")
        r["status"] = "HOLD"; r["c_number"] = None
        m["counts"]["verified"] -= 1
        m["counts"]["hold"] += 1
        self.fx.write("eda/selection-matrix.json", m)
        env = dict(os.environ, CBU_BASE=str(self.fx.base))
        subprocess.run([sys.executable, str(GEN)], check=True, env=env,
                       capture_output=True, text=True)
        rows = {x["id"]: x for x in self.fx.bom()}
        self.assertIn("B20H", rows, "混组未生成独立 HOLD 行")
        self.assertEqual(rows["B20H"]["采购状态"], "HOLD")
        self.assertIn("R_MODE", rows["B20H"]["型号或规格"])
        self.assertNotIn("C137952", rows["B20"]["采购链接或来源"])
        self.assertEqual(rows["B20"]["采购状态"], "CHECK")
        self.assertEqual(self.fx.errors(), [], "拆分后门禁仍失败")


if __name__ == "__main__":
    unittest.main(verbosity=2)
