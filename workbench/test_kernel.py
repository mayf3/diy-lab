"""Kernel 回归：派生、DAG、门禁、回执过期、追溯、经验库与操作分级。

这些测试证明“状态不能手工维护”的结构性约束，而不是检查某个数字。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench.kernel import checks as checks_mod  # noqa: E402
from workbench.kernel import checks, conformance, dag, derive, gates, ops, receipts, sources, verify  # noqa: E402
from workbench.kernel.util import read_json  # noqa: E402

sys.path.insert(0, str(ROOT / "workbench"))


class LessonsTests(unittest.TestCase):
    REQUIRED = {"id", "topic", "original_problem", "root_cause", "counterexample",
                "fix", "fix_refs", "regression", "applies_to", "primitive_candidate",
                "prevention_rule"}

    def setUp(self):
        self.data = read_json(ROOT / "workbench/knowledge/lessons.json")
        self.lessons = self.data["lessons"]

    def test_required_fields_present(self):
        for lesson in self.lessons:
            missing = self.REQUIRED - set(lesson)
            self.assertFalse(missing, f"{lesson.get('id')} 缺字段：{missing}")

    def test_every_fix_references_real_commit_and_file(self):
        for lesson in self.lessons:
            self.assertTrue(lesson["fix_refs"], f"{lesson['id']} 未引用提交")
            for ref in lesson["fix_refs"]:
                commit = ref["commit"]
                proc = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"],
                                      cwd=str(ROOT), capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"{lesson['id']} 提交不可达：{commit}")
                for rel in ref.get("files", []):
                    self.assertTrue((ROOT / rel).exists(), f"{lesson['id']} 引用文件不存在：{rel}")

    def test_topics_cover_required_areas(self):
        topics = " ".join(l["topic"] for l in self.lessons)
        for needle in ("CAD", "故障注入", "模型代码一致性", "双层哈希", "Git", "Manifest",
                       "Gerber", "环境漂移", "人工授权", "证据"):
            self.assertIn(needle, topics, f"经验库缺少主题：{needle}")


class DagTests(unittest.TestCase):
    def setUp(self):
        src = sources.christmas_sources(ROOT)
        self.book = src.get("tasks")
        self.nodes = dag.evaluate(self.book, ROOT, "christmas-buddy", {}, {})

    def test_frontier_is_parallel_after_requirements(self):
        ready = self.nodes["summary"]["ready_ids"]
        self.assertGreaterEqual(len(ready), 3, f"可并行前沿过少：{ready}")
        lanes = {self.nodes["nodes"][tid]["lane"] for tid in ready}
        self.assertGreaterEqual(len(lanes), 3, f"前沿通道过少：{lanes}")

    def test_no_task_done_with_unmet_dependency(self):
        for node in self.nodes["nodes"].values():
            if node["status"] != "done":
                continue
            for dep in node["depends_on"]:
                self.assertEqual(self.nodes["nodes"][dep]["status"], "done",
                                 f"{node['id']} 在依赖 {dep} 未完成时被标为 done")

    def test_gate_tasks_never_done_without_receipt(self):
        for node in self.nodes["nodes"].values():
            if node["acceptance_check"]:
                continue
            if node["authorization"] != "none":
                self.assertIn(node["status"], {"gated", "blocked", "ready", "in_progress"},
                              f"{node['id']} 无回执却完成")

    def test_invalidation_edges_are_symmetric(self):
        for node in self.nodes["nodes"].values():
            for downstream in node["invalidates_downstream"]:
                self.assertIn(node["id"], self.nodes["nodes"][downstream]["depends_on"])


class GateTests(unittest.TestCase):
    def _state(self, complete=False, authorized=False):
        return {
            "release": {
                "release_hash": "a" * 64,
                "tuple": {"pcb": 1, "cad": 1, "fw": 1, "bom": 1} if complete
                else {"pcb": None, "cad": None, "fw": None, "bom": None},
                "approval_state": {"value": "APPROVED" if complete else "UNAPPROVED"},
                "manufacturing": {"authorized": authorized, "reasons": [] if authorized else ["未批准"]},
            }
        }

    def test_plain_choice_never_authorizes_manufacturing(self):
        receipt = gates.make_receipt("christmas-buddy", "architecture", "A", state=self._state())
        result = gates.evaluate_gates("christmas-buddy", [receipt], self._state())
        self.assertFalse(receipt["authorizes_manufacturing"])
        self.assertTrue(result["architecture"]["closed"])
        self.assertFalse(result["fabrication"]["closed"])

    def test_manufacturing_receipt_requires_complete_candidate(self):
        receipt = gates.make_receipt("christmas-buddy", "fabrication", "authorize",
                                     state=self._state(False, False), authorization_kind="manufacturing")
        result = gates.evaluate_gates("christmas-buddy", [receipt], self._state(False, False))
        self.assertFalse(result["fabrication"]["closed"])
        self.assertIn("候选未获发布批准", result["fabrication"]["reason"])

    def test_manufacturing_receipt_closes_only_matching_candidate(self):
        state = self._state(True, True)
        receipt = gates.make_receipt("christmas-buddy", "fabrication", "authorize",
                                     state=state, authorization_kind="manufacturing")
        closed = gates.evaluate_gates("christmas-buddy", [receipt], state)
        self.assertTrue(closed["fabrication"]["closed"])
        changed = self._state(True, True)
        changed["release"]["release_hash"] = "b" * 64
        stale = gates.evaluate_gates("christmas-buddy", [receipt], changed)
        self.assertFalse(stale["fabrication"]["closed"])
        self.assertIn("不一致", stale["fabrication"]["reason"])

    def test_design_decision_invalidated_when_candidate_changes(self):
        old_state = self._state()
        receipt = gates.make_receipt("christmas-buddy", "architecture", "A", state=old_state)
        closed = gates.evaluate_gates("christmas-buddy", [receipt], old_state)
        self.assertTrue(closed["architecture"]["closed"])
        new_state = json.loads(json.dumps(old_state))
        new_state["release"]["release_hash"] = "c" * 64
        stale = gates.evaluate_gates("christmas-buddy", [receipt], new_state)
        self.assertFalse(stale["architecture"]["closed"])
        self.assertIn("候选已变化", stale["architecture"]["reason"])

    def test_first_power_stays_gated_before_manufacturing(self):
        result = gates.evaluate_gates("christmas-buddy", [], self._state())
        self.assertFalse(result["first_power"]["closed"])


class ReceiptFreshnessTests(unittest.TestCase):
    """A4：内容身份新鲜度、身份校验、outputs 不自失效、外部工件快照。"""

    def test_counts_come_from_output(self):
        text = "[PASS] a\n[PASS] b\n[FAIL] c\n"
        self.assertEqual(receipts.parse_counts(text), {"passed": 2, "failed": 1, "total": 3})

    def _write_receipt(self, root: Path, check: str, **overrides):
        snapshot = receipts.input_snapshot(root, "christmas-buddy", check)
        receipt = {
            "schema": receipts.RECEIPT_SCHEMA, "project": "christmas-buddy",
            "check": check, "status": "PASS", "started_at": "2026-01-01T00:00:00Z",
            "inputs": snapshot["declared"], "input_digest": snapshot["digest"],
            "input_changed": False, "toolchain": receipts.toolchain_fingerprint(["python"]),
            "exit_code": 0, "duration_s": 0.1, "counts": None,
        }
        receipt.update(overrides)
        target = receipts.receipt_dir(root, "christmas-buddy") / f"{check}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt), encoding="utf-8")
        return target

    def test_input_change_makes_receipt_stale_and_identity_is_checked(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "source-data/christmas-buddy/firmware").mkdir(parents=True)
            (root / "source-data/christmas-buddy/firmware/state_machine.py").write_text("x=1")
            self._write_receipt(root, "firmware_smoke")
            fresh = receipts.load_receipts(root, "christmas-buddy")["firmware_smoke"]
            self.assertFalse(fresh["stale"], "输入未变时回执应当现势")
            # 输入变化 → 过期
            (root / "source-data/christmas-buddy/firmware/state_machine.py").write_text("x=2")
            stale = receipts.load_receipts(root, "christmas-buddy")["firmware_smoke"]
            self.assertTrue(stale["stale"])
            self.assertTrue(any("内容身份" in r for r in stale["stale_reasons"]))
            # 身份不符 → 过期原因
            receipt = json.loads((receipts.receipt_dir(root, "christmas-buddy") / "firmware_smoke.json").read_text())
            receipt["project"] = "space-buddy-r1"
            (receipts.receipt_dir(root, "christmas-buddy") / "firmware_smoke.json").write_text(
                json.dumps(receipt), encoding="utf-8")
            bad = receipts.load_receipts(root, "christmas-buddy")["firmware_smoke"]
            self.assertTrue(any("project" in r for r in bad["stale_reasons"]))

    def test_toolchain_change_invalidates_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "source-data/christmas-buddy/firmware").mkdir(parents=True)
            (root / "source-data/christmas-buddy/firmware/state_machine.py").write_text("x=1")
            self._write_receipt(root, "firmware_smoke",
                                toolchain={"python": "other-interpreter@3.9"})
            stale = receipts.load_receipts(root, "christmas-buddy")["firmware_smoke"]
            self.assertTrue(any("工具链" in r for r in stale["stale_reasons"]))

    def test_scope_reuse_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "source-data/christmas-buddy/firmware").mkdir(parents=True)
            (root / "source-data/christmas-buddy/firmware/state_machine.py").write_text("x=1")
            # 用 mech_assembly 的 scope 冒充 firmware_smoke 回执 → 必须拒绝
            mech_inputs = checks_mod.CHECKS["christmas-buddy"]["mech_assembly"]["inputs"]
            self._write_receipt(root, "firmware_smoke", inputs=mech_inputs)
            bad = receipts.load_receipts(root, "christmas-buddy")["firmware_smoke"]
            self.assertTrue(any("scope" in r for r in bad["stale_reasons"]))

    def test_lean_receipt_does_not_self_invalidate_on_output_rewrite(self):
        root = Path(__file__).resolve().parents[1]
        snapshot = receipts.input_snapshot(root, "christmas-buddy", "lean_proof")
        self.assertNotIn("cb/proof/verification.json", snapshot["snapshot"],
                         "verification.json 是 lean 检查的输出，不得作为自己的输入")
        self.assertIn("cb/proof/src", " ".join(snapshot["snapshot"].keys()))

    def test_manifest_is_real_input_of_m5_check(self):
        root = Path(__file__).resolve().parents[1]
        snapshot = receipts.input_snapshot(root, "christmas-buddy", "m5_check")
        self.assertIn("cb/m5_manifest.json", snapshot["snapshot"],
                      "Manifest 是 M5 check 的真实输入，不得全局排除")
        self.assertIn("cb/m5_manifest.py", snapshot["snapshot"],
                      "修改检查器本身必须使 M5 回执失效")
        self.assertIn("cb/bom.csv", snapshot["snapshot"])

    def test_external_eda_snapshot_changes_invalidate_evidence(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as td:
            fake_ext = Path(td) / "fake-project"
            fake_ext.mkdir()
            (fake_ext / "a.eprj3").write_text("v1")
            original = receipts._external_targets

            def fake_targets(r, project, keys):
                return {"eda_project": fake_ext}

            receipts._external_targets = fake_targets
            try:
                before = receipts.input_snapshot(root, "christmas-buddy", "eda_schematic")
                (fake_ext / "a.eprj3").write_text("v2-edited")
                after = receipts.input_snapshot(root, "christmas-buddy", "eda_schematic")
            finally:
                receipts._external_targets = original
            self.assertNotEqual(before["digest"], after["digest"],
                                "真实 EDA 工程变化必须使 EDA 证据失效")


class TraceabilityTests(unittest.TestCase):
    def setUp(self):
        src = sources.christmas_sources(ROOT)
        src.get("product_spec")
        self.receipts = receipts.load_receipts(ROOT, "christmas-buddy")
        self.gates = gates.evaluate_gates("christmas-buddy", [], {"release": {}})
        self.block = verify.build(
            ROOT, src.get("netlist_trace") or {}, src.get("verification") or {},
            src.get("manifest") or {}, self.receipts, self.gates,
            (src.get("product_spec") or {}).get("requirements", []))

    def test_all_entries_have_seven_layers(self):
        for entry in self.block["entries"]:
            for layer in ("spec", "model", "proof", "implementation", "artifact", "runtime"):
                self.assertIn(layer, entry["layers"], f"{entry['id']} 缺层 {layer}")

    def test_not_yet_never_becomes_runtime_verified(self):
        for entry in self.block["entries"]:
            if entry["layers"]["runtime"]["status"] == "NOT_YET":
                self.assertNotIn(entry["conclusion"], {"runtime-verified", "human-accepted"})

    def test_simulation_is_not_reported_as_physical(self):
        for entry in self.block["entries"]:
            runtime = entry["layers"]["runtime"]
            if runtime.get("kind") == "simulation":
                self.assertNotEqual(entry["conclusion"], "runtime-verified")
                self.assertEqual(entry["conclusion"], "simulation-only")

    def test_conformance_positive_and_negative(self):
        errors, _ = conformance.validate(ROOT)
        self.assertEqual(errors, [], f"追溯映射不一致：{errors[:3]}")
        ok, lines = conformance.negative_tests()
        self.assertTrue(ok, "\n".join(lines))


class OperationTierTests(unittest.TestCase):
    def test_three_tiers_and_only_readonly_is_http(self):
        data = ops.describe()
        self.assertEqual(set(data["tiers"]), {"readonly", "regenerate", "freeze"})
        allowed = [name for name, spec in data["tiers"].items() if spec["http_allowed"]]
        self.assertEqual(allowed, ["readonly"])

    def test_check_commands_use_a_real_interpreter(self):
        self.assertTrue(Path(checks.preferred_python()).exists())
        self.assertTrue(checks.CHECKS["christmas-buddy"])


class DecisionHttpTests(unittest.TestCase):
    """真实 HTTP：决策回执落盘，且普通选择不构成制造授权。"""

    def setUp(self):
        import serve
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.repo = base / "lab"
        web = self.repo / "workbench/web"
        web.mkdir(parents=True)
        (web / "index.html").write_text("<h1>x</h1>", encoding="utf-8")
        state = {
            "projects": [{
                "id": "christmas-buddy", "title": "CB",
                "release": {"release_hash": "a" * 64,
                            "tuple": {"pcb": None, "cad": None, "fw": None, "bom": None},
                            "approval_state": {"value": "UNAPPROVED"},
                            "manufacturing": {"authorized": False, "reasons": ["未批准"]}},
            }],
            "documents": [],
        }
        (web / "workbench.json").write_text(json.dumps(state), encoding="utf-8")
        self.app = serve.Workbench(self.repo, base / "state.json",
                                   decisions_file=base / "decisions.json")
        self.app._refresh_view = lambda: None  # 测试不重建真实视图
        self.error = serve.WorkbenchError

    def tearDown(self):
        self.temp.cleanup()

    def test_architecture_choice_records_receipt_only(self):
        result = self.app.save_decision({"project": "christmas-buddy", "gate": "architecture",
                                         "choice": "A", "note": "test"})
        self.assertTrue(result["ok"])
        self.assertFalse(result["receipt"]["authorizes_manufacturing"])
        stored = json.loads((Path(self.temp.name) / "decisions.json").read_text())
        self.assertEqual(len(stored["receipts"]), 1)
        self.assertTrue(result["gates"]["christmas-buddy"]["gates"]["architecture"]["closed"])

    def test_manufacturing_approval_is_disabled_over_http(self):
        """A 轨收口：制造批准不开放 HTTP；必须走隔离验收 + freeze.py 显式执行。"""
        for payload in (
            {"project": "christmas-buddy", "gate": "fabrication", "choice": "authorize"},
            {"project": "christmas-buddy", "gate": "fabrication", "choice": "authorize",
             "confirm_manufacturing": True, "acknowledge_irreversible": True},
        ):
            with self.assertRaises(self.error) as ctx:
                self.app.save_decision(payload)
            self.assertEqual(ctx.exception.code, "manufacturing_approval_disabled")

    def test_wrong_gate_for_project_rejected(self):
        with self.assertRaises(self.error) as ctx:
            self.app.save_decision({"project": "christmas-buddy", "gate": "unknown", "choice": "x"})
        self.assertEqual(ctx.exception.code, "unknown_gate")


if __name__ == "__main__":
    unittest.main()
