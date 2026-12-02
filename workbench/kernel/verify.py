"""验证中心：把追溯文件解析成七层链条，并逐层给出真实状态。

Spec → Model → Proof → Implementation → Artifact → Runtime → Human
每层只引用真实文件/回执；缺失即 ``missing``/``not_yet``，不得向上借用证据。
"""
from __future__ import annotations

from pathlib import Path

from .util import read_json


def _file_exists(root: Path, base: Path, rel: str) -> bool:
    target = base / rel
    if rel.endswith("/"):
        return target.is_dir()
    return target.is_file() or (root / rel).is_file()


def build(root: Path, traceability: dict, verification: dict, manifest: dict,
          receipts: dict, gates: dict, requirements: list[dict]) -> dict:
    base = root / "source-data/christmas-buddy"
    theorems = {name.split(".")[-1]: axioms for name, axioms in (verification.get("theorems") or {}).items()}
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

        found = [t for t in model_theorems if t in theorems]
        missing = [t for t in model_theorems if t not in theorems]
        if model_theorems:
            model_status = "ok" if not missing else "missing"
        elif model.get("module"):
            model_status = "declared"
        else:
            model_status = "n/a"
        proof_status = "ok" if verification.get("result") == "PASS" and not verification.get("violations") else "failed"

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
        receipt = receipts.get(receipt_name) if receipt_name else None
        runtime_layer = {
            "status": runtime.get("status"),
            "kind": runtime.get("kind"),
            "receipt": receipt_name,
            "receipt_status": (receipt or {}).get("status"),
            "receipt_stale": (receipt or {}).get("stale"),
            "as_of": (receipt or {}).get("started_at"),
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
                "closed": bool(gate.get("closed")),
                "reason": gate.get("reason"),
                "note": human.get("note"),
            }

        # 结论只按最低层：runtime NOT_YET 不能宣称实体验证
        if runtime_layer["status"] == "RUNTIME":
            conclusion = "runtime-verified"
        elif runtime_layer["status"] == "HUMAN" and human_layer and human_layer["closed"]:
            conclusion = "human-accepted"
        elif runtime_layer["status"] == "TESTED" and runtime_layer["receipt_status"] == "PASS" \
                and not runtime_layer["receipt_stale"]:
            conclusion = "script-verified" if runtime_layer.get("kind") != "simulation" else "simulation-only"
        elif runtime_layer["status"] == "NOT_YET":
            conclusion = "not-yet"
        else:
            conclusion = "unknown"

        entries.append({
            "id": entry.get("id"),
            "claim": entry.get("claim"),
            "conclusion": conclusion,
            "layers": {
                "spec": spec_layers,
                "model": {"status": model_status, "module": model.get("module"),
                          "theorems": found, "missing": missing},
                "proof": {"status": proof_status, "result": verification.get("result"),
                          "as_of": verification.get("date")},
                "implementation": impl,
                "artifact": artifact,
                "runtime": runtime_layer,
                "human": human_layer,
            },
        })

    return {
        "principle": traceability.get("principle"),
        "updated": traceability.get("updated"),
        "entries": entries,
        "summary": {
            "total": len(entries),
            "not_yet": sum(1 for e in entries if e["conclusion"] == "not-yet"),
            "simulation_only": sum(1 for e in entries if e["conclusion"] == "simulation-only"),
            "script_verified": sum(1 for e in entries if e["conclusion"] == "script-verified"),
            "human_accepted": sum(1 for e in entries if e["conclusion"] == "human-accepted"),
            "runtime_verified": sum(1 for e in entries if e["conclusion"] == "runtime-verified"),
        },
    }
