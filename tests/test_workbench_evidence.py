"""Offline checks for project snapshots, evidence levels and versioned document reads."""
import hashlib
import http.client
import json
import os
import shutil
import subprocess
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from workbench import serve
from workbench.kernel import conformance, derive, receipts, sources, verify


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bind_report(root, report, receipt):
    path = root / "source-data/christmas-buddy/proof/verification.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(report).encode()
    path.write_bytes(raw)
    return dict(receipt, report_sha256=digest(raw))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.web = self.root / "workbench/web"
        self.web.mkdir(parents=True)
        self.app = serve.Workbench(self.root)

    def test_source_and_digest_identify_one_read(self):
        path = self.root / "record.json"
        first, second = b'{"rev":1}', b'{"rev":2}'
        original = Path.open

        def replace_on_reopen(file, *args, **kwargs):
            if file == path and opened:
                with original(file, "wb") as out:
                    out.write(second)
            opened.append(file)
            return original(file, *args, **kwargs)

        src = sources.ProjectSources("demo", "Demo", self.root, ".")
        for load in (src.load, src.load_text):
            path.write_bytes(first)
            opened = []
            with patch.object(Path, "open", replace_on_reopen):
                result = load("record", path.name)
            self.assertIn(result.data, ({"rev": 1}, first.decode()))
            self.assertEqual(result.sha256, digest(first))
            self.assertEqual(opened, [path])

    def test_document_change_and_recovery(self):
        (self.web / "workbench.json").write_text(json.dumps({
            "projects": [], "documents": [{"id": "guide", "path": "guide.md"}]}))
        path = self.root / "guide.md"
        server = serve.WorkbenchServer(("127.0.0.1", 0), self.app)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def get(target):
            client = http.client.HTTPConnection(*server.server_address, timeout=3)
            try:
                client.request("GET", target)
                response = client.getresponse()
                return response.status, response.read()
            finally:
                client.close()

        plain = "/documents/guide"
        link = plain + "?sha256=" + digest(b"v1")
        path.write_bytes(b"v1")
        self.assertEqual(get(link), (200, b"v1"))
        path.write_bytes(b"v2")
        status, body = get(link)
        self.assertEqual(status, 409)
        self.assertNotIn(b"v2", body)
        self.assertEqual(get(plain), (200, b"v2"))
        self.assertEqual(get(link + "&sha256=" + digest(b"v2"))[0], 400)
        self.assertEqual(get(plain + "?sha256=")[0], 400)
        path.unlink()
        self.assertEqual(get(link)[0], 404)
        path.write_bytes(b"v1")
        self.assertEqual(get(link), (200, b"v1"))

    def trace(self, receipt, status="TESTED", kind="script", theorem="t"):
        entry = {"id": "claim", "model": {"theorems": [theorem] if theorem else []},
                 "runtime": {"status": status, "kind": kind, "receipt": "run"}}
        report = {"result": "PASS", "theorems": {"Demo.t": []}}
        records = {"lean_proof": bind_report(self.root, report, receipt), "run": receipt} if receipt else {}
        return verify.build(self.root, {"entries": [entry]}, report, {}, records, {}, [])

    def test_evidence_matrix(self):
        current = {"status": "PASS", "stale": False}
        for record, proof, conclusion in [
            (current, "ok", "script-verified"),
            (dict(current, stale=True), "stale", "unknown"),
            (dict(current, status="FAIL"), "failed", "unknown"),
            ({"status": "PASS"}, "unknown", "unknown"),
            (None, "missing", "unknown"),
            (current, "ok", "script-verified"),
        ]:
            with self.subTest(record=record):
                block = self.trace(record)
                item = block["entries"][0]
                self.assertEqual(item["layers"]["proof"]["status"], proof)
                self.assertEqual(item["conclusion"], conclusion)
                self.assertEqual(block["summary"]["script_verified"], int(proof == "ok"))
        for theorem, expected in [(None, "n/a"), ("other", "missing"), ("Demo.t", "ok")]:
            self.assertEqual(self.trace(current, theorem=theorem)["entries"][0]["layers"]["proof"]["status"], expected)
        self.assertEqual(self.trace(current, kind="simulation")["summary"]["simulation_only"], 1)
        for record in (current, None):
            self.assertEqual(self.trace(record, status="RUNTIME")["summary"]["runtime_verified"], 0)

    def test_proof_truth_table(self):
        # report × mapping × receipt × freshness × report binding. Independent script PASS.
        for result, violations, theorem, passed, stale, bound in product(
            ("PASS", "FAIL"), ([], ["issue"]), ("t", "missing", None),
            ("PASS", "FAIL"), (True, False, None), (True, False),
        ):
            report = {"result": result, "theorems": {"Demo.t": []}, "violations": violations}
            lean = bind_report(self.root, report, {"status": passed, "stale": stale})
            if not bound:
                lean.pop("report_sha256")
            records = {"lean_proof": lean, "run": {"status": "PASS", "stale": False}}
            entry = {"model": {"theorems": [theorem] if theorem else []},
                     "runtime": {"receipt": "run", "status": "TESTED", "kind": "script"}}
            item = verify.build(self.root, {"entries": [entry]}, report, {}, records, {}, [])["entries"][0]
            expected = (result == "PASS" and not violations and theorem == "t"
                        and passed == "PASS" and stale is False and bound)
            self.assertEqual(item["layers"]["proof"]["status"] == "ok", expected, (report, entry, records))
            self.assertEqual(item["conclusion"], "script-verified")

    def test_missing_freshness_survives_projection(self):
        record = {"status": "PASS"}
        src = sources.ProjectSources("demo", "Demo", self.root, ".")
        state = derive.derive_evidence(src, {"run": record})
        self.assertIsNone(state["checks"]["receipts"]["run"]["stale"])
        self.assertFalse(derive._lean_currency({"lean_proof": record})[0])

    def test_incomplete_trace_does_not_hide_another_project(self):
        data = {"projects": [{"id": "one"}, {"id": "two"}],
                "verify": {"one": {"entries": [{}]}, "two": self.trace(None)}}
        (self.web / "workbench.json").write_text(json.dumps(data))
        blocks = self.app.view()["verify"]
        self.assertEqual(blocks["one"]["error"], "invalid_trace")
        self.assertEqual(blocks["two"]["summary"]["unknown"], 1)

    def test_old_view_is_corrected_in_memory_for_its_own_project(self):
        trace = self.trace({"status": "PASS", "stale": False})
        def project(pid, stale):
            record = {"value": "PASS", "stale": stale}
            return {"id": pid, "checks": {"receipts": {"lean_proof": record, "run": record}}}
        trace["entries"][0]["layers"]["proof"].pop("violations", None)
        data = {"projects": [project("first", False), project("second", True)],
                "verify": {"first": trace, "second": trace}}
        path = self.web / "workbench.json"
        path.write_text(json.dumps(data))
        view = self.app.view()["verify"]
        self.assertEqual(view["first"]["summary"]["script_verified"], 1)
        self.assertEqual(view["second"]["summary"]["script_verified"], 0)
        self.assertEqual(view["second"]["entries"][0]["layers"]["proof"]["status"], "stale")
        self.assertEqual(json.loads(path.read_text()), data)
        data["projects"][1] = project("second", False)
        path.write_text(json.dumps(data))
        self.assertEqual(self.app.view()["verify"]["second"]["summary"]["script_verified"], 1)


class TheoremOwnershipTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        base = self.root / "source-data/christmas-buddy"
        self.proof = base / "proof"
        self.src = self.proof / "src"
        self.src.mkdir(parents=True)
        (base / "tasks").mkdir()
        (base / "tasks/product-spec.json").write_text("{}")
        (self.src / "Demo.lean").write_text("namespace Demo\ntheorem t : True := by trivial\nend Demo\n")

    def check_mapping(self, names, expected, *, refs=("t",), module="Demo", stale=False):
        trace = {"scope_limitation": "synthetic", "entries": [{
            "id": "item", "model": {"module": module, "theorems": list(refs)},
            "runtime": {"status": "NOT_YET", "reason": "fixture"}}]}
        report = {"result": "PASS", "theorems": dict.fromkeys(names, [])}
        lean = bind_report(self.root, report, {"status": "PASS", "stale": stale})
        errors, _ = conformance.validate(self.root, trace)
        self.assertEqual(not errors, expected in ("ok", "stale"), errors)
        block = verify.build(self.root, trace, report, {}, {"lean_proof": lean}, {}, [])
        layers = block["entries"][0]["layers"]
        self.assertEqual(layers["proof"]["status"], expected)
        verify.apply_receipts(block, {"lean_proof": dict(lean, value="PASS")})
        self.assertEqual(layers["proof"]["status"], expected)
        return layers["model"]

    def test_collisions_exact_names_and_recovery(self):
        for names in (["Else.t"], ["Else.t", "X.t"], ["Demo.t", "Else.t"],
                      ["Else.t", "Demo.t"], ["Demo.other"], ["t"]):
            with self.subTest(names=names):
                self.check_mapping(names, "missing")
        self.check_mapping(["Demo.t", "Else.t"], "ok", refs=("Demo.t",))
        self.check_mapping(["Else.t"], "missing", refs=("Else.t",))
        self.check_mapping(["Demo.t"], "missing", refs=("t", "other"))
        self.check_mapping(["Demo.t"], "stale", stale=True)
        self.assertEqual(self.check_mapping(["Demo.t"], "ok")["theorems"], ["Demo.t"])

    def test_shared_namespace_requires_own_declaration(self):
        path = self.src / "Other.lean"
        self.check_mapping(["Demo.t"], "missing", module="Other")
        path.write_text("namespace Demo\n/-\ntheorem t : True := by trivial\n-/\n"
                        "theorem s : True := by trivial\nend Demo\n")
        self.check_mapping(["Demo.t"], "missing", module="Other")
        result = self.check_mapping(["Demo.s"], "ok", refs=("s",), module="Other")
        self.assertEqual(result["theorems"], ["Demo.s"])
        self.check_mapping(["Demo.s"], "missing", refs=("s",))

    def test_nested_comment_is_not_a_declaration(self):
        (self.src / "Other.lean").write_text(
            "namespace Demo\n/- outer /- inner -/\ntheorem t : True := by trivial\n-- -/\n"
            "theorem s : True := by trivial\nend Demo\n")
        self.check_mapping(["Demo.t", "Demo.s"], "missing", module="Other")

    def test_conformance_inputs_follow_module_source(self):
        def digest():
            return receipts.input_snapshot(self.root, "christmas-buddy", "conformance")["digest"]

        path = self.src / "Demo.lean"
        original = path.read_bytes()
        before = digest()
        path.write_bytes(original.replace(b"theorem t", b"theorem u"))
        self.assertNotEqual(digest(), before)
        path.write_bytes(original)
        self.assertEqual(digest(), before)

    def test_unscoped_and_historical_lookup(self):
        self.check_mapping(["Demo.t", "Else.t"], "missing", module=None)
        self.check_mapping(["Demo.t", "Else.t"], "ok", refs=("Demo.t",), module=None)
        self.check_mapping(["Demo.t"], "ok", module=None)
        self.check_mapping(["t"], "missing", module=None)
        layers = {"model": {"status": "ok", "module": "Demo", "theorems": ["t"]},
                  "proof": {"status": "ok", "result": "PASS"}, "runtime": {}}
        block = {"entries": [{"layers": layers}]}
        for stale, expected in [(False, "unknown"), (True, "stale"), (False, "unknown")]:
            verify.apply_receipts(block, {"lean_proof": {"value": "PASS", "stale": stale}})
            self.assertEqual(layers["model"]["status"], "unknown")
            self.assertEqual(layers["proof"]["status"], expected)
        self.assertEqual(layers["proof"]["result"], "PASS")
        # 旧视图即使保留了全名，也未核过声明模块。重新生成才可恢复。
        layers["model"].update(status="ok", theorems=["Demo.t"])
        verify.apply_receipts(block, {"lean_proof": {"value": "PASS", "stale": False}})
        self.assertEqual(layers["proof"]["status"], "unknown")
        self.check_mapping(["Demo.t"], "ok")


