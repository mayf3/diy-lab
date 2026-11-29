"""A3 隔离全链验收：候选冻结 → 确切候选 → 人工测试批准回执 → 合法 Release Spec
→ M5 build/check → Lean → 工作台 Gate 状态。

全部写入只发生在仓库内被忽略的隔离副本（dist/），生产 release-spec 与
生产候选保持 UNAPPROVED、批准记录为空。
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import gates  # noqa: E402
from workbench.kernel.adapters import m5 as m5_adapter  # noqa: E402
from workbench.kernel.util import read_json  # noqa: E402

PY = sys.executable
SRC = ROOT / "source-data/christmas-buddy"
FREEZE = ROOT / "workbench/freeze.py"


def run(cmd: list[str], timeout: float = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))


class FreezeFlowTests(unittest.TestCase):
    """完整批准流程只在隔离副本中演示；生产候选绝不写入。"""

    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.mkdtemp(prefix="freeze-flow-", dir=str(ROOT / "dist"))
        cls.base = Path(cls.temp) / "christmas-buddy"
        shutil.copytree(SRC, cls.base, symlinks=True,
                        ignore=shutil.ignore_patterns("__pycache__", "receipts"))
        cls.store_path = Path(cls.temp) / "decisions.json"
        cls.store = gates.DecisionStore(cls.store_path)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temp, ignore_errors=True)

    def _m5(self, *mode: str) -> subprocess.CompletedProcess:
        return run([PY, str(self.base / "m5_manifest.py"), *mode])

    def _lean(self) -> subprocess.CompletedProcess:
        return run([PY, str(self.base / "proof/verify_proof.py")])

    def _freeze(self, *extra: str) -> subprocess.CompletedProcess:
        return run([PY, str(FREEZE), "christmas-buddy", "--base", str(self.base),
                    "--decisions-store", str(self.store_path), *extra])

    def _adapter(self) -> dict:
        rel = self.base.relative_to(ROOT)
        return m5_adapter.authoritative(ROOT, base_rel=str(rel))

    def test_full_approval_flow_in_isolated_copy(self):
        # 0) 生产基线：UNAPPROVED、无记录
        prod_spec = read_json(SRC / "release-spec.json")
        self.assertEqual(prod_spec["approval_state"], "UNAPPROVED")
        self.assertEqual(prod_spec["approval_records"], [])

        # 1) 普通架构选择回执（不构成制造授权）
        arch_receipt = self.store.add(gates.make_receipt(
            "christmas-buddy", "architecture", "A",
            state={"release": {"release_hash": None, "tuple": {"pcb": None, "cad": None,
                                                               "fw": None, "bom": None},
                               "approval_state": {"value": "UNAPPROVED"}},
                    },
            authorization_kind="decision"))["receipts"][-1]

        # 2) 候选冻结：四元组 1,1,1,1；仍 UNAPPROVED、记录清空
        proc = self._freeze("--tuple", "pcb=1,cad=1,fw=1,bom=1",
                            "--decision", arch_receipt["id"], "--write")
        self.assertEqual(proc.returncode, 0, proc.stderr[-600:])
        spec = read_json(self.base / "release-spec.json")
        self.assertEqual(spec["tuple"], {"pcb": 1, "cad": 1, "fw": 1, "bom": 1})
        self.assertEqual(spec["approval_state"], "UNAPPROVED")
        self.assertEqual(spec["approval_records"], [])
        self.assertEqual(len(spec["frozen_registry"]), 1)

        # 3) M5 build/check：确切候选诞生（release_hash 唯一身份）
        self.assertEqual(self._m5("build").returncode, 0)
        self.assertEqual(self._m5("check").returncode, 0)
        manifest = read_json(self.base / "m5_manifest.json")
        candidate_hash = manifest["release_candidate"]["release_hash"]
        self.assertTrue(candidate_hash)

        # 3.5) 未冻结前的旧候选授权不得自动升级：绑定旧（全 None）候选的授权请求
        old_receipt = self.store.add(gates.make_receipt(
            "christmas-buddy", "fabrication", "authorize",
            state={"release": {"release_hash": "0" * 64,
                               "tuple": {"pcb": None, "cad": None, "fw": None, "bom": None},
                               "approval_state": {"value": "UNAPPROVED"},
                               "manufacturing": {"authorized": False, "order_allowed": False,
                                                 "reasons": []}}},
            authorization_kind="manufacturing"))["receipts"][-1]
        stale = self._freeze("--approve", "GATE-test", "--decision", old_receipt["id"])
        self.assertNotEqual(stale.returncode, 0, "旧候选授权不得在条件变化后自动升级")
        self.assertIn("不一致", stale.stderr)

        # 4) Lean 编译当前候选（R1 = false，UNAPPROVED）
        lean = self._lean()
        self.assertEqual(lean.returncode, 0, lean.stdout[-500:] + lean.stderr[-300:])

        # 5) 人工制造授权回执：绑定当前候选身份（类型/scope/选择/候选全部核对）
        approval_receipt = self.store.add(gates.make_receipt(
            "christmas-buddy", "fabrication", "authorize",
            state={"release": {"release_hash": candidate_hash,
                               "tuple": manifest["release_candidate"]["tuple"],
                               "approval_state": {"value": "UNAPPROVED"},
                               "manufacturing": {"authorized": False, "order_allowed": False,
                                                 "reasons": []}}},
            authorization_kind="manufacturing"))["receipts"][-1]
        self.assertTrue(approval_receipt["requested_authorization"])
        self.assertFalse(approval_receipt["authorizes_manufacturing"],
                         "候选未批准时回执不得声称已构成授权")

        # 6) 写入合法 Release Spec：release=四元组 dict、releaseHash=真实内容哈希
        proc = self._freeze("--approve", "GATE-test", "--decision", approval_receipt["id"],
                            "--write")
        self.assertEqual(proc.returncode, 0, proc.stderr[-600:])
        spec = read_json(self.base / "release-spec.json")
        self.assertEqual(spec["approval_state"], "APPROVED")
        self.assertEqual(spec["approver"], "GATE-test")
        record = spec["approval_records"][-1]
        self.assertEqual(record["release"], spec["tuple"], "release 必须是四元组，不是产品名")
        self.assertEqual(record["releaseHash"], candidate_hash, "releaseHash 必须绑定内容身份")
        self.assertTrue(spec["frozen_registry"] and
                        json.dumps(spec["frozen_registry"][-1], sort_keys=True)
                        == json.dumps(spec["tuple"], sort_keys=True))

        # 7) M5 build/check + Lean：批准治理与数学模型同时接受
        self.assertEqual(self._m5("build").returncode, 0)
        self.assertEqual(self._m5("check").returncode, 0)
        lean = self._lean()
        self.assertEqual(lean.returncode, 0, lean.stdout[-500:] + lean.stderr[-300:])
        verification = read_json(self.base / "proof/verification.json")
        self.assertEqual(verification["result"], "PASS")

        # 8) 工作台权威适配器：发布批准=True；下单仍 HOLD（制造包 NOT_YET）
        state = self._adapter()
        self.assertTrue(state["available"])
        self.assertTrue(state["ladder"]["approved"]["value"])
        self.assertTrue(state["approval"]["exact_match"])
        self.assertTrue(state["approval"]["frozen_member"])
        self.assertFalse(state["ladder"]["order_allowed"]["value"], "制造包未齐备不得允许下单")
        # eligible = 发布批准 + 验证通过（结构层）；允许下单另需制造包（order_allowed）
        self.assertTrue(state["eligible"])

        # 9) 工作台 Gate：制造授权门禁关闭；首次通电仍被下单条件拦住
        gate_state = {"release": {"release_hash": candidate_hash,
                                  "tuple": spec["tuple"],
                                  "approval_state": {"value": "APPROVED"},
                                  "manufacturing": {
                                      "authorized": True,
                                      "order_allowed": state["ladder"]["order_allowed"]["value"],
                                      "order_entry": state["ladder"]["order_allowed"]["value"],
                                      "reasons": []}}}
        result = gates.evaluate_gates("christmas-buddy", self.store.for_project("christmas-buddy"),
                                      gate_state)
        self.assertTrue(result["fabrication"]["closed"], "合法授权回执应关闭制造门禁")
        # 允许下单/通电由七态阶梯（制造包）+ 门禁共同决定，单凭批准不得放行
        self.assertFalse(state["ladder"]["order_allowed"]["value"], "制造包未齐备：结构上不允许下单")
        self.assertFalse(result["first_power"]["closed"], "首次通电不得仅凭批准就放行")

        # 10) 普通选择永远不能关闭制造门禁
        decision_only = gates.evaluate_gates(
            "christmas-buddy", [arch_receipt],
            {"release": {"release_hash": candidate_hash, "tuple": spec["tuple"],
                         "approval_state": {"value": "APPROVED"},
                         "manufacturing": {"authorized": True, "order_allowed": True,
                                           "reasons": []}}})
        self.assertFalse(decision_only["fabrication"]["closed"])

        # 11) 生产文件未被触碰
        prod_after = read_json(SRC / "release-spec.json")
        self.assertEqual(prod_after, prod_spec)


if __name__ == "__main__":
    unittest.main()
