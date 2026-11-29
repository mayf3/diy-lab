"""检查回执：真实运行一次检查，落盘证据，并据此判定过期。

原则：状态不写死。工作台展示的“测试通过数/定理数/用例数”来自
``source-data/<slug>/receipts/<check>.json`` 与真实回执文件；回执的
``tree_digest`` 与当前源码树不一致即视为过期（stale），不得继续当作当前证据。
"""
from __future__ import annotations

import re
import subprocess
import time
from pathlib import Path

from . import checks as checks_mod
from .util import atomic_write_json, canonical_json, read_json, sha256_bytes, tree_hashes, utc_now

RECEIPT_SCHEMA = "check-receipt/1.0"

# 生成物/回执自身不参与“源码树”摘要（否则每次运行都自我失效）。
EXCLUDE = {
    "receipts",
    "m5_manifest.json",
    "proof/verification.json",
    "proof/src/ChristmasBuddy/ReleaseCurrent.lean",
    "tasks/christmas-buddy-v1.tasks.json",
    "tasks/traceability.md",
    "eda/eda-project.json",
    "eda/eda-netlist-export.json",
    "__pycache__",
    ".lake",
    "lake-packages",
}
SPACE_EXCLUDE = {"receipts", "__pycache__", "renders"}


def receipt_dir(root: Path, project: str) -> Path:
    if project == "christmas-buddy":
        return root / "source-data/christmas-buddy/receipts"
    return root / "hardware/space-buddy-r1/receipts"


def _source_roots(root: Path, project: str) -> list[Path]:
    if project == "christmas-buddy":
        return [root / "source-data/christmas-buddy"]
    return [root / "hardware", root / "source-data/agent-button-deck/pcba-v1"]


def _excluded_rel(rel_to_base: str) -> bool:
    """与 EXCLUDE 对齐的排除判定：完整相对路径命中，或任一父目录命中目录型排除项。"""
    if rel_to_base in EXCLUDE:
        return True
    parts = rel_to_base.split("/")
    dir_like = {e for e in EXCLUDE if "/" not in e}
    return any(part in dir_like for part in parts[:-1])


def _scope_hashes(root: Path, project: str, scope: list[str] | None) -> dict[str, str]:
    """按检查声明的输入范围取哈希：机检只失效其关联证据，不被无关改动拖累。"""
    from .util import tree_hashes

    base = root / "source-data/christmas-buddy"
    if project != "christmas-buddy" or not scope or "*" in scope:
        combined = {}
        for root_dir in _source_roots(root, project):
            exclude = EXCLUDE if project == "christmas-buddy" else SPACE_EXCLUDE
            for rel_path, value in tree_hashes(root_dir, exclude=exclude).items():
                if project == "christmas-buddy" and _excluded_rel(rel_path):
                    continue
                combined[f"{root_dir.name}/{rel_path}"] = value
        return combined

    combined = {}
    for prefix in scope:
        if prefix.startswith("../"):
            anchor = root
            rel = prefix[3:]
        else:
            anchor = base
            rel = prefix
        target = (anchor / rel).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            continue  # 越界 scope 忽略（不读取仓库外文件）
        if target.is_file():
            files = {rel: __import__("hashlib").sha256(target.read_bytes()).hexdigest()}
        elif target.is_dir():
            # 生成物排除必须同时作用于 scope 分支（Review #4729587872）：
            # 检查自身生成的 verification.json 等不得进入输入摘要，否则跑完即自我失效。
            files = tree_hashes(target, exclude={"__pycache__", ".lake"})
            files = {f"{rel.rstrip('/')}/{k}": v for k, v in files.items()}
            files = {k: v for k, v in files.items() if not _excluded_rel(k)}
        else:
            files = {rel: "MISSING"}
        for key, value in files.items():
            combined[key] = value
    return combined


def project_tree_digest(root: Path, project: str, scope: list[str] | None = None) -> tuple[str, int]:
    """项目源码树摘要（按检查输入范围），用于回执失效判定。"""
    import hashlib

    combined = _scope_hashes(root, project, scope)
    return hashlib.sha256(canonical_json(combined).encode("utf-8")).hexdigest(), len(combined)


def parse_counts(stdout: str) -> dict:
    """从测试输出解析 [PASS]/[FAIL] 行数——数量来自真实输出，不手工填写。"""
    passed = len(re.findall(r"^\s*\[PASS\]", stdout, flags=re.MULTILINE))
    failed = len(re.findall(r"^\s*\[FAIL\]", stdout, flags=re.MULTILINE))
    return {"passed": passed, "failed": failed, "total": passed + failed}


def run_check(root: Path, project: str, check: str, *, timeout: float | None = None) -> dict:
    spec = checks_mod.resolve(project, check, root)
    scope = spec.get("scope")
    digest, files = project_tree_digest(root, project, scope)
    started_at = utc_now()
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            spec["cmd"], cwd=spec["cwd"], capture_output=True, text=True,
            timeout=timeout or spec.get("timeout", 300),
        )
        code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        code = 124
        stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    duration = round(time.monotonic() - started, 2)
    counts = parse_counts(stdout)
    tail = "\n".join((stdout + "\n" + stderr).strip().splitlines()[-40:])
    # 回执进仓库：把本机绝对路径收敛为 <repo> / ~，不泄漏私人目录结构
    tail = tail.replace(str(root), "<repo>").replace(str(Path.home()), "~")
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "project": project,
        "check": check,
        "description": spec.get("description", ""),
        "cmd": spec["cmd"],
        "exit_code": code,
        "status": "PASS" if code == 0 and not timed_out else ("TIMEOUT" if timed_out else "FAIL"),
        "started_at": started_at,
        "duration_s": duration,
        "counts": counts if counts["total"] else None,
        "tree_digest": digest,
        "tree_files": files,
        "scope": scope or ["*"],
        "python": checks_mod.preferred_python(),
        "output_sha256": sha256_bytes((stdout + stderr).encode("utf-8")),
        "output_tail": tail,
    }
    target = receipt_dir(root, project) / f"{check}.json"
    atomic_write_json(target, receipt)
    return receipt


def load_receipts(root: Path, project: str) -> dict:
    """读取全部回执，并重新计算源码树判断是否过期。"""
    from . import checks as checks_mod

    allowed = {tuple(sorted(spec.get("scope") or ["*"]))
               for spec in checks_mod.CHECKS.get(project, {}).values()}
    allowed.add(("*",))
    result = {}
    directory = receipt_dir(root, project)
    if not directory.is_dir():
        return result
    for path in sorted(directory.glob("*.json")):
        try:
            data = read_json(path)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or data.get("schema") != RECEIPT_SCHEMA:
            continue
        scope = data.get("scope") or ["*"]
        if tuple(sorted(scope)) not in allowed:
            scope = ["*"]
            data["scope_rejected"] = True
        current, files = project_tree_digest(root, project, scope)
        data["stale"] = data.get("tree_digest") != current
        data["tree_files_now"] = files
        result[data.get("check") or path.stem] = data
    return result


def summary(project: str, receipts: dict) -> dict:
    fresh = {k: v for k, v in receipts.items() if v.get("status") == "PASS" and not v.get("stale")}
    stale = [k for k, v in receipts.items() if v.get("stale")]
    failed = [k for k, v in receipts.items() if v.get("status") != "PASS" and not v.get("stale")]
    total_cases = sum((v.get("counts") or {}).get("total", 0) for v in fresh.values())
    return {
        "checks_total": len(receipts),
        "checks_pass": len(fresh),
        "checks_stale": stale,
        "checks_failed": failed,
        "derived_cases": total_cases,
    }
