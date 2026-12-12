"""核对定理归属。引用成立本身不提供运行或人工验收证据。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from workbench.kernel.util import read_json
from workbench.kernel.verify import resolve_theorems


def validate(root: Path = ROOT, trace_override: dict | None = None) -> tuple[list[str], list[str]]:
    base = root / "source-data/christmas-buddy"
    errors: list[str] = []
    warnings: list[str] = []
    try:
        trace = trace_override if trace_override is not None else read_json(base / "proof/traceability.json")
        verification = read_json(base / "proof/verification.json")
        spec = read_json(base / "tasks/product-spec.json")
    except (OSError, ValueError) as exc:
        return [f"cannot load traceability inputs: {exc}"], warnings

    theorems = set((verification.get("theorems") or {}).keys())
    if verification.get("violations"):
        errors.append(f"verification has {len(verification['violations'])} axiom violations")
    if verification.get("result") != "PASS":
        errors.append("verification result is not PASS")

    entries = trace.get("entries") or []
    covered: set[str] = set()
    ids: set[str] = set()
    for entry in entries:
        eid = entry.get("id", "?")
        if eid in ids:
            errors.append(f"{eid}: duplicate id")
        ids.add(eid)
        covered.update(entry.get("reqs") or [])

        model = entry.get("model") or {}
        _, unresolved = resolve_theorems(base / "proof/src", model, theorems)
        for theorem in unresolved:
            errors.append(f"{eid}: theorem {theorem} missing, ambiguous or not owned by the declared module")
        if model.get("module") and not (model.get("theorems") or []):
            warnings.append(f"{eid}: module declared without theorems")
    if not trace.get("scope_limitation"):
        errors.append("traceability 缺少 scope_limitation 声明（引用校验 ≠ 全代码数学一致性证明）")

    declared = {r["id"] for r in spec.get("requirements", [])}
    missing = sorted(declared - covered)
    if missing:
        errors.append("requirements without traceability: " + ", ".join(missing))
    return errors, warnings


if __name__ == "__main__":
    errors, warnings = validate()
    for message in errors + warnings:
        print(message)
    raise SystemExit(bool(errors))
