"""验证中心：把追溯文件解析成七层链条，并逐层给出真实状态。

Spec → Model → Proof → Implementation → Artifact → Runtime → Human
每层只引用真实文件/回执；缺失即 ``missing``/``not_yet``，不得向上借用证据。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .receipts import LEAN_REPORT
from .sources import Loaded
from .util import read_json_bytes, sha256_bytes


def _report(root: Path, verification: dict | Loaded) -> tuple[dict, str | None]:
    """生成器传入同一次读取的内容和摘要。旧调用传字典时须核对文件内容。"""
    if isinstance(verification, Loaded):
        return (verification.data, verification.sha256) if verification.ok else ({}, None)
    try:
        raw = read_json_bytes(root / LEAN_REPORT)
        parsed = json.loads(raw.decode("utf-8"))
        if parsed == verification:
            return parsed, sha256_bytes(raw)
    except (OSError, ValueError):
        pass
    return verification, None


def _report_bound(receipt: dict, digest: str | None) -> bool:
    return (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None
            and digest == receipt.get("report_sha256"))


def _module_declarations(src: Path, module: str) -> set[str]:
    """只识别本项目的单 namespace、顶层 theorem 写法。模块名用于定位文件。"""
    if not isinstance(module, str) or not all(part.isidentifier() for part in module.split(".")):
        return set()
    try:
        path = src.joinpath(*module.split(".")).with_suffix(".lean").resolve()
        if not path.is_relative_to(src.resolve()):
            return set()
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError, RuntimeError):
        return set()
    # 跳过注释和字符串。遇到嵌套块、跨行字符串等无法确认的写法不推断。
    text = re.sub(r'/-(?:(?!/-).)*?-/|--[^\n]*|"(?:\\.|[^"\\\n])*"', " ", text, flags=re.S)
    if any(marker in text for marker in ('/-', '-/', '"', '`')) or re.search(r"\bprivate\b", text):
        return set()
    scopes = list(re.finditer(r"(?m)^[ \t]*(namespace|section|end)\b([^\n]*)", text))
    if len(scopes) != 2:
        return set()
    start, end = scopes
    ns = start[2].strip()
    if (start[1] != "namespace" or end[1] != "end"
            or end[2].strip() != ns or not all(p.isidentifier() for p in ns.split("."))):
        return set()
    body = text[start.end():end.start()]
    return {f"{ns}.{name}" for name in re.findall(r"(?m)^theorem[ \t]+(\w+)(?=[\s:])", body)}


def resolve_theorems(src: Path, model: dict, names: set[str]) -> tuple[list[str], list[str]]:
    """短名在整份报告内须唯一。只要声明了模块，另核对该文件的声明。"""
    module = model.get("module")
    declared = _module_declarations(src, module) if module is not None else set()
    found, missing = [], []
    refs = model.get("theorems") or []
    if not isinstance(refs, list):
        return [], ["无效定理列表"]
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            missing.append("无效定理名")
            continue
        # 旧的无模块引用只表示报告内的查找，不推断模块归属。
        matches = {ref} & names if "." in ref else {
            name for name in names if name.rsplit(".", 1)[-1] == ref}
        if len(matches) != 1:
            missing.append(ref)
            continue
        full = matches.pop()
        if "." not in full or not all(full.split(".")) or (module is not None and full not in declared):
            missing.append(ref)
        else:
            found.append(full)
    return found, missing


def _file_exists(root: Path, base: Path, rel: str) -> bool:
    target = base / rel
    if rel.endswith("/"):
        return target.is_dir()
    return target.is_file() or (root / rel).is_file()


def build(root: Path, traceability: dict, verification: dict | Loaded, manifest: dict,
          receipts: dict, gates: dict, requirements: list[dict]) -> dict:
    base = root / "source-data/christmas-buddy"
    verification, report_sha256 = _report(root, verification)
    theorems = set(verification.get("theorems") or {})
    bound = {e.get("path") for e in manifest.get("artifacts", []) if e.get("status") == "BOUND"}
    not_yet = {e.get("path") for e in manifest.get("not_yet", [])}
    req_index = {r["id"]: r for r in requirements}

    entries = []
    for entry in traceability.get("entries", []):
        model = entry.get("model") or {}
        model_theorems = model.get("theorems") or []

        spec_layers = []
        for req_id in entry.get("reqs", []):
            spec_layers.append({
                "id": req_id,
                "status": "ok" if req_id in req_index else "missing",
                "text": (req_index.get(req_id) or {}).get("req"),
                "acceptance": (req_index.get(req_id) or {}).get("acc"),
            })

        found, missing = resolve_theorems(base / "proof/src", model, theorems)
        if model_theorems:
            model_status = "ok" if not missing else "missing"
        elif model.get("module"):
            model_status = "declared"
        else:
            model_status = "n/a"

        impl = []
        for rel in entry.get("implementation") or []:
            impl.append({"path": rel, "status": "ok" if _file_exists(root, base, rel) else "missing"})

        artifact = []
        for rel in entry.get("artifact") or []:
            exists = _file_exists(root, base, rel)
            artifact.append({
                "path": rel,
                "status": "ok" if exists else "missing",
                "manifest": ("BOUND" if rel in bound else ("NOT_YET" if rel in not_yet else None)),
            })

        runtime = entry.get("runtime") or {}
        receipt_name = runtime.get("receipt")
        runtime_layer = {
            "status": runtime.get("status"),
            "kind": runtime.get("kind"),
            "receipt": receipt_name,
            "reason": runtime.get("reason"),
            "note": runtime.get("note"),
        }

        human = entry.get("human")
        human_layer = None
        if human:
            gate = gates.get(human.get("gate")) or {}
            human_layer = {
                "gate": human.get("gate"),
                "title": gate.get("title"),
                "closed": gate.get("closed") is True,
                "reason": gate.get("reason"),
                "note": human.get("note"),
            }

        entries.append({
            "id": entry.get("id"),
            "claim": entry.get("claim"),
            "layers": {
                "spec": spec_layers,
                "model": {"status": model_status, "module": model.get("module"),
                          "theorems": found, "missing": missing},
                "proof": {"result": verification.get("result"), "module": model.get("module"),
                          "report_sha256": report_sha256,
                          "violations": bool(verification.get("violations")),
                          "as_of": verification.get("date")},
                "implementation": impl,
                "artifact": artifact,
                "runtime": runtime_layer,
                "human": human_layer,
            },
        })

    block = {
        "principle": traceability.get("principle"),
        "updated": traceability.get("updated"),
        "entries": entries,
    }
    apply_receipts(block, {key: {"value": item.get("status"), "stale": item.get("stale"),
                                 "report_sha256": item.get("report_sha256"),
                                 "as_of": item.get("started_at")} for key, item in receipts.items()})
    return block


def _proof_status(model: dict, proof: dict, receipt: dict) -> str:
    if model.get("status") == "n/a":
        return "n/a"
    if (model.get("status") not in ("ok", "unknown") or model.get("missing")
            or not model.get("theorems") or not receipt):
        return "missing"
    # 旧版仅在 status 中保留了公理检查失败的信号。
    if proof.get("violations", proof.get("status") == "failed"):
        return "failed"
    if receipt.get("stale") is True:
        return "stale"
    if "FAIL" in (proof.get("result"), receipt.get("value")):
        return "failed"
    if (model.get("status") == "ok" and proof.get("result") == receipt.get("value") == "PASS"
            and receipt.get("stale") is False and proof.get("report_bound") is True):
        return "ok"
    return "unknown"


def check_report_summary(project: dict, deliverables: list | None = None) -> None:
    """未绑定或不再有效的报告仅作历史资料。旧快照的首页也不能固定标为 PROVEN。"""
    summary = project.get("proof") or {}
    if not summary.get("currency_basis"):
        return
    source = project.get("sources", {}).get("verification") or {}
    record = project.get("checks", {}).get("receipts", {}).get("lean_proof") or {}
    bound = _report_bound(record, source.get("sha256"))
    if (bound and record.get("value") == "PASS" and record.get("stale") is False
            and (summary.get("result") or {}).get("value") == "PASS"
            and (summary.get("violations") or {}).get("value") == 0):
        return
    level = "ARTIFACT" if source.get("sha256") else "NOT_YET"
    source["evidence"] = level
    if project.get("state_detail"):
        project["state_detail"] = project["state_detail"].replace("预研工件与证明已绑定", "证明状态见验证中心")
    for key in ("theorem_count", "result", "violations"):
        field = summary.get(key) or {}
        field["evidence"] = level
        if not bound:
            field["detail"] = "报告与检查回执的归属未知"
            if field.get("stale") is False:
                field["stale"] = None
    for group in deliverables or []:
        if group.get("project") == project["id"]:
            for item in group.get("items", []):
                if item.get("label") == "Lean 定理":
                    item["evidence"] = level


def apply_receipts(block: dict, records: dict) -> None:
    """新建和读取旧快照共用判定。只消费同一项目、同一快照的检查回执。"""
    entries = block["entries"]
    lean = records.get("lean_proof") or {}
    for entry in entries:
        layers = entry["layers"]
        proof = layers["proof"]
        model = layers["model"]
        # 旧快照可能只存短名，或从未核对声明所在模块。无需读取快照外的新版报告。
        if model.get("status") == "ok" and (
            proof.get("module") != model.get("module")
            or any("." not in name for name in model.get("theorems", []))
        ):
            model["status"] = "unknown"
        proof["report_bound"] = _report_bound(lean, proof.get("report_sha256"))
        proof["status"] = _proof_status(model, proof, lean)
        runtime = layers["runtime"]
        record = records.get(runtime.get("receipt")) or {}
        runtime.update(receipt_status=record.get("value"), receipt_stale=record.get("stale"),
                       as_of=record.get("as_of"))
        status = runtime.get("status")
        conclusion = "unknown"
        if status == "NOT_YET":
            conclusion = "not-yet"
        elif status == "HUMAN" and (layers.get("human") or {}).get("closed") is True:
            conclusion = "human-accepted"
        elif status == "TESTED" and record.get("value") == "PASS" and record.get("stale") is False:
            conclusion = {"simulation": "simulation-only", "script": "script-verified"}.get(
                runtime.get("kind"), "unknown")
        # 普通检查回执无法证明实际运行。单独声明 RUNTIME 也不提供运行证据。
        entry["conclusion"] = conclusion

    conclusions = [entry["conclusion"] for entry in entries]
    block["summary"] = {"total": len(entries)}
    for name in ("not-yet", "simulation-only", "script-verified", "human-accepted",
                 "runtime-verified", "unknown"):
        block["summary"][name.replace("-", "_")] = conclusions.count(name)
