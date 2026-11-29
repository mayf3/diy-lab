"""Button Deck R1 数据一致性检查（自动防漂移）。

审阅意见（2026-11-27）要求增加自动一致性检查，防止旧串口路线数据回流：
- catalog.json 的 button-deck 现行产物不得把旧串口固件/bridge 当作当前产物，
  也不得在现行描述中出现“115200 串口”这类已被 R1 否定的运行口径；
- productization/projects.json 的 constraint 必须确认原生 USB HID 路线；
- R1 正式视觉基准资产（concept-r1.png）必须存在且被 allowlist 引用；
- environment-status.json 必须保持激活与读写往返的验收链完整。

本文件是数据一致性单测，不访问网络、不读取激活材料。
运行：python3 -m unittest discover -s workbench -p 'test_*.py' -v
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(relpath):
    return json.loads((ROOT / relpath).read_text(encoding="utf-8"))


class ButtonDeckR1ConsistencyTests(unittest.TestCase):
    """内容层断言：路线、文档与界面文案不得回退。

    状态与数量不在本类维护；它们由 workbench/kernel 从工件推导，
    并由 GeneratedWorkbenchConsistencyTests 验证可重建。
    """

    def setUp(self):
        self.projects = load("source-data/productization/projects.json")
        self.env = load("docs/eda/environment-status.json")
        self.button = next(
            (p for p in self.projects["projects"] if p["id"] == "agent-button-deck"), None)

    def test_native_usb_route_is_confirmed_in_project_record(self):
        self.assertIn("HID", self.button["constraint"])
        self.assertIn("OTG", self.button["constraint"])
        self.assertNotIn("需要重新评估", self.button["constraint"])

    def test_serial_runtime_is_not_presented_as_current(self):
        # 现行 project.json 的领域/接口描述不得再宣称串口运行口径。
        project = load("hardware/space-buddy-r1/project.json")
        text = json.dumps(project, ensure_ascii=False)
        self.assertNotIn("115200", text)
        self.assertIn("HID", text)

    def test_r1_revision_doc_exists_and_declares_hid(self):
        doc = ROOT / "source-data/agent-button-deck/pcba-v1/revision-r1-usb-hid.md"
        self.assertTrue(doc.is_file())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("F13", text)
        self.assertIn("原生 USB", text)
        self.assertIn("HID", text)

    def test_interface_contract_declares_r1_route_and_maintenance_scope(self):
        text = (ROOT / "source-data/agent-button-deck/pcba-v1/interface-contract.md").read_text(encoding="utf-8")
        self.assertIn("R1 路线声明", text)
        self.assertIn("降级为烧录/维护附录", text)
        self.assertIn("OTG", text)

    def test_official_visual_baseline_is_space_buddy(self):
        png = ROOT / "source-data/agent-button-deck/pcba-v1/renders/concept-r1.png"
        self.assertTrue(png.is_file() and png.stat().st_size > 10000,
                        "R1 正式视觉基准 PNG 缺失或过小")
        html = (ROOT / "source-data/agent-button-deck/pcba-v1/renders/concept-r1.html").read_text(encoding="utf-8")
        self.assertIn("Space Buddy Deck R1", html)
        self.assertIn("视觉方向已冻结", html)
        self.assertIn("工程尺寸未冻结", html)
        self.assertIn("制造未冻结", html)

    def test_environment_record_keeps_activation_and_round_trip_chain(self):
        self.assertEqual(self.env.get("editor_round_trip"), "passed")
        self.assertTrue(self.env.get("activation_accepted_at"))
        self.assertTrue(self.env.get("editor_round_trip_passed_at"))
        evidence = self.env.get("editor_round_trip_evidence", {})
        self.assertEqual(evidence.get("readback_schematic_marker_found"), True)
        self.assertEqual(evidence.get("readback_pcb_marker_found"), True)

    def test_freeze_states_are_explicit_in_visual_baseline(self):
        html = (ROOT / "source-data/agent-button-deck/pcba-v1/renders/concept-r1.html").read_text(encoding="utf-8")
        for state in ("视觉方向已冻结", "工程尺寸未冻结", "制造未冻结"):
            self.assertIn(state, html,
                          f"三态冻结口径缺失：{state}")


class GeneratedWorkbenchConsistencyTests(unittest.TestCase):
    """单一权威来源：workbench.json 必须可从真实工件重建，catalog 不得含状态。"""

    @classmethod
    def setUpClass(cls):
        cls.catalog = load("workbench/catalog.json")
        cls.generated = load("workbench/web/workbench.json")

    def test_projects_are_presentation_merged(self):
        ids = [p["id"] for p in self.generated["projects"]]
        self.assertEqual(ids, ["christmas-buddy", "space-buddy-r1"])
        for project in self.generated["projects"]:
            meta = self.catalog["projects"][project["id"]]
            self.assertEqual(project["presentation"]["tagline"], meta["tagline"])
            self.assertEqual(project["presentation"]["workspace"], meta["workspace"])

    def test_catalog_contains_no_duplicated_status(self):
        forbidden = {"stages", "artifacts", "status_block", "reference_studies",
                     "stage_label", "freeze", "domain_status", "status_lines"}
        for pid, entry in self.catalog["projects"].items():
            overlap = forbidden & set(entry)
            self.assertFalse(overlap, f"{pid} 仍在 catalog 维护状态字段：{sorted(overlap)}")

    def test_all_documents_exist(self):
        for doc in self.catalog["documents"]:
            self.assertTrue((ROOT / doc["path"]).is_file(), f"文档不存在：{doc['path']}")

    def test_workbench_json_is_reproducible(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "wb.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "workbench/build_data.py"), "--no-probe", "--out", str(out)],
                capture_output=True, text=True, timeout=240, cwd=str(ROOT))
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            fresh = json.loads(out.read_text(encoding="utf-8"))
        def normalize(value):
            if isinstance(value, dict):
                return {k: normalize(v) for k, v in value.items()
                        if k not in {"generated_at", "checked_at"}}
            if isinstance(value, list):
                return [normalize(v) for v in value]
            return value

        current = normalize(json.loads(json.dumps(self.generated)))
        fresh = normalize(fresh)
        for payload in (current, fresh):
            payload.pop("environment", None)  # 实时探针在 --no-probe 下为空
            payload.pop("environment_ok", None)
        self.assertEqual(current, fresh,
                         "workbench.json 与重建结果不一致：派生视图被手工编辑")

    def test_derived_counts_match_sources(self):
        verification = load("source-data/christmas-buddy/proof/verification.json")
        manifest = load("source-data/christmas-buddy/m5_manifest.json")
        state = next(p for p in self.generated["projects"] if p["id"] == "christmas-buddy")
        self.assertEqual(state["proof"]["theorem_count"]["value"], len(verification["theorems"]))
        self.assertEqual(state["artifacts"]["bound"]["value"],
                         sum(1 for e in manifest["artifacts"] if e["status"] == "BOUND"))
        self.assertEqual(state["artifacts"]["not_yet"]["value"], len(manifest["not_yet"]))

    def test_space_buddy_readiness_is_computed_not_declared(self):
        state = next(p for p in self.generated["projects"] if p["id"] == "space-buddy-r1")
        self.assertTrue(state["ok"])
        self.assertFalse(state["facts"]["product_ready"])
        self.assertFalse(state["release"]["manufacturing"]["authorized"])


class ZeroSolderConstraintTests(unittest.TestCase):
    """零焊接核心约束必须贯穿 spec/模型/CAD 任务书/交付方案，防止工序转嫁给用户。"""

    def setUp(self):
        base = ROOT / "source-data/agent-button-deck/pcba-v1"
        self.spec = (base / "space-buddy-r1-spec.md").read_text(encoding="utf-8")
        self.models = (base / "models-r1.md").read_text(encoding="utf-8")
        self.taskbook = (base / "g2-case-cad-taskbook.md").read_text(encoding="utf-8")
        plan_path = base / "factory-delivery-plan.md"
        self.assertTrue(plan_path.is_file(), "factory-delivery-plan.md 缺失")
        self.plan = plan_path.read_text(encoding="utf-8")

    def test_zero_solder_is_propagated_through_all_stages(self):
        self.assertIn("零焊接核心约束", self.spec)
        self.assertIn("G8 否决项", self.spec)
        self.assertIn("零焊接（P0", self.models)
        self.assertIn("免焊接独立复装", self.models)
        self.assertIn("G2-0 主体与底座先行", self.taskbook)
        self.assertIn("零焊接验证（P0）", self.taskbook)

    def test_factory_plan_covers_all_seven_capabilities(self):
        for capability in ("PCB 制板", "SMT 贴片", "MX 机械轴通孔插件焊",
                           "排母/连接器插件焊", "客供特殊元件代焊",
                           "外壳 3D 打印", "不同颜色零件分别制造"):
            self.assertIn(capability, self.plan, f"能力表缺行：{capability}")
        self.assertIn("SMT 能力 ≠ 插件焊接能力", self.plan,
                      "不得把 SMT 能力等同于插件焊接能力")
        self.assertIn("未上架的器件可以邮寄到嘉立创焊接", self.plan,
                      "客供件代焊依据必须引用官方帮助文档")
        self.assertIn("不得转嫁焊接给用户", self.plan)

    def test_real_dimensions_gate_for_openings(self):
        self.assertIn("必须由真实元件尺寸确定", self.taskbook,
                      "键帽孔/轴孔/固定孔/USB 开孔必须由真实元件尺寸确定")


class UserFacingDeliveryTests(unittest.TestCase):
    """用户视角交付物：采购与组装说明必须保持零焊接、不代付、无术语门槛。"""

    def setUp(self):
        base = ROOT / "source-data/agent-button-deck/pcba-v1"
        self.batch1 = (base / "bom-batch1-user.md").read_text(encoding="utf-8")
        self.guide = (base / "assembly-guide-draft.md").read_text(encoding="utf-8")
        self.talk = (base / "jlc-dfm-checklist.md").read_text(encoding="utf-8")

    def test_batch1_has_six_elements_and_no_auto_purchase(self):
        for kw in ("兼容性依据", "备选", "下单链接", "价格", "确认", "预算", "UNKNOWN", "证据日期"):
            self.assertIn(kw, self.batch1, f"第一批清单缺要素：{kw}")
        for sku in ("Gazzew Boba U4", "ESP32-S3-DevKitC-1-N8R8"):
            self.assertIn(sku, self.batch1, f"第一批清单缺准确 SKU：{sku}")
        self.assertIn("自行下单付款", self.batch1, "必须写明由负责人本人下单付款")
        self.assertIn("U4T 不是静音轴", self.batch1, "型号警示必须保留")

    def test_assembly_guide_is_solder_free(self):
        self.assertIn("全篇没有任何焊接", self.guide)
        for banned in ("焊接步骤", "烙铁", "飞线"):
            self.assertNotIn(banned, self.guide.split("维护")[1] if "维护" in self.guide else self.guide)
        self.assertIn("维护", self.guide)
        self.assertIn("不需要任何焊接工具", self.guide)

    def test_dfm_script_covers_switch_and_materials(self):
        self.assertIn("手插", self.talk)
        self.assertIn("邮寄", self.talk)
        self.assertIn("华秋", self.talk, "外部供应商预案必须留名")


class CaseViewerAssetTests(unittest.TestCase):
    """G2-0 外壳查看器三件套必须存在且互相引用（防生成产物漂移）。"""

    def test_viewer_files_exist_and_reference_each_other(self):
        web = ROOT / "workbench/web"
        html = web / "case-r1-viewer.html"
        js = web / "case-r1-viewer.js"
        data = web / "case-r1-viewer-data.js"
        for f in (html, js, data):
            self.assertTrue(f.is_file(), f"缺少 {f.name}")
        text = html.read_text(encoding="utf-8")
        self.assertIn("case-r1-viewer-data.js", text)
        self.assertIn("case-r1-viewer.js", text)
        self.assertGreater(data.stat().st_size, 100_000, "网格数据过小，疑似生成失败")
        self.assertIn("CASE_DATA", data.read_text(encoding="utf-8")[:200])

    def test_case_model_and_placeholders_exist(self):
        out = ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1"
        for name in ("case-r1-body", "case-r1-base", "case-r1-cap-a",
                     "case-r1-cap-b", "case-r1-cap-c", "case-r1-cap-d"):
            self.assertTrue((out / f"{name}.step").is_file(), f"缺少 {name}.step")
            self.assertTrue((out / f"{name}.stl").is_file(), f"缺少 {name}.stl")
        dims = json.loads((out / "dims.json").read_text(encoding="utf-8"))
        self.assertIn("不得标 Manufacturable", dims["rule"], "占位模型必须声明禁止标 Manufacturable")

    def test_dimension_sources_are_typed_and_honest(self):
        out = ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1"
        dims = json.loads((out / "dims.json").read_text(encoding="utf-8"))["sources"]
        # 三态分级 + 页码/测量方式/冻结状态登记
        for key, d in dims.items():
            self.assertIn(d["status"], ("confirmed-official", "awaiting-measure", "placeholder"),
                          f"{key} 的状态必须是三态之一")
            for field in ("doc", "measure", "freeze"):
                self.assertIn(field, d, f"{key} 缺少 {field} 登记")
        # 官方标注 vs 图纸估读 vs 占位 三类必须区分
        self.assertEqual(dims["board_outline"]["source"], "official-doc")
        self.assertIn("62.74", dims["board_outline"]["value"])
        self.assertEqual(dims["usb_zone_8mm"]["source"], "official-doc")
        self.assertIn("不可与 62.74 相加", dims["usb_zone_8mm"]["value"],
                      "8.00mm 的含义必须显式声明，禁止直接相加成总长")
        self.assertIn("≈70.7", dims["board_envelope"]["value"])
        self.assertEqual(dims["board_envelope"]["source"], "official-drawing-read",
                         "整板包络是估读综合，不得标 official-doc")
        self.assertEqual(dims["usb_types"]["source"], "official-doc")
        self.assertIn("J2", dims["usb_types"]["value"])
        self.assertIn("J4", dims["usb_types"]["value"])
        self.assertEqual(dims["usb_ports"]["source"], "official-drawing-read",
                         "中心距是图纸估读")
        self.assertEqual(dims["keys"]["status"], "awaiting-measure", "键帽机构等样轴实测")
        self.assertEqual(dims["boss"]["status"], "placeholder", "PCB 螺柱等 G4 板框")

    def test_geometry_checks_all_green(self):
        out = ROOT / "source-data/agent-button-deck/pcba-v1/cad/renders/case-r1"
        checks = json.loads((out / "checks.json").read_text(encoding="utf-8"))
        self.assertTrue(checks["ok"], f"几何检查未全绿：{checks['failed']}")
        for key in ("body_base_interference_vol", "body_caps_interference_vol",
                    "base_caps_interference_vol"):
            self.assertEqual(checks["checks"][key], 0, f"{key} 必须为零干涉")
        # 双开口必须是真实几何结论（截面分段+中心距+贯穿），不是参数复读
        self.assertTrue(checks["checks"]["rear_wall_two_openings"], "背壁截面必须有两个分离开口")
        self.assertTrue(checks["checks"]["usb_two_openings_geometric"])
        self.assertEqual(checks["measured"]["usb_center_distance"], 12.5)
        self.assertEqual(checks["measured"]["usb_opening_widths"], [11.2, 11.2])
        self.assertTrue(checks["checks"]["usb_holes_through_wall"], "开孔必须贯穿背壁")
        self.assertTrue(checks["checks"]["usb_plug_envelope_passes"], "插头包络必须可通过")
        self.assertTrue(checks["checks"]["usb_envelope_vs_base_clear"], "包络不得撞底座裙壁")
        self.assertTrue(checks["checks"]["assembly_body_in_base"], "主体必须完整落入底座开口")
        self.assertIn("check_case.py", checks.get("note", ""), "checks 必须声明由 STEP 重算")

    def test_checker_negative_selftest_is_documented_and_runnable(self):
        checker = (ROOT / "source-data/agent-button-deck/pcba-v1/cad/check_case.py")
        text = checker.read_text(encoding="utf-8")
        self.assertIn("G2_OUT", text, "检查器必须支持环境变量指定产物目录")
        self.assertIn("self_test", text, "检查器必须内置负向自检")
        self.assertIn("neg_boss_corner_collision_detected", text)
        self.assertIn("neg_small_pocket_detected", text)
        run_doc = (ROOT / "source-data/agent-button-deck/pcba-v1/cad/g2-case-r1.py").read_text(encoding="utf-8")
        # 运行方式必须写进脚本头注释（freecadcmd 对部分目录静默不执行，用捆绑 python 直跑）
        self.assertIn("PYTHONPATH", run_doc + text, "运行方式文档必须存在")


if __name__ == "__main__":
    unittest.main()


class StatusBlockTests(unittest.TestCase):
    """状态不再由 catalog 维护：必须从项目文件与校验器推导。"""

    def setUp(self):
        self.generated = load("workbench/web/workbench.json")
        self.state = next(
            (p for p in self.generated["projects"] if p["id"] == "space-buddy-r1"), None)
        self.project = load("hardware/space-buddy-r1/project.json")

    def test_state_is_derived_with_evidence(self):
        self.assertIsNotNone(self.state)
        facts = self.state["facts"]
        for field in ("quad", "cad_evidence_state", "product_ready", "package_missing"):
            self.assertIn(field, facts, f"派生事实缺少字段：{field}")
        self.assertFalse(facts["product_ready"])

    def test_eda_ready_is_not_design_ready(self):
        self.assertIn("EDA 环境", self.project.get("guard", {}).get("product_ready_note", "")
                      or json.dumps(self.project, ensure_ascii=False))
        self.assertFalse(self.state["facts"]["design_ready"])

    def test_nine_questions_are_kept_as_declared_project_record(self):
        nine = self.state.get("nine") or {}
        for key in ("looks_like", "cad_done", "factory_can", "blockers",
                    "next_owner", "needs_user"):
            self.assertIn(key, nine, f"九问卡缺字段：{key}")
        # 九问来自项目文件（DECLARED），不是工作台第二份状态
        for key, value in (self.project.get("workbench_nine") or {}).items():
            self.assertEqual(nine.get(key), value, f"九问字段被改写：{key}")
        self.assertIn("appearance_progress", nine)


class ReferenceStudiesTests(unittest.TestCase):
    """参考工程研究：只登记来源/许可/模式，不得复制第三方文件。"""

    def setUp(self):
        self.catalog = load("workbench/catalog.json")
        self.doc = ROOT / "source-data/agent-button-deck/pcba-v1/reference-studies/hachimodock-study.md"
        self.text = self.doc.read_text(encoding="utf-8")

    def test_study_doc_is_in_documents_allowlist(self):
        allowlisted = [d for d in self.catalog["documents"]
                       if d.get("id") == "hachimodock-study"]
        self.assertTrue(allowlisted, "研究文档必须登记进 documents allowlist")
        self.assertEqual(allowlisted[0]["path"], "source-data/agent-button-deck/pcba-v1/reference-studies/hachimodock-study.md")
        self.assertTrue((ROOT / allowlisted[0]["path"]).is_file())

    def test_study_doc_exists_and_declares_no_copy_rule(self):
        self.assertTrue(self.doc.is_file(), "hachimodock-study.md 缺失")
        for needle in ("SHA256", "不复制", "四列", "完成度四态"):
            self.assertIn(needle, self.text)

    def test_license_and_boundary_recorded(self):
        self.assertIn("SDFL-PPO", self.text)
        self.assertIn("非商业", self.text)

    def test_tasks_map_to_g2_g4_g6_without_new_gates(self):
        for gate in ("G2", "G4", "G6"):
            self.assertIn(gate, self.text, f"缺少 {gate} 显式任务映射")

    def test_no_third_party_files_committed_into_repo(self):
        ref_dir = ROOT / "source-data/agent-button-deck/pcba-v1/reference-studies"
        for f in ref_dir.iterdir():
            self.assertIn(f.suffix, {".md"},
                          f"参考研究目录出现非文档文件 {f.name}（不得复制第三方工程文件）")

class ComponentRegistryTests(unittest.TestCase):
    """实物尺寸统一登记表必须存在且区分来源等级；DFM 话术必须具体到 SKU。"""

    def setUp(self):
        base = ROOT / "source-data/agent-button-deck/pcba-v1"
        self.registry = (base / "component-dimensions-registry.md").read_text(encoding="utf-8")
        self.dfm = (base / "jlc-dfm-checklist.md").read_text(encoding="utf-8")
        self.batch1 = (base / "bom-batch1-user.md").read_text(encoding="utf-8")

    def test_registry_covers_all_components_with_graded_sources(self):
        for comp in ("ESP32-S3-DevKitC-1", "机械轴", "排母", "PCB 载板"):
            self.assertIn(comp, self.registry, f"登记表缺部件：{comp}")
        for level in ("官方文档", "官方图纸估读", "标准推算", "实物测量", "待定"):
            self.assertIn(level, self.registry, f"登记表缺来源等级：{level}")
        self.assertIn("不能改标为「实物测量」", self.registry,
                      "估读与实测的边界必须显式声明")

    def test_dfm_inquiry_names_specific_switch_not_generic(self):
        self.assertIn("Boba U4", self.dfm, "DFM 询问必须点名具体轴体候选")
        self.assertIn("15.6×15.6", self.dfm, "DFM 询问必须给出轴体外廓")
        self.assertIn("不能仅凭", self.dfm, "通用插件声明不构成轴体代焊证据")
        self.assertIn("手插 + 后焊", self.dfm)

    def test_batch1_marks_unverified_items_honestly(self):
        self.assertIn("预焊排针", self.batch1, "预焊排针必须要求核对")
        self.assertIn("UNKNOWN", self.batch1, "核实失败的项必须显式标 UNKNOWN")
        self.assertIn("证据日期", self.batch1, "每项必须标注证据日期")
        self.assertNotIn("$5.47 × 4 颗", self.batch1, "整包价格不得当作单颗×4 报价")
        self.assertIn("U4T 不是静音轴", self.batch1)


if __name__ == "__main__":
    unittest.main()