class ReportBindingTests(unittest.TestCase):
    project = "christmas-buddy"

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        proof = self.root / "source-data" / self.project / "proof"
        (proof / "src").mkdir(parents=True)
        self.module = proof / "src/Demo.lean"
        # 模块 Demo 与命名空间 Shared 不同。短名、全名走同一条归属检查。
        self.module.write_text("namespace Shared\ntheorem s : True := by trivial\n"
                               "theorem t : True := by trivial\nend Shared\n")
        self.query = proof / "Axioms.lean"
        self.query.write_text("import Demo\n#print axioms Shared.s\n")
        self.report = proof / "verification.json"
        self.trace = {"entries": [{"id": t, "model": {"module": "Demo", "theorems": [t]},
                                    "runtime": {"status": "NOT_YET"}} for t in ("s", "Shared.t")]}
        if os.environ.get("DIY_TEST_LEAN") == "1":
            # 只复制检查器源码。合成包没有外部依赖，先生成清单以固定 A4 输入。
            checker = Path(__file__).resolve().parents[1] / "workbench/verify_proof.py"
            shutil.copyfile(checker, proof / "verify_proof.py")
            (proof / "lean-toolchain").write_text("leanprover/lean4:v4.19.0\n")
            (proof / "lakefile.toml").write_text(
                'name = "Check"\ndefaultTargets = ["Demo"]\n[[lean_lib]]\nname = "Demo"\nsrcDir = "src"\n')
            subprocess.run(["lake", "build"], cwd=proof, check=True, capture_output=True, timeout=60)
            return
        fingerprint = patch.object(receipts, "toolchain_fingerprint", return_value={"lean": "fixture"})
        fingerprint.start()
        self.addCleanup(fingerprint.stop)
        (proof / "verify_proof.py").write_text(r"""
import hashlib, json, sys
from pathlib import Path
p = Path(__file__).parent
name = (p / 'Axioms.lean').read_text().split()[-1]
raw = json.dumps({'result': 'PASS', 'theorems': {name: []}}).encode()
(p / 'verification.json').write_bytes(raw)
if '--report-sha256' in sys.argv:
    print('verification.json sha256=' + hashlib.sha256(raw).hexdigest())
print('[PASS] 1 theorem')
""")

    def run_proof(self):
        record = receipts.run_check(self.root, self.project, "lean_proof")
        self.assertEqual(record["status"], "PASS", record["output_tail"])
        self.assertEqual(record["report_sha256"], digest(self.report.read_bytes()))
        self.assertEqual(record["output_sha256"], digest((record["output_tail"] + "\n").encode()))
        return record

    def check_view(self, expected, *, stale=False):
        records = receipts.load_receipts(self.root, self.project)
        self.assertIs(records["lean_proof"]["stale"], stale)
        src = sources.proof_sources(self.root)
        project = derive.derive_evidence(src, records)
        for report in (src.files["verification"], src.get("verification") or {}):
            block = verify.build(self.root, self.trace, report, {}, records, {}, [])
            def statuses():
                return [e["layers"]["proof"]["status"] for e in block["entries"]]
            self.assertEqual(statuses(), expected)
            verify.apply_receipts(block, project["checks"]["receipts"])
            self.assertEqual(statuses(), expected)
        self.assertEqual(project["proof"]["result"]["evidence"] == "PROVEN", "ok" in expected)
        return project, block

    def test_same_inputs_replacement_deletion_restoration_and_new_run(self):
        first = self.run_proof()
        old = self.report.read_bytes()
        self.check_view(["ok", "missing"])
        other = old.replace(b"Shared.s", b"Shared.t")
        records = receipts.load_receipts(self.root, self.project)
        # 字典调用也不能借用磁盘上另一份报告的摘要。
        block = verify.build(self.root, self.trace, json.loads(other), {}, records, {}, [])
        self.assertEqual(block["entries"][1]["layers"]["proof"]["status"], "unknown")
        self.report.write_bytes(other)
        self.check_view(["missing", "unknown"])
        self.report.write_bytes(old + b"\n")
        self.check_view(["unknown", "missing"])
        self.report.unlink()
        self.check_view(["missing", "missing"])
        self.report.write_bytes(old)
        self.check_view(["ok", "missing"])
        source = self.module.read_bytes()
        self.module.write_bytes(source + b"\n")
        self.check_view(["stale", "missing"], stale=True)
        self.module.write_bytes(source)
        self.check_view(["ok", "missing"])
        self.report.write_bytes(other)
        rerun = self.run_proof()
        self.assertEqual(first["input_digest"], rerun["input_digest"])
        self.check_view(["ok", "missing"])
        self.query.write_text("import Demo\n#print axioms Shared.t\n")
        second = self.run_proof()
        self.assertEqual(first["output_tail"].splitlines()[1:], second["output_tail"].splitlines()[1:])
        self.assertNotEqual(first["report_sha256"], second["report_sha256"])
        self.check_view(["missing", "ok"])

    def test_replace_after_writer_before_receipt(self):
        run = subprocess.run
        original = []

        def replace(cmd, *args, **kwargs):
            done = run(cmd, *args, **kwargs)
            if any(str(arg).endswith("verify_proof.py") for arg in cmd):
                original.append(self.report.read_bytes())
                self.report.write_bytes(original[0].replace(b"Shared.s", b"Shared.t"))
            return done

        with patch.object(receipts.subprocess, "run", replace):
            record = receipts.run_check(self.root, self.project, "lean_proof")
        self.assertEqual(len(original), 1)
        self.assertEqual(record["report_sha256"], digest(original[0]))
        self.check_view(["missing", "unknown"])
        self.report.write_bytes(original[0])
        self.check_view(["ok", "missing"])

    def test_no_unique_writer_digest_cannot_claim_existing_report(self):
        record = self.run_proof()
        line = "verification.json sha256=" + record["report_sha256"] + "\n"
        for output in ("", line + line, line + "verification.json sha256=bad\n"):
            with self.subTest(output=output), patch.object(
                receipts.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output, "")
            ):
                unbound = receipts.run_check(self.root, self.project, "lean_proof")
            self.assertNotIn("report_sha256", unbound)
            self.check_view(["unknown", "missing"])

    @unittest.skipUnless(os.environ.get("DIY_TEST_LEAN") == "1", "需要本机 Lean 与 Lake")
    def test_lean_model_matches_projection(self):
        # 声明清单由合成源码给出，不从待测解析器取预期值。Lean 使用实测摘要，不实现 SHA-256。
        self.module.with_name("Other.lean").write_text(
            "namespace Shared\ntheorem u : True := by trivial\nend Shared\n")
        self.run_proof()
        old = self.report.read_bytes()
        source = self.module.read_bytes()
        claims = [("Demo", "s"), ("Demo", "t"), ("Other", "s")]
        trace = {"entries": [{"model": {"module": mod, "theorems": ["Shared." + name]}}
                             for mod, name in claims]}
        model = Path(__file__).resolve().parents[1] / "workbench/Evidence.lean"
        lines = [model.read_text(), 'open Evidence',
                 'def decls (m : String) := if m == "Demo" then [("Shared","s"), ("Shared","t")] '
                 'else [("Shared","u")]']

        def compare():
            records = receipts.load_receipts(self.root, self.project)
            loaded = sources.proof_sources(self.root).files["verification"]
            block = verify.build(self.root, trace, loaded, {}, records, {}, [])
            stamp = records["lean_proof"]["report_sha256"]
            stale = str(records["lean_proof"]["stale"]).lower()
            raw = self.report.read_bytes()
            report = json.loads(raw)
            name, = report["theorems"]
            self.assertIn(name, ("Shared.s", "Shared.t"))
            self.assertEqual((report["result"], report["violations"]), ("PASS", []))
            namespace, reported = name.rsplit(".", 1)
            for (mod, leaf), entry in zip(claims, block["entries"], strict=True):
                ok = entry["layers"]["proof"]["status"] == "ok"
                lines.append(
                    f'#guard attributed Prod.fst Prod.snd decls ⟨"{mod}", ("Shared","{leaf}")⟩ '
                    f'true (some {stale}) (some "{stamp}") '
                    f'("{digest(raw)}", Report.mk true [("{namespace}","{reported}")]) == {str(ok).lower()}')

        compare()
        self.report.write_bytes(old.replace(b"Shared.s", b"Shared.t"))
        compare()
        self.report.write_bytes(old)
        self.module.write_bytes(source + b"\n")
        compare()
        self.module.write_bytes(source)
        compare()
        self.query.write_text("import Demo\n#print axioms Shared.t\n")
        self.run_proof()
        compare()
        proc = subprocess.run(["lean", "-DwarningAsError=true", "--stdin"], cwd=self.root,
                              input="\n".join(lines), capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_unbound_receipt_and_old_snapshot_keep_history_only(self):
        record = self.run_proof()
        project, block = self.check_view(["ok", "missing"])
        # 即使控制台摘要碰巧相同，也不能用于认领报告。
        record["output_sha256"] = record.pop("report_sha256")
        (receipts.receipt_dir(self.root, self.project) / "lean_proof.json").write_text(json.dumps(record))
        self.check_view(["unknown", "missing"])
        project["checks"]["receipts"]["lean_proof"].pop("report_sha256")
        home = {"deliverables": [{"project": self.project, "items": [{"label": "Lean 定理", "evidence": "PROVEN"}]}]}
        data = {"projects": [project], "home": home, "verify": {self.project: block}}
        path = self.root / "workbench/web/workbench.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(data))
        view = serve.Workbench(self.root).view()
        proof = view["verify"][self.project]["entries"][0]["layers"]["proof"]
        self.assertEqual((proof["result"], proof["status"]), ("PASS", "unknown"))
        self.assertEqual(view["projects"][0]["proof"]["result"]["evidence"], "ARTIFACT")
        self.assertEqual(view["home"]["deliverables"][0]["items"][0]["evidence"], "ARTIFACT")
        self.assertEqual(json.loads(path.read_text()), data)
