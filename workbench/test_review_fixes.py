#!/usr/bin/env python3
"""PR #45 四条 Review Findings 的回归测试（隔离环境；真实候选保持 UNAPPROVED）。

- #4729587868：制造授权复用 M5 权威批准校验（陈旧记录/空冻结表不得放行）。
- #4729587872：回执输入摘要排除检查器自身生成物（scope 分支同样排除）。
- #4729587874：freeze 批准记录绑定完整四元组 + release_hash（与 m5 build 一致）。
- #4729587875：Lean 新鲜度按输入内容身份判断（不依赖时间戳）。

全部测试使用临时目录/内存数据；不触碰真实 release-spec，不产生任何真实批准。
运行：python3 workbench/test_review_fixes.py
"""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import derive, receipts  # noqa: E402


def load_m5(root: Path):
    path = root / "source-data/christmas-buddy/m5_manifest.py"
    spec = importlib.util.spec_from_file_location("m5_for_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ApprovalAuthorityTests(unittest.TestCase):
    """#4729587868：制造授权的批准判定必须与 M5 approval_consistency 完全一致。"""

    def setUp(self):
        self.m5 = load_m5(ROOT)
        self.h = "a" * 64
        self.tuple = {"pcb": 1, "cad": 1, "fw": 1, "bom": 1}

    def rc(self, **over):
        base = {
            "product": "christmas-buddy-v1",
            "tuple": self.tuple,
            "source_commit": "0" * 40,
            "release_hash": self.h,
            "approval_state": "APPROVED",
            "approver": "alice",
            "approval_records": [{"release": self.tuple, "releaseHash": self.h,
                                   "approver": "alice", "decisionReceipt": "d1"}],
            "frozen_registry": [self.tuple],
        }
        base.update(over)
        return base

    def test_exact_record_passes_authority_check(self):
        self.assertEqual(self.m5.approval_consistency(self.rc()), [])

    def test_stale_release_hash_record_rejected(self):
        """审查反例：记录指向旧 release_hash → 不得放行。"""
        rc = self.rc(approval_records=[{"release": self.tuple, "releaseHash": "b" * 64,
                                         "approver": "alice"}])
        self.assertTrue(self.m5.approval_consistency(rc))

    def test_empty_frozen_registry_rejected(self):
        self.assertTrue(self.m5.approval_consistency(self.rc(frozen_registry=[])))

    def test_approver_mismatch_rejected(self):
        self.assertTrue(self.m5.approval_consistency(
            self.rc(approval_records=[{"release": self.tuple, "releaseHash": self.h,
                                        "approver": "mallory"}])))

    def test_derive_uses_authority(self):
        """derive 的制造资格必须走同一函数（弱断言：函数被引用且异常显式暴露）。"""
        src = (ROOT / "workbench/kernel/derive.py").read_text(encoding="utf-8")
        self.assertIn("approval_consistency", src)
        self.assertIn("approval_errors", src)
        self.assertIn("M5 权威校验", src)


class ReceiptScopeTests(unittest.TestCase):
    """#4729587872：scope 分支摘要排除生成物（verification.json 等）。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb_scope_"))
        base = self.tmp / "source-data/christmas-buddy"
        (base / "proof/src").mkdir(parents=True)
        (base / "proof/src/Version.lean").write_text("theorem a : True := trivial\n")
        (base / "proof/verification.json").write_text('{"result": "PASS", "date": "2026-11-29"}')
        (base / "receipts").mkdir()
        (base / "receipts/check_x.json").write_text('{"status": "pass"}')

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def digest(self, scope):
        d, n = receipts.project_tree_digest(self.tmp, "christmas-buddy", scope)
        return d, n

    def test_generated_output_excluded_from_scope(self):
        d1, n1 = self.digest(["proof"])
        (self.tmp / "source-data/christmas-buddy/proof/verification.json").write_text(
            '{"result": "PASS", "date": "2026-11-30"}')  # 只改生成物日期
        d2, n2 = self.digest(["proof"])
        self.assertEqual(d1, d2, "生成物改写导致 scope 摘要漂移（排除失效）")
        self.assertNotIn("verification.json", " ".join(
            receipts._scope_hashes(self.tmp, "christmas-buddy", ["proof"]).keys()))

    def test_real_source_change_still_detected(self):
        d1, _ = self.digest(["proof"])
        (self.tmp / "source-data/christmas-buddy/proof/src/Version.lean").write_text(
            "theorem a : True := trivial\ntheorem b : True := trivial\n")
        d2, _ = self.digest(["proof"])
        self.assertNotEqual(d1, d2, "真实源变化未被检测")

    def test_receipts_dir_excluded(self):
        d1, _ = self.digest(["*"])
        (self.tmp / "source-data/christmas-buddy/receipts/check_x.json").write_text(
            '{"status": "fail"}')
        d2, _ = self.digest(["*"])
        self.assertEqual(d1, d2, "receipts 自身进入摘要（自我失效）")


class FreezeRecordTests(unittest.TestCase):
    """#4729587874：freeze 写出的批准记录必须能被 m5 build/check 完整接受。"""

    def test_record_binds_tuple_and_hash(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "freeze_mod", ROOT / "workbench/freeze.py")
        freeze = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(freeze)
        m5 = load_m5(ROOT)
        artifacts = [{"path": "a.txt", "sha256": "1" * 64, "bytes": 1,
                      "version_slot": "design", "status": "BOUND"}]
        proposed = {"product": "christmas-buddy-v1",
                    "tuple": {"pcb": 1, "cad": 1, "fw": 1, "bom": 1},
                    "source_commit": "0" * 40}
        rec = freeze.build_approval_record(proposed, m5, artifacts, [], "alice", "d1", "note")
        # 1) release 必须是四元组字典（不是产品名字符串）
        self.assertEqual(rec["release"], proposed["tuple"])
        # 2) releaseHash 与 m5.build 同函数计算值逐位一致
        staged = {"artifacts": artifacts, "not_yet": [],
                  "release_candidate": {"product": proposed["product"],
                                        "tuple": proposed["tuple"],
                                        "source_commit": proposed["source_commit"]}}
        self.assertEqual(rec["releaseHash"], m5.release_hash(staged))
        # 3) 该记录可被 M5 权威校验接受（在测试隔离数据上）
        rc = {"product": "christmas-buddy-v1", "tuple": proposed["tuple"],
              "source_commit": proposed["source_commit"], "release_hash": rec["releaseHash"],
              "approval_state": "APPROVED", "approver": "alice",
              "approval_records": [rec], "frozen_registry": [proposed["tuple"]]}
        self.assertEqual(m5.approval_consistency(rc), [])
        # 4) 且 gen_lean 的记录渲染不抛错（tuple dict + 字符串 hash）
        self.assertIn("⟨some 1, some 1, some 1, some 1⟩", m5._lean_record(rec)[:80]
                      if False else m5._lean_record(rec))


class LeanFreshnessTests(unittest.TestCase):
    """#4729587875：新鲜度按输入内容身份，不依赖时间戳。"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb_lean_"))
        root_proof = self.tmp / "source-data/christmas-buddy/proof"
        (root_proof / "src").mkdir(parents=True)
        (root_proof / "src/Version.lean").write_text("theorem a : True := trivial\n")
        (root_proof / "Axioms.lean").write_text("-- audit\n")
        (root_proof / "lean-toolchain").write_text("leanprover/lean4:v4.19.0\n")
        (root_proof / "lakefile.lean").write_text("package x\n")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_digest_ignores_mtime(self):
        d1 = derive._lean_inputs_digest(self.tmp)
        f = self.tmp / "source-data/christmas-buddy/proof/src/Version.lean"
        future = time.time() + 3600
        f.touch() if False else None
        import os
        os.utime(f, (future, future))
        d2 = derive._lean_inputs_digest(self.tmp)
        self.assertEqual(d1, d2, "触碰 mtime 不应改变内容身份")

    def test_digest_changes_with_content(self):
        d1 = derive._lean_inputs_digest(self.tmp)
        f = self.tmp / "source-data/christmas-buddy/proof/src/Version.lean"
        f.write_text("theorem a : True := trivial\ntheorem b : True := trivial\n")
        d2 = derive._lean_inputs_digest(self.tmp)
        self.assertNotEqual(d1, d2)

    def test_verifier_records_same_digest_algorithm(self):
        """verify_proof 与 derive 的算法必须一致（防双实现漂移）。"""
        sys.path.insert(0, str(ROOT / "source-data/christmas-buddy/proof"))
        import verify_proof
        real_digest = verify_proof.inputs_digest(
            ROOT / "source-data/christmas-buddy/proof")
        self.assertEqual(real_digest, derive._lean_inputs_digest(ROOT))




class DecisionBindingTests(unittest.TestCase):
    """Task F：决策回执绑定候选内容身份；候选变更 → STALE 且不得视为已决。"""

    def setUp(self):
        import shutil
        self.tmp = Path(tempfile.mkdtemp(prefix="wb_gate_"))
        root = self.tmp
        (root / "source-data/christmas-buddy/eda").mkdir(parents=True)
        (root / "source-data/christmas-buddy/eda/workspace-register.json").write_text('{"v": 1}')
        (root / "source-data/christmas-buddy/eda/project-snapshot").mkdir()
        (root / "source-data/christmas-buddy/eda/project-snapshot/ChristmasBuddy-V1-snapshot.zip").write_bytes(b"zip-v1")
        import sys as _sys
        _sys.path.insert(0, str(ROOT))
        from workbench.kernel import gates
        self.gates = gates
        self.store = gates.DecisionStore(self.tmp / "decisions.json")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_digest_changes_with_candidate(self):
        d1 = self.gates.candidate_digest(self.tmp, "eda_route")
        (self.tmp / "source-data/christmas-buddy/eda/workspace-register.json").write_text('{"v": 2}')
        d2 = self.gates.candidate_digest(self.tmp, "eda_route")
        self.assertNotEqual(d1, d2)

    def test_receipt_binds_digest_and_staleness(self):
        rec = self.gates.make_receipt("christmas-buddy", "eda_route", "local",
                                       root=self.tmp)
        self.assertTrue(rec.get("candidate_digest"))
        self.store.add(rec)
        ev = self.gates.evaluate_gates("christmas-buddy", self.store.for_project("christmas-buddy"),
                                        {"release": {}}, root=self.tmp)
        self.assertTrue(ev["eda_route"]["closed"])
        self.assertFalse(ev["eda_route"]["stale"])
        # 候选实质变更 → STALE，且不再视为已决
        (self.tmp / "source-data/christmas-buddy/eda/workspace-register.json").write_text('{"v": 2}')
        ev2 = self.gates.evaluate_gates("christmas-buddy", self.store.for_project("christmas-buddy"),
                                         {"release": {}}, root=self.tmp)
        self.assertFalse(ev2["eda_route"]["closed"])
        self.assertTrue(ev2["eda_route"]["stale"])
        self.assertIn("STALE", ev2["eda_route"]["reason"])

class IsolationScopeAnchoredTests(unittest.TestCase):
    """#4730386572：decisions_isolation 的 scope 必须按仓库根解析出真实文件哈希，
    检查器文件变化时回执必须失效（此前解析为 MISSING，永不失效）。"""

    def test_scope_resolves_to_real_files(self):
        import hashlib
        from workbench.kernel import checks as checks_mod
        from workbench.kernel import receipts as receipts_mod
        scope = checks_mod.CHECKS["christmas-buddy"]["decisions_isolation"]["scope"]
        self.assertTrue(all(x.startswith("../workbench/") for x in scope),
                        f"scope 未锚定仓库根: {scope}")
        hashes = receipts_mod._scope_hashes(ROOT, "christmas-buddy", scope)
        self.assertEqual(len(hashes), len(scope), f"scope 哈希缺失: {hashes}")
        for prefix, value in zip(scope, hashes.values()):
            target = ROOT / prefix[3:]
            self.assertNotEqual(value, "MISSING", f"{prefix} 解析为 MISSING")
            self.assertEqual(value, hashlib.sha256(target.read_bytes()).hexdigest())

    def test_receipt_invalidates_when_checker_changes(self):
        import shutil
        import tempfile
        tmp = Path(tempfile.mkdtemp(prefix="wb_scope_iso_"))
        try:
            from workbench.kernel import checks as checks_mod
            from workbench.kernel import receipts as receipts_mod
            scope = checks_mod.CHECKS["christmas-buddy"]["decisions_isolation"]["scope"]
            wb = tmp / "workbench"
            wb.mkdir(parents=True)
            for prefix in scope:
                src = ROOT / prefix[3:]
                dst = tmp / prefix[3:]
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            d1, _ = receipts_mod.project_tree_digest(tmp, "christmas-buddy", scope)
            (wb / "test_decisions_isolation.py").write_text("# changed\n")
            d2, _ = receipts_mod.project_tree_digest(tmp, "christmas-buddy", scope)
            self.assertNotEqual(d1, d2, "检查器变化未使回执失效")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
