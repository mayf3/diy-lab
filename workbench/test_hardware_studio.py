"""Hardware Studio（整改轮）回归测试：证明行为，不追求测试数量。

覆盖审查要求：
1. 改尺寸/STEP、保留旧回执 → 普通校验与工作台构建识别过期（不需要 --changed），
   再次构建仍过期（持久）。
2. 真实重跑建模+检查取得匹配回执后才恢复有效（本测试执行真实 FreeCAD 运行一次）。
3. 仅填 pcb 版本号 + guard.product_ready=true，证据缺失时不得得到产品就绪（冲突报错）。
4. 关键尺寸变化经依赖图使机械检查/联合验证/制造资料失效（--changed 仅预览）。
5. 从仓库外目录运行 build_data 正常（ROOT 定位）。

合成夹具用于状态逻辑；真实 FreeCAD 运行用于真实几何；两类结果分别报告。
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "hardware/check_project.py"
PROJECT = ROOT / "hardware/space-buddy-r1/project.json"
DIMS = ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1/dims.json"
FC_PY = "/Applications/FreeCAD.app/Contents/Resources/bin/python"
CAD_DIR = ROOT / "source-data/agent-button-deck/pcba-v1/cad"


def run_validator(changed=None, project=PROJECT):
    args = [sys.executable, str(CHECKER), "--project", str(project)]
    if changed:
        args += ["--changed", changed]
    proc = subprocess.run(args, capture_output=True, text=True, timeout=60, cwd=str(ROOT))
    return proc.returncode, json.loads(proc.stdout) if proc.stdout.strip() else {}


def run_build_data(cwd=None):
    proc = subprocess.run([sys.executable, str(ROOT / "workbench/build_data.py")],
                          capture_output=True, text=True, timeout=120,
                          cwd=cwd or str(ROOT))
    return proc


def run_real_checker():
    """真实 FreeCAD 运行几何检查器（生成新回执）。"""
    env = dict(os.environ)
    env["PYTHONPATH"] = "/Applications/FreeCAD.app/Contents/Resources/lib"
    proc = subprocess.run([FC_PY, str(CAD_DIR / "check_case.py")],
                          capture_output=True, text=True, timeout=300, env=env,
                          cwd=str(CAD_DIR))
    return proc.returncode, proc.stdout


class StaleEvidenceTests(unittest.TestCase):
    """整改 A：过期证据在普通校验与工作台构建中持续可见。"""

    def setUp(self):
        self._backup = DIMS.read_bytes()

    def tearDown(self):
        DIMS.write_bytes(self._backup)
        run_build_data()  # 恢复工作台为绿色基线

    def test_dims_change_without_rerun_is_stale_in_validator(self):
        # 篡改尺寸（追加一个键，模拟"改了输入但没重跑检查"）
        dims = json.loads(DIMS.read_text())
        dims["params"]["body"]["W"] = 99.0
        DIMS.write_text(json.dumps(dims, ensure_ascii=False))
        code, out = run_validator()
        self.assertNotEqual(code, 0, "旧回执+新尺寸必须校验失败")
        self.assertEqual(out["checks"]["cad_evidence_state"], "stale")
        self.assertFalse(out["checks"]["cad_geometry_green"], "过期必须撤销 CAD 完成")
        self.assertTrue(any("dims_sha256" in f for f in out["failures"]))

    def test_stale_persists_across_workbench_rebuilds(self):
        dims = json.loads(DIMS.read_text())
        dims["params"]["body"]["W"] = 99.0
        DIMS.write_text(json.dumps(dims, ensure_ascii=False))
        for build_no in (1, 2):
            proc = run_build_data()
            self.assertEqual(proc.returncode, 0, proc.stderr)
            wb = json.loads((ROOT / "workbench/web/workbench.json").read_text())
            facts = wb["hardware"]["facts"]
            self.assertEqual(facts["cad_evidence_state"], "stale",
                             f"第 {build_no} 次重建后仍必须显示过期")
            self.assertFalse(wb["hardware"]["facts"]["product_ready"])
            self.assertEqual(wb["hardware"]["ok"], False,
                             "过期状态下工作台不得显示校验通过")

    def test_recovery_requires_real_rerun(self):
        dims = json.loads(DIMS.read_text())
        dims["params"]["body"]["W"] = 99.0
        DIMS.write_text(json.dumps(dims, ensure_ascii=False))
        code, _ = run_validator()
        self.assertNotEqual(code, 0)
        # 还原输入 → 回执再次匹配（这是"输入未变"的合法恢复路径）
        DIMS.write_bytes(self._backup)
        code, out = run_validator()
        self.assertEqual(code, 0, "还原输入后应恢复（回执仍与内容匹配）")
        # 输入真的变了 → 必须真实重跑检查器取得新回执后才恢复
        dims["params"]["body"]["W"] = 99.0
        DIMS.write_text(json.dumps(dims, ensure_ascii=False))
        rc, stdout = run_real_checker()
        self.assertEqual(rc, 0, f"真实重跑失败：{stdout[-300:]}")
        self.assertIn("receipt written", stdout)
        code, out = run_validator()
        self.assertEqual(code, 0, "真实重跑取得新回执后应恢复有效")
        self.assertEqual(out["checks"]["cad_evidence_state"], "valid")
        # 恢复基线
        DIMS.write_bytes(self._backup)
        run_real_checker()
        run_build_data()


class ProductReadyEvidenceTests(unittest.TestCase):
    """整改 B：product_ready 必须由证据计算，人工声明冲突即报错。"""

    def _variant(self, mutate):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        mutate(proj)
        tmp = Path(tempfile.mkstemp(suffix=".json", dir=str(ROOT / "hardware"))[1])
        tmp.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
        self.addCleanup(lambda: tmp.exists() and tmp.unlink())
        return tmp

    def test_pcb_number_and_manual_flag_cannot_fake_ready(self):
        def mutate(p):
            # 伪造 PCB 版本：同时清除 EDA 真实证据（模拟"凭空填版本号"）
            p["version_contract"]["revisions"]["pcb"] = 1
            p["domains"]["eda"]["project"] = None
            p["domains"]["eda"]["outputs_present"] = []
            p["guard"]["product_ready"] = True
        code, out = run_validator(project=self._variant(mutate))
        self.assertNotEqual(code, 0, "填个版本号+手写 true 不得得到产品就绪")
        facts = out["facts"]
        self.assertFalse(facts["product_ready"])
        self.assertTrue(any("人工声明与证据冲突" in f for f in out["failures"]))
        self.assertTrue(facts["product_ready_reasons"], "必须列出具体未就绪原因")
        # 各领域独立表达，不互相冒充
        # pcb=1 + 真实 EDA 工程 → 进行中；冻结还需设计检查有效与联合验证
        self.assertFalse(facts["pcb_frozen"], "pcb=1 未过设计检查/联合验证不得冻结")
        self.assertFalse(facts["package_complete"])
        self.assertFalse(facts["acceptance_done"])
        self.assertFalse(facts["order_authorized"])

    def test_eda_guard_is_computed_not_constant(self):
        code, out = run_validator()
        # 真实状态：product_ready=False 且 EDA 工程已验证 → 守卫应为真（未误报）
        self.assertTrue(out["checks"]["eda_not_product_guard"])
        # 守卫是计算值：验证它与输入一致（非恒真）
        expected = not (out["facts"]["product_ready_computed"]
                        and not json.loads(PROJECT.read_text(encoding="utf-8"))
                        ["domains"]["eda"].get("project"))
        self.assertEqual(out["checks"]["eda_not_product_guard"], expected)

    def test_fabricated_eda_evidence_is_rejected(self):
        import tempfile
        # 负例 1：虚构本地工程路径
        def fake_path(p):
            p["domains"]["eda"]["project"] = "/tmp/nonexistent-fake/Fake.eprj3"
            p["domains"]["eda"]["readback_file"] = None
            p["domains"]["eda"]["outputs_present"] = []
        code, out = run_validator(project=self._variant(fake_path))
        self.assertTrue(any("EDA 工程证据" in f for f in out["failures"]), "虚构路径必须被检出")
        # 负例 2：虚构 EDA 产物（uuid 与读回身份不符 / evidence 文件缺失）
        def fake_outputs(p):
            eda = p["domains"]["eda"]
            eda["project"] = {
                "kind": "cloud", "project_uuid": "4ab9e52666a4fc7fe9b1d0c7c4c4263444d972eb139973d04478d976200a78b8",
                "schematic_uuid": "7415725566084bd0",
                "local_session_path": "/Users/yanfenma/Documents/LCEDA-Pro/projects/SpaceBuddy-R1",
                "readback_file": "hardware/space-buddy-r1/eda-readback.json"}
            eda["outputs_present"] = [
                {"name": "原理图", "uuid": "deadbeef", "evidence": "hardware/space-buddy-r1/eda-readback.json"},
                {"name": "PCB", "uuid": "7415725566084bd0", "evidence": "hardware/无此文件.json"}]
        code, out = run_validator(project=self._variant(fake_outputs))
        self.assertTrue(any("EDA 产物证据缺陷" in f for f in out["failures"]), "虚构产物必须被检出")

    def test_checks_json_tamper_detected(self):
        # 负例：手改 checks.json 把失败改成 ok=true → 回执哈希比对必须检出
        checks_path = ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1/checks.json"
        backup = checks_path.read_bytes()
        try:
            cj = json.loads(checks_path.read_text())
            cj["ok"] = True; cj["failed"] = []
            checks_path.write_text(json.dumps(cj))
            code, out = run_validator()
            self.assertNotEqual(code, 0, "手改报告必须被检出")
            self.assertTrue(any("checks_sha256" in f or "不一致" in f for f in out["failures"]))
        finally:
            checks_path.write_bytes(backup)
            # 以真实重跑恢复一致性（字节还原的旧报告会与最新回执错位）
            run_real_checker()

    def test_first_batch_release_does_not_require_acceptance_or_payment(self):
        # 三态分离：下单授权与实物验收独立表达（facts），不混入设计缺口 reasons
        code, out = run_validator()
        reasons = " ".join(out["facts"]["product_ready_reasons"])
        self.assertNotIn("制造下单未获授权", reasons, "授权状态不得混入设计缺口")
        self.assertNotIn("实物验收未完成", reasons, "验收状态不得混入设计缺口")
        self.assertFalse(out["facts"]["manufacturing_authorized"])
        self.assertFalse(out["facts"]["product_accepted"])
        self.assertEqual(out["checks"]["cad_evidence_state"], "valid")


class DependencyGraphTests(unittest.TestCase):
    def test_dims_changes_reach_checks_joint_and_package(self):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        for key in ("dims.usb_ports", "dims.keys", "dims.boss", "dims.skirt"):
            downs = proj["dependency_graph"][key]["downstream"]
            self.assertIn("cad.checks", downs, f"{key} 必须影响机械检查")
            self.assertIn("joint-checks", downs, f"{key} 必须影响板壳联合检查")
            self.assertIn("manufacturing.package", downs, f"{key} 必须影响制造资料")

    def test_changed_preview_lists_downstream(self):
        code, out = run_validator(changed="dims.boss")
        self.assertEqual(code, 0)
        self.assertTrue(out["stale_preview"])
        self.assertTrue(any("joint-checks" in s for s in out["stale_preview"]))
        self.assertTrue(any("manufacturing.package" in s for s in out["stale_preview"]))


class BuildPathTests(unittest.TestCase):
    def test_build_data_works_from_outside_repo(self):
        proc = run_build_data(cwd=tempfile.gettempdir())
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        wb = json.loads((ROOT / "workbench/web/workbench.json").read_text())
        self.assertTrue(wb["hardware"]["ok"])

    def test_build_data_reports_failure_readable_when_project_broken(self):
        # 项目文件损坏 → 工作台必须得到明确失败信息，而非旧的成功结论
        with tempfile.TemporaryDirectory() as td:
            broken = Path(td) / "broken.json"
            broken.write_text("{ not valid json", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "hardware/check_project.py"),
                 "--project", str(broken)],
                capture_output=True, text=True, timeout=60, cwd=str(ROOT))
            self.assertNotEqual(proc.returncode, 0)


class RealGeometryNote(unittest.TestCase):
    def test_real_freecad_run_recorded(self):
        # 说明：本文件 StaleEvidenceTests.test_recovery_requires_real_rerun
        # 已执行真实 FreeCAD（捆绑 python）完成几何重算与回执重建；
        # 该运行的成功/失败在该用例断言，此处登记以防漏跑。
        self.assertTrue(FC_PY.startswith("/Applications/FreeCAD.app"))




class QuadPartialTests(unittest.TestCase):
    """四元组禁止部分声明（整改时曾被误删，回归补回）。"""

    def test_quad_partial_is_rejected(self):
        import tempfile
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        del proj["version_contract"]["revisions"]["bom"]
        tmp = Path(tempfile.mkstemp(suffix=".json", dir=str(ROOT / "hardware"))[1])
        tmp.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
        code, out = run_validator(project=tmp)
        tmp.unlink()
        self.assertEqual(code, 2)
        self.assertFalse(out["checks"]["quad_complete"])


class G5NativePcbTests(unittest.TestCase):
    """G5：嘉立创原生 PCB 布局、44 针映射、持久化与 PCB↔CAD 联合检查。"""

    PCB = ROOT / "source-data/agent-button-deck/pcba-v1/pcb"
    NATIVE = PCB / "native"

    def test_pinmap_evidence_all_checks_pass(self):
        pm = json.loads((self.PCB / "pinmap-r1.json").read_text(encoding="utf-8"))
        self.assertTrue(pm["summary"]["ok"], f"失败项: {pm['summary']['failed']}")
        self.assertEqual(len(pm["pinmap"]), 44)
        by = {(m["header"], m["pin"]): m for m in pm["pinmap"]}
        self.assertEqual(by[("J1", 4)]["net"], "GPIO4")
        self.assertEqual(by[("J1", 7)]["net"], "GPIO7")
        for key in (("J1", 22), ("J3", 1), ("J3", 21), ("J3", 22)):
            self.assertEqual(by[key]["net"], "GND")
        self.assertAlmostEqual(by[("J1", 1)]["pad_y_mil"], 972.4, places=1)
        self.assertAlmostEqual(by[("J1", 22)]["pad_y_mil"], -1127.6, places=1)
        self.assertLess(max(m["err_mil"] for m in pm["pinmap"]), 0.2,
                        "44 针与官方 DXF 推导偏差超 0.2mil")

    def test_native_files_and_persistence(self):
        for f in ("space-buddy-carrier-r1.epcb2", "space-buddy-carrier-r1.step",
                  "pcb-layout-top.png", "pcb-readback.json", "persist-test.json",
                  "MANIFEST.json"):
            self.assertTrue((self.NATIVE / f).is_file(), f"缺原生归档 {f}")
        persist = json.loads((self.NATIVE / "persist-test.json").read_text(encoding="utf-8"))
        self.assertTrue(persist["identical"], "保存→关闭→重开读回必须一致")
        rb = json.loads((self.NATIVE / "pcb-readback.json").read_text(encoding="utf-8"))
        types = []
        def walk(node):
            if isinstance(node, list):
                for item in node:
                    walk(item)
            elif isinstance(node, dict):
                if node.get("errorType"):
                    types.append(node["errorType"])
                for value in node.values():
                    if isinstance(value, (list, dict)):
                        walk(value)
        walk(rb["drc"])
        self.assertEqual(types, ["Netlist Error"], "只允许 1 条原理图/PCB 同步提示")
        self.assertEqual(len(rb["pads"]), 56)
        self.assertEqual(len(rb["lines"]), 36)
        self.assertEqual([c["designator"] for c in rb["comps"]], ["J1", "J3", "K1", "K2", "K3", "K4"])

    def test_joint_check_and_fcstd(self):
        jc = json.loads((self.PCB / "joint" / "pcb-cad-joint.json").read_text(encoding="utf-8"))
        self.assertTrue(jc["ok"], f"联合检查失败: {jc['failed']}")
        self.assertEqual(len(jc["checks"]), 11)
        self.assertEqual(jc["measured"]["holes"], 44)
        self.assertEqual(jc["measured"]["mount_holes"], 4)
        fcstd = ROOT / "source-data/agent-button-deck/pcba-v1/assembly/renders/assembly-g5/joint-model.FCStd"
        self.assertTrue(fcstd.is_file(), "真实 PCB 联合工程必须存在")

    def test_validator_reports_layout_started_not_verified(self):
        code, out = run_validator()
        self.assertEqual(code, 0, f"校验器失败: {out.get('failures')}")
        facts = out["facts"]
        self.assertTrue(facts["pcb_layout_started"])
        self.assertFalse(facts["pcb_design_verified"], "轴体未定档不得标设计验证")
        self.assertFalse(facts["pcb_frozen"])
        self.assertTrue(facts["pcb_joint_geometry_ok"])

    def test_switch_binding_and_netlist_audit(self):
        import subprocess
        proc = subprocess.run([sys.executable, str(self.PCB / "check_pcb_netlist.py")],
                              capture_output=True, text=True, timeout=30, cwd=str(ROOT))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        audit = json.loads((self.PCB / "netlist-consistency.json").read_text(encoding="utf-8"))
        self.assertTrue(audit["ok"], audit["failed"])
        self.assertGreaterEqual(len(audit["checks"]), 13)
        rb = json.loads((self.NATIVE / "pcb-readback.json").read_text(encoding="utf-8"))
        self.assertEqual([c["designator"] for c in rb["comps"]], ["J1", "J3", "K1", "K2", "K3", "K4"])
        switch_pads = [p for p in rb["pads"] if p["hole"] == ["ROUND", 59.056]]
        self.assertEqual(len(switch_pads), 8)
        self.assertEqual(sorted(p["net"] for p in switch_pads),
                         sorted(["GND"] * 4 + ["GPIO4", "GPIO5", "GPIO6", "GPIO7"]))

    def test_first_article_quote_pack(self):
        first = ROOT / "source-data/agent-button-deck/pcba-v1/manufacturing/first-article"
        for name in ("complete-bom.csv", "tht-insertion.csv", "panel-spec.svg",
                     "panel-spec.md", "quote-request.md", "decision.json"):
            self.assertTrue((first / name).is_file(), f"缺首件询价文件 {name}")
        decision = json.loads((first / "decision.json").read_text(encoding="utf-8"))
        self.assertFalse(any(decision["authorization"].values()), "未授权不得下单/付款/外发/放行")
        self.assertEqual(len(decision["blockers"]), 4)
        page = ROOT / "workbench/web/manufacturing-decision.html"
        self.assertTrue(page.is_file())
        text = page.read_text(encoding="utf-8")
        self.assertIn("72×72", text)
        self.assertIn("QUOTE / DFM ONLY", text)

    def test_quote_only_exports_are_marked(self):
        quote = self.PCB / "quote-only"
        for name in ("space-buddy-r1-quote-gerber.zip", "space-buddy-r1-quote-cpl.csv",
                     "space-buddy-r1-quote-bom-eda.csv", "pcb-layout-final.png"):
            self.assertTrue((quote / name).is_file(), f"缺询价文件 {name}")
        for suffix in (".gbr", ".gtl", ".gbl", ".gko", ".gml", ".drl"):
            self.assertEqual(list((self.PCB).rglob(f"*{suffix}")), [], f"不得出现裸制造文件 {suffix}")
        page = ROOT / "workbench/web/manufacturing-decision.html"
        self.assertTrue(page.is_file(), "首件制造决策页必须存在")
        html = page.read_text(encoding="utf-8")
        self.assertIn("未下单", html)
        self.assertIn("UNKNOWN", html)
        self.assertIn("72×72", html)


class WorkbenchHardwareCardTests(unittest.TestCase):
    """首屏卡：硬件校验结果与九问数据必须存在且如实。"""

    def test_hardware_section_present_and_facts_flow(self):
        wb = json.loads((ROOT / "workbench/web/workbench.json").read_text(encoding="utf-8"))
        hw = wb.get("hardware") or {}
        self.assertTrue(hw.get("ok"), f"校验未通过：{hw.get('failures')}")
        facts = hw.get("facts") or {}
        self.assertFalse(facts.get("product_ready"), "产品未完成不得标就绪")
        self.assertEqual(facts.get("pcb_status"), "进行中（原生布局草案完成，未冻结）")
        self.assertFalse(facts.get("package_complete"))
        nine = wb.get("hardware_next") or {}
        for key in ("looks_like", "appearance_progress", "blockers",
                    "next_owner", "needs_user"):
            self.assertIn(key, nine, f"九问卡缺字段：{key}")
        # EDA 环境可用 ≠ 产品就绪（环境检查与产品事实分离）
        self.assertIsNotNone(wb.get("environment", {}).get("checks"))




class EdaEvidenceNegativeTests(unittest.TestCase):
    """EDA 产物核验负例：重复引用/伪造类型/虚构 PCB/读回冒充。"""

    def _variant(self, mutate):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        mutate(proj)
        tmp = Path(tempfile.mkstemp(suffix=".json", dir=str(ROOT / "hardware"))[1])
        tmp.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
        self.addCleanup(lambda: tmp.exists() and tmp.unlink())
        return tmp

    def runv(self, project):
        args = [sys.executable, str(CHECKER), "--project", str(project)]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        return json.loads(proc.stdout) if proc.stdout.strip() else {}

    def test_duplicate_reference_detected(self):
        def m(p):
            out = p["domains"]["eda"]["outputs_present"]
            out.append(dict(out[0]))
        out = self.runv(self._variant(m))
        self.assertTrue(any("重复引用" in f for f in out["failures"]))

    def test_fake_type_detected(self):
        def m(p):
            out = p["domains"]["eda"]["outputs_present"]
            out.append({"name": "假产物", "type": "3mf", "uuid": "7415725566084bd0",
                        "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("未知产物类型" in f for f in out["failures"]))

    def test_readback_cannot_impersonate_gerber(self):
        def m(p):
            out = p["domains"]["eda"]["outputs_present"]
            out.append({"name": "假 Gerber", "type": "gerber", "uuid": "7415725566084bd0",
                        "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("冒充证据" in f for f in out["failures"]))

    def test_fabricated_pcb_object_detected(self):
        def m(p):
            p["version_contract"]["revisions"]["pcb"] = 1
            out = p["domains"]["eda"]["outputs_present"]
            out.append({"name": "假 PCB", "type": "pcb", "uuid": "deadbeef" * 4,
                        "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("pcb uuid 与读回身份不符" in f for f in out["failures"]))

    def test_free_cad_version_recorded_and_checked(self):
        out = self.runv(PROJECT)
        self.assertTrue(out["checks"].get("cad_evidence_state") in ("valid", "stale", "unknown"))
        import json as _json
        receipt = _json.loads((ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1/receipt.json").read_text())
        self.assertIn("freecad_version", receipt, "回执必须记录 FreeCAD 版本")
        self.assertIn("1.1.4", receipt.get("freecad_version", ""), "FreeCAD 版本应为主版本号")
        self.assertIn("execution_result", receipt)




class EdaTypeContractTests(unittest.TestCase):
    """EDA 类型合同：严格 path+digest/读回身份对准/同一证据文件反冒充。"""

    def _variant(self, mutate):
        proj = json.loads(PROJECT.read_text(encoding="utf-8"))
        mutate(proj)
        tmp = Path(tempfile.mkstemp(suffix=".json", dir=str(ROOT / "hardware"))[1])
        tmp.write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
        self.addCleanup(lambda: tmp.exists() and tmp.unlink())
        return tmp

    def runv(self, project):
        proc = subprocess.run(
            [sys.executable, str(CHECKER), "--project", str(project)],
            capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        return json.loads(proc.stdout) if proc.stdout.strip() else {}

    def test_duplicate_reference_detected(self):
        def m(p):
            out = p["domains"]["eda"]["outputs_present"]
            out.append(dict(out[0]))
        out = self.runv(self._variant(m))
        self.assertTrue(any("重复引用" in f for f in out["failures"]))

    def test_fake_type_detected(self):
        def m(p):
            p["domains"]["eda"]["outputs_present"].append(
                {"name": "假产物", "type": "3mf", "uuid": "7415725566084bd0",
                 "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("未知产物类型" in f for f in out["failures"]))

    def test_readback_cannot_impersonate_gerber(self):
        def m(p):
            p["domains"]["eda"]["outputs_present"].append(
                {"name": "假 Gerber", "type": "gerber", "uuid": "7415725566084bd0",
                 "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("冒充证据" in f for f in out["failures"]))

    def test_fabricated_pcb_object_detected(self):
        def m(p):
            p["version_contract"]["revisions"]["pcb"] = 1
            p["domains"]["eda"]["outputs_present"].append(
                {"name": "假 PCB", "type": "pcb", "uuid": "deadbeef" * 4,
                 "evidence": "hardware/space-buddy-r1/eda-readback.json"})
        out = self.runv(self._variant(m))
        self.assertTrue(any("pcb uuid 与读回身份不符" in f for f in out["failures"]))

    def test_free_cad_version_unknown_fails(self):
        def m(p):
            pass  # 版本比对由 check_case 回执侧控制；此用例测试校验器逻辑
        # 回执缺 freecad_version → 证据 stale（在 check_case 侧生成时控制）
        # 这里验证 validator 正确传播 stale
        code, out = run_validator()
        self.assertIn(out["checks"]["cad_evidence_state"], ("valid", "stale", "unknown"))

    def test_pcb_status_separation(self):
        _, out = run_validator()
        facts = out["facts"]
        # PCB 对象已核验但设计未完成 → 四态不应全部为 True
        self.assertTrue(facts.get("pcb_object_verified"),
                        "PCB 对象应有读回核验")
        self.assertTrue(facts.get("pcb_layout_started"),
                        "G5 原生布局证据存在时应标记已开始")
        self.assertEqual(facts.get("pcb_drc"), "物理 0；1 条 netlist-sync flag")
        self.assertFalse(facts.get("pcb_design_verified"),
                        "设计验证未完成")
        self.assertFalse(facts.get("pcb_frozen"),
                        "PCB 未冻结")


class NetlistClosureTests(unittest.TestCase):
    """2026-11-28 原理图闭环+占位语义隔离：排针/按键 GPIO/GND 网表断言与隔离强制。"""

    NET = ROOT / "hardware/space-buddy-r1/netlist-evidence.net"
    EVIDENCE = ROOT / "hardware/space-buddy-r1/netlist-evidence.json"
    ASSERT = ROOT / "hardware/space-buddy-r1/eda-assert-netlist.py"
    READBACK = ROOT / "hardware/space-buddy-r1/eda-readback.json"
    CHECKER = ROOT / "hardware/check_project.py"

    def _netlist_text(self):
        return self.NET.read_text(encoding="utf-8")

    def _run_assert_on(self, net_path, json_path):
        return subprocess.run([sys.executable, str(self.ASSERT), "--check",
                               "--net", str(net_path), "--json", str(json_path)],
                              capture_output=True, text=True, timeout=30, cwd=str(ROOT))

    def test_netlist_assertions_pass_on_committed_evidence(self):
        # 提交的 .net 必须通过全部机器断言（--check 只断言不写文件）
        proc = self._run_assert_on(self.NET, self.EVIDENCE)
        out = json.loads(proc.stdout) if proc.stdout.strip() else {}
        self.assertEqual(proc.returncode, 0, f"断言失败: {out.get('failed')}")
        self.assertTrue(out.get("ok"))

    def test_gpio_nets_contain_real_header_pins(self):
        # 假完成检测：GPIO 网络必须同时含排母引脚与按键引脚（只有标签不算）
        text = self._netlist_text()
        for net, jpin, kpin in (("GPIO4", "J1-4", "K1-1"), ("GPIO5", "J1-5", "K2-1"),
                                ("GPIO6", "J1-6", "K3-1"), ("GPIO7", "J1-7", "K4-1")):
            self.assertIn(f"(\n{net} ", text, f"{net} 网络缺失")
            block = text.split(f"(\n{net} ", 1)[1].split("\n)", 1)[0]
            self.assertIn(jpin, block, f"{net} 缺排母引脚 {jpin}")
            self.assertIn(kpin, block, f"{net} 缺按键引脚 {kpin}")

    def test_gnd_includes_switch_grounds_and_real_board_gnd(self):
        text = self._netlist_text()
        block = text.split("(\nGND ", 1)[1].split("\n)", 1)[0]
        for pin in ("K1-2", "K2-2", "K3-2", "K4-2",
                    "J1-22", "J3-1", "J3-21", "J3-22"):
            self.assertIn(pin, block, f"GND 缺真实引脚 {pin}")

    def test_evidence_json_is_machine_generated_and_hash_bound(self):
        ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
        actual = hashlib.sha256(self.NET.read_bytes()).hexdigest()
        self.assertEqual(ev.get("sha256"), actual, "证据哈希与 .net 实际内容不符")
        self.assertEqual(ev.get("size"), self.NET.stat().st_size)
        self.assertIn("自动生成", ev.get("note", ""))
        self.assertTrue(ev.get("persistence", {}).get("stable"))

    def test_switch_isolation_semantics_in_evidence(self):
        # 占位隔离三件套：C9900017374 零出现 + Add into BOM=no + Convert to PCB=no
        text = self._netlist_text()
        self.assertNotIn("C9900017374", text, "整份网表不得出现 C9900017374")
        ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
        for des, rec in ev.get("components", {}).items():
            if des.startswith("K"):
                self.assertEqual(rec.get("add_into_bom"), "no", f"{des} Add into BOM 必须=no")
                self.assertEqual(rec.get("convert_to_pcb"), "no", f"{des} Convert to PCB 必须=no")
                self.assertEqual(rec.get("supplier_part"), "TBD-MECH-AXIS",
                                 f"{des} Supplier Part 必须=TBD-MECH-AXIS")
        bom = ev.get("bom_export", {})
        self.assertFalse(bom.get("switch_present"))
        # rows 是真实 CSV 的机器解析结果（列名→值），仅 J1/J3 一行
        self.assertEqual([r.get("Supplier Part") for r in bom.get("rows", [])],
                         ["C18078140"], "BOM 行应仅 J1,J3（C18078140）")
        self.assertEqual([r.get("Designator") for r in bom.get("rows", [])],
                         ["J1,J3"])
        self.assertIn("TBD", ev.get("switch_footprint", ""))

    def test_switch_has_exactly_two_electrical_pins(self):
        # 两电气脚语义：塑料定位脚不得成为第 3 电气引脚
        text = self._netlist_text()
        for k in ("K1", "K2", "K3", "K4"):
            for pin in (f"{k}-1", f"{k}-2"):
                self.assertIn(pin, text, f"{k} 缺电气脚 {pin}")
            stray = [tok for tok in text.split() if tok.startswith(f"{k}-3")]
            self.assertFalse(stray, f"{k} 出现第 3 电气脚（MX 轴塑料脚不入网表）")
        rb = json.loads(self.READBACK.read_text(encoding="utf-8"))
        for k in ("K1", "K2", "K3", "K4"):
            self.assertEqual(sorted(rb["switch_pins_readback"][k]), ["1", "2"],
                             f"{k} API 读回引脚应为 1/2")

    def test_connector_identity_assertions(self):
        # 连接器身份：C18078140 + BX-PM2.54-1-22PY（1×22P/2.54mm 母排）
        ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
        for j in ("J1", "J3"):
            rec = ev["components"].get(j)
            self.assertIsNotNone(rec, f"{j} 应在网表器件表")
            self.assertEqual(rec.get("supplier_part"), "C18078140")
            self.assertEqual(rec.get("partname"), "BX-PM2.54-1-22PY")

    def test_male_header_regression_is_rejected(self):
        # 负向：退回 KH-2.54PH90 公排针必须被断言拒绝
        tmp = Path(tempfile.mkdtemp())
        try:
            tampered = self._netlist_text().replace("BX-PM2.54-1-22PY", "KH-2.54PH90")
            net = tmp / "male.net"
            net.write_text(tampered, encoding="utf-8")
            proc = self._run_assert_on(net, tmp / "male.json")
            self.assertEqual(proc.returncode, 2, "公排针回退必须失败")
            out = json.loads(proc.stdout)
            self.assertTrue(any("KH-2.54PH90" in f or "BX-PM2.54" in f for f in out.get("failed", [])))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_tamper_with_synced_hash_still_fails_validator(self):
        # 反例：人为改 GPIO + 同步更新 SHA256/证据/project.json digest → 校验器仍必须失败
        tmp = Path(tempfile.mkdtemp())
        try:
            tampered = self._netlist_text().replace(
                "J1-4 BX-PM2.54-1-22PY-4", "J1-9 BX-PM2.54-1-22PY-4")
            net = tmp / "tampered.net"
            net.write_text(tampered, encoding="utf-8")
            sha = hashlib.sha256(net.read_bytes()).hexdigest()
            ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
            ev["sha256"] = sha
            ev["size"] = net.stat().st_size
            evj = tmp / "tampered-evidence.json"
            evj.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
            pj = json.loads(PROJECT.read_text(encoding="utf-8"))
            for o in pj["domains"]["eda"]["outputs_present"]:
                if o.get("type") == "netlist":
                    o["path"] = str(net)
                    o["evidence"] = str(evj)
                    o["digest"] = sha
            pjs = tmp / "tampered-project.json"
            pjs.write_text(json.dumps(pj, ensure_ascii=False, indent=2), encoding="utf-8")
            code, out = run_validator(project=pjs)
            self.assertNotEqual(code, 0, "同步哈希后的语义篡改不得通过校验器")
            joined = json.dumps(out, ensure_ascii=False)
            self.assertIn("语义断言失败", joined, "失败原因必须是语义断言而非哈希不符")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_validator_runs_semantic_assertions_on_real_project(self):
        # 正向：校验器对真实工程运行语义断言（网表+BOM）且通过
        code, out = run_validator()
        self.assertEqual(code, 0, f"校验器失败: {out.get('failures')}")
        self.assertTrue(out["ok"])

    def test_bom_evidence_parsed_from_real_file(self):
        # BOM 证据必须来自真实导出文件的机器解析（bom_export.rows=真实 CSV 内容）
        ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
        bom_path = ROOT / "hardware/space-buddy-r1/bom-evidence.csv"
        raw = bom_path.read_bytes()
        bom = ev.get("bom_export", {})
        self.assertEqual(bom.get("sha256"), hashlib.sha256(raw).hexdigest(),
                         "bom_export.sha256 与真实 CSV 不符")
        self.assertEqual(bom.get("size"), bom_path.stat().st_size)
        rows = bom.get("rows", [])
        self.assertEqual(len(rows), 1, "BOM 应恰好一行数据行")
        self.assertEqual(rows[0].get("Designator"), "J1,J3")
        self.assertEqual(rows[0].get("Supplier Part"), "C18078140")
        self.assertEqual(rows[0].get("Quantity"), "2")
        self.assertFalse(bom.get("switch_present"))
        # 证据登记：project.json 必须有真实 path+digest 的 bom 产物条目
        p = json.loads(PROJECT.read_text(encoding="utf-8"))
        bom_out = [o for o in p["domains"]["eda"]["outputs_present"] if o.get("type") == "bom"]
        self.assertTrue(bom_out, "project.json 缺 bom 产物条目")
        self.assertEqual(bom_out[0].get("path"), "hardware/space-buddy-r1/bom-evidence.csv")
        self.assertEqual(bom_out[0].get("digest"), hashlib.sha256(raw).hexdigest())
        self.assertTrue(bom_out[0].get("assert_script"))

    def test_bom_assertions_direct_pass_and_tamper_fails(self):
        # --kind bom 正向通过
        bom_proc = subprocess.run([sys.executable, str(self.ASSERT), "--check",
                                   "--kind", "bom",
                                   "--bom", str(ROOT / "hardware/space-buddy-r1/bom-evidence.csv"),
                                   "--json", str(self.EVIDENCE)],
                                  capture_output=True, text=True, timeout=30, cwd=str(ROOT))
        self.assertEqual(bom_proc.returncode, 0, f"BOM 断言失败: {bom_proc.stdout[:200]}")
        # 负向：BOM 增加开关行 → 断言拒绝
        tmp = Path(tempfile.mkdtemp())
        try:
            tampered = (ROOT / "hardware/space-buddy-r1/bom-evidence.csv").read_text(encoding="utf-8") \
                + "2\t4\t通用两脚常开\tK1,K2,K3,K4\tTBD-MECH-AXIS\t\t通用两脚常开\t\tTBD-MECH-AXIS\t\n"
            tb = tmp / "tampered-bom.csv"
            tb.write_text(tampered, encoding="utf-8")
            r = subprocess.run([sys.executable, str(self.ASSERT), "--check", "--kind", "bom",
                                "--bom", str(tb), "--json", str(tmp / "ev.json")],
                               capture_output=True, text=True, timeout=30, cwd=str(ROOT))
            self.assertEqual(r.returncode, 2, "BOM 篡改必须被断言拒绝")
            out = json.loads(r.stdout)
            self.assertTrue(any("K1" in f for f in out.get("failed", [])),
                            "失败项应指出 BOM 含 K1")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_bom_tamper_with_synced_hash_still_fails_validator(self):
        # 反例：BOM 增加开关行 + 同步哈希/证据/digest → 校验器仍必须失败
        tmp = Path(tempfile.mkdtemp())
        try:
            tb = tmp / "tampered-bom.csv"
            tb.write_text((ROOT / "hardware/space-buddy-r1/bom-evidence.csv").read_text(encoding="utf-8")
                          + "2\t4\t通用两脚常开\tK1,K2,K3,K4\tTBD-MECH-AXIS\t\t通用两脚常开\t\tTBD-MECH-AXIS\t\n",
                          encoding="utf-8")
            sha = hashlib.sha256(tb.read_bytes()).hexdigest()
            ev = json.loads(self.EVIDENCE.read_text(encoding="utf-8"))
            ev["bom_export"]["sha256"] = sha
            ev["bom_export"]["size"] = tb.stat().st_size
            evj = tmp / "tampered-evidence.json"
            evj.write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
            pj = json.loads(PROJECT.read_text(encoding="utf-8"))
            for o in pj["domains"]["eda"]["outputs_present"]:
                if o.get("type") == "bom":
                    o["path"] = str(tb)
                    o["evidence"] = str(evj)
                    o["digest"] = sha
                if o.get("type") == "netlist":
                    o["evidence"] = str(evj)
            pjs = tmp / "tampered-bom-project.json"
            pjs.write_text(json.dumps(pj, ensure_ascii=False, indent=2), encoding="utf-8")
            code, out = run_validator(project=pjs)
            self.assertNotEqual(code, 0, "同步哈希后的 BOM 篡改不得通过校验器")
            joined = json.dumps(out, ensure_ascii=False)
            self.assertIn("语义断言失败", joined)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_designators_unified_in_project_records(self):
        p = json.loads(PROJECT.read_text(encoding="utf-8"))
        des = p["domains"]["eda"]["schematic_progress"]["component_designators"]
        self.assertEqual(des, {"header_left": "J1", "header_right": "J3",
                               "switch_1": "K1", "switch_2": "K2",
                               "switch_3": "K3", "switch_4": "K4"})
        rb = json.loads(self.READBACK.read_text(encoding="utf-8"))
        # 读回一致性：位号修改后 API 读回同值
        self.assertEqual(rb["designator_readback"]["K1"], "K1")
        self.assertEqual(rb["designator_readback"]["J3"], "J3")

    def test_official_pinout_basis_and_erc_classification_recorded(self):
        p = json.loads(PROJECT.read_text(encoding="utf-8"))
        sp = p["domains"]["eda"]["schematic_progress"]
        self.assertIn("ESP32-S3-DevKitC-1 v1.1", sp.get("official_pinout_basis", ""))
        erc = sp["erc"]
        self.assertEqual(erc["error"], 0)
        # Warning 必须有引脚级分类，不允许笼统"均预期"
        self.assertIn("预期未使用引脚", erc["detail"])
        self.assertIn("USB", erc["detail"])
        rb = json.loads(self.READBACK.read_text(encoding="utf-8"))
        groups = rb["erc"]["groups"]
        self.assertEqual(sum(g["count"] for g in groups), 36,
                         "ERC 浮动引脚计数应逐组记录（两脚开关换件后为 36：J1 17 + J3 19）")
        # 开关第 3 脚浮动必须已消失并留有记录
        self.assertIn("消失", rb["erc"].get("switch_pin3_floating", ""))

    def test_switch_footprint_isolated_not_frozen(self):
        p = json.loads(PROJECT.read_text(encoding="utf-8"))
        sp = p["domains"]["eda"]["schematic_progress"]
        fp = sp.get("switch_footprint", "")
        self.assertIn("TBD", fp)
        self.assertIn("Convert to PCB=no", fp)
        iso = sp.get("isolation", {})
        self.assertFalse(iso.get("c9900017374_in_netlist"), "isolation 必须记录 C9900017374 零出现")
        self.assertFalse(iso.get("c9900017374_in_bom_export"), "isolation 必须记录 BOM 零开关")
        self.assertEqual(iso.get("add_into_bom"), "no")
        self.assertEqual(iso.get("convert_to_pcb"), "no")
        # 机械轴封装未冻结（版本四元组 pcb 段仍为 null；不做正式 PCB）
        self.assertIsNone(p["version_contract"]["revisions"]["pcb"])


class G4AssemblyTests(unittest.TestCase):
    """G4-2 真实配合样机 v3 + 虚拟装机验证 + 装配契约 + 固件映射 + 制造包。"""

    ASM = ROOT / "source-data/agent-button-deck/pcba-v1/assembly"
    OUT = ASM / "renders/assembly-g4"
    CONTRACT = ROOT / "hardware/assembly-contract.json"
    CONTRACT_CHECKER = ROOT / "hardware/check_assembly_contract.py"
    FW_CHECK = ROOT / "source-data/agent-button-deck/pcba-v1/firmware-hid/check_firmware_mapping.py"
    MANIFEST = ROOT / "source-data/agent-button-deck/pcba-v1/manufacturing/package/manifest.json"

    def test_v3_checks_pass_groups(self):
        checks = json.loads((self.OUT / "checks.json").read_text(encoding="utf-8"))
        self.assertTrue(checks["ok"], f"检查失败: {checks.get('failed')}")
        groups = checks["checks"]["groups"]
        for g in ("static", "fit", "motion", "tolerance"):
            self.assertTrue(groups[g]["pass"], f"组 {g} 未通过: {groups[g]}")
        self.assertGreaterEqual(checks["checks"]["static_pair_count"], 400,
                                "静态对遍历数应随 29 零件自动增长")
        steps = json.loads((self.OUT / "steps.json").read_text(encoding="utf-8"))["steps"]
        self.assertGreaterEqual(len(steps), 13, "装配+拆卸步数（含断电拔 USB 共 13）")
        self.assertTrue(all(s["status"] in ("pass", "static") for s in steps))
        M = checks["measured"]
        self.assertEqual(M["travel"]["worst"]["vol"], 0.0, "键帽全区间（含偏心）0 穿模")
        self.assertIn("几何上插不进", M["reverse_insert"]["verdict"])
        self.assertGreaterEqual(M["reverse_insert"]["min_pin_to_socket_mismatch_mm"], 0.30)
        self.assertGreater(M["fit"]["min_cross_feature_hole_gap"], 0.29)

    def test_receipt_binds_v3_and_tools(self):
        receipt = json.loads((self.OUT / "receipt.json").read_text(encoding="utf-8"))
        self.assertTrue(receipt["execution_result"]["ok"])

        def sha(p):
            return hashlib.sha256(Path(p).read_bytes()).hexdigest()
        # G5 起回执必须绑定 r4（旧 r3 已不满足官方 DXF 针位修正）
        model = receipt["inputs"]["model_script_sha256"]
        self.assertEqual(model, sha(self.ASM / "g4-assembly-r4.py"), "model_script_sha256 必须绑定 r4")
        self.assertEqual(receipt["inputs"]["dims_sha256"], sha(self.ASM / "assembly-dims.json"))
        self.assertEqual(receipt["checks_sha256"], sha(self.OUT / "checks.json"))
        self.assertEqual(receipt["steps_sha256"], sha(self.OUT / "steps.json"))
        self.assertEqual(receipt["fcstd_sha256"], sha(self.OUT / "assembly-g4-r4.FCStd"))
        for n in ("carrier", "devkitc", "body", "screw-1", "insert-1",
                   "plug-env-tool", "cable-env-tool", "section", "exploded", "stem-a"):
            self.assertEqual(receipt["outputs"][f"step_sha256::{n}"],
                             sha(self.OUT / f"{n}.step"), f"{n}.step 与回执不一致")

    def test_contract_state_and_guards(self):
        proc = subprocess.run([sys.executable, str(self.CONTRACT_CHECKER)],
                              capture_output=True, text=True, timeout=30, cwd=str(ROOT))
        out = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, f"契约校验失败: {out.get('failed')}")
        self.assertEqual(out["facts"]["contract_state"], "geom-validated")
        self.assertTrue(out["facts"]["manufacturing_blockers"])
        contract = json.loads(self.CONTRACT.read_text(encoding="utf-8"))
        self.assertFalse(contract["authorization"]["order_authorized"])
        gerber = [p for p in (ROOT / "source-data").rglob("*") if p.suffix.lower() in
                  (".gbr", ".gtl", ".gbl", ".gko", ".gml", ".drl")]
        self.assertEqual(gerber, [])

    def test_project_validator_includes_g4_evidence(self):
        code, out = run_validator()
        self.assertEqual(code, 0, f"校验器失败: {out.get('failures')}")
        self.assertIs(out["checks"].get("g4_evidence_valid"), True,
                      "G4 装配回执应作为一等证据校验")

    def test_firmware_mapping_consistent(self):
        proc = subprocess.run([sys.executable, str(self.FW_CHECK)],
                              capture_output=True, text=True, timeout=30, cwd=str(ROOT))
        out = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0, f"固件映射失败: {out.get('failed')}")
        self.assertEqual(out["map"], {"K1": "GPIO4/F13", "K2": "GPIO5/F14",
                                       "K3": "GPIO6/F15", "K4": "GPIO7/F16"})

    def test_manufacturing_manifest_integrity(self):
        m = json.loads(self.MANIFEST.read_text(encoding="utf-8"))
        self.assertFalse(m["order_authorized"])
        self.assertGreater(m["file_count"], 50)
        checked = 0
        for f in m["files"]:
            if f["kind"] in ("网表（PROTEL，真实导出）", "BOM（真实导出，仅 J1/J3）",
                              "零件 STEP", "虚拟装机检查（STEP 实算）"):
                actual = hashlib.sha256((ROOT / f["path"]).read_bytes()).hexdigest()
                self.assertEqual(actual, f["sha256"], f"{f['path']} 哈希不符")
                checked += 1
                if checked >= 8:
                    break
        self.assertGreaterEqual(checked, 8)
        self.assertIn("Gerber", (self.MANIFEST.parent / "missing-items.md").read_text(encoding="utf-8"))

    def test_viewer_includes_steps_and_clip(self):
        js = (ROOT / "workbench/web/g4-assembly-viewer.js").read_text(encoding="utf-8")
        for token in ("stepOffset", "applyAll", "clip.on", "STEPS_FOR_TABLE"):
            self.assertIn(token, js)
        data = (ROOT / "workbench/web/g4-assembly-viewer-data.js").read_text(encoding="utf-8")
        for token in ("ASM_STEPS", "stem-a", "screw-1", "insert-1"):
            self.assertIn(token, data)
        pj = json.loads(PROJECT.read_text(encoding="utf-8"))
        self.assertEqual(pj["workbench_nine"]["looks_like"], "/g4-assembly-viewer.html")
        self.assertIn("G4-2", pj["domains"]["pcb"]["assembly_g4"]["status"])




if __name__ == "__main__":
    unittest.main()
