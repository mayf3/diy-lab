"""离线证明与追溯检查的输入范围。"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def preferred_python() -> str:
    explicit = os.environ.get("DIY_WORKBENCH_PYTHON")
    if explicit and Path(explicit).exists():
        return explicit
    return sys.executable


def python_version(executable: str | None = None) -> str:
    import subprocess
    exe = executable or preferred_python()
    try:
        out = subprocess.run([exe, "-c", "import sys;print('.'.join(map(str,sys.version_info[:3])))"],
                             capture_output=True, text=True, timeout=20)
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


B = "source-data/christmas-buddy"

# 检查定义：项目 → 检查名 → {cmd, timeout, inputs, outputs, toolchain}
CHECKS: dict[str, dict[str, dict]] = {
    "christmas-buddy": {
        "lean_proof": {
            "cmd": ["{py}", f"{B}/proof/verify_proof.py", "--report-sha256"],
            "timeout": 900,
            "description": "Lean 编译 + 公理白名单审计",
            "inputs": [f"{B}/proof/verify_proof.py", f"{B}/proof/src/",
                       f"{B}/proof/Axioms.lean", f"{B}/proof/lakefile.toml",
                       f"{B}/proof/lake-manifest.json", f"{B}/proof/lean-toolchain"],
            "outputs": [f"{B}/proof/verification.json"],
            "toolchain": ["python", "lean"],
        },
        "conformance": {
            "cmd": ["{py}", "workbench/kernel/conformance.py", "--check"],
            "timeout": 300,
            "description": "追溯引用与定理声明核对",
            "inputs": [f"{B}/proof/traceability.json", f"{B}/proof/verification.json",
                       f"{B}/tasks/product-spec.json", "workbench/kernel/conformance.py",
                       "workbench/kernel/verify.py", f"{B}/proof/src/",
                       f"{B}/receipts/"],
            "outputs": [],
            "toolchain": ["python"],
        },
    },
}


def resolve(project: str, check: str, root: Path) -> dict:
    if project not in CHECKS or check not in CHECKS[project]:
        raise KeyError(f"unknown check: {project}/{check}")
    spec = dict(CHECKS[project][check])
    spec["cmd"] = [preferred_python() if part == "{py}" else part for part in spec["cmd"]]
    spec["cwd"] = str(root)
    return spec


def declared_scope(project: str, check: str) -> list:
    """该检查声明的输入范围（回执身份校验：不得复用其他检查的 scope）。"""
    spec = CHECKS.get(project, {}).get(check)
    if not spec:
        return []
    return spec.get("inputs", [])
