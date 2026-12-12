"""输入时效与报告绑定独立判断。只处理本项目范围内的离线检查。"""
from __future__ import annotations

import hashlib
import re
import subprocess
import time
from pathlib import Path

from . import checks as checks_mod
from .util import atomic_write_json, canonical_json, read_json, sha256_file, tree_hashes, utc_now

RECEIPT_SCHEMA = "check-receipt/2.0"

BASE_REL = "source-data/christmas-buddy"
LEAN_REPORT = f"{BASE_REL}/proof/verification.json"


def receipt_dir(root: Path, project: str) -> Path:
    if project != "christmas-buddy":
        raise KeyError(project)
    return root / BASE_REL / "receipts"


def _hash_target(root: Path, target: Path, key_prefix: str, into: dict) -> None:
    if not target.resolve().is_relative_to(root.resolve()):
        into[key_prefix] = "OUT_OF_REPO"
        return
    if not target.exists():
        into[key_prefix] = "MISSING"
        return
    if target.is_file():
        into[key_prefix] = sha256_file(target)
        return
    for rel_path, value in tree_hashes(target, exclude=set()).items():
        into[f"{key_prefix.rstrip('/')}/{rel_path}"] = value


def input_snapshot(root: Path, project: str, check: str) -> dict:
    spec = checks_mod.CHECKS.get(project, {}).get(check) or {}
    raw_inputs = spec.get("inputs", [])
    inputs = [str(x) for x in raw_inputs]
    snapshot: dict[str, str] = {}
    for item in inputs:
        if item.startswith(f"{BASE_REL}/"):
            target = root / item
            key = f"cb/{item[len(BASE_REL) + 1:]}"
        else:
            target = root / item
            key = f"repo/{item}"
        _hash_target(root, target, key, snapshot)
    # 自己的回执不是自己的输入（防止写回执使自身失效）；
    for key in [k for k in snapshot if k.endswith(f"receipts/{check}.json")]:
        snapshot.pop(key, None)
    digest = hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()
    return {"digest": digest, "files": len(snapshot), "snapshot": snapshot,
            "declared": inputs}


def _run_quiet(cmd: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def toolchain_fingerprint(components: list[str]) -> dict:
    """解释器/工具身份；同进程内缓存。"""
    key = tuple(components)
    cached = toolchain_fingerprint._cache.get(key)
    if cached is not None:
        return cached
    fingerprint: dict[str, str] = {}
    if "python" in components:
        exe = checks_mod.preferred_python()
        fingerprint["python"] = f"{exe}@{checks_mod.python_version(exe)}"
    if "lean" in components:
        rc, out, _ = _run_quiet(["lean", "--version"])
        fingerprint["lean"] = out.strip()[:80] if rc == 0 else "missing"
    toolchain_fingerprint._cache[key] = fingerprint
    return fingerprint


toolchain_fingerprint._cache = {}


def parse_counts(stdout: str) -> dict:
    passed = len(re.findall(r"^\s*\[PASS\]", stdout, flags=re.MULTILINE))
    failed = len(re.findall(r"^\s*\[FAIL\]", stdout, flags=re.MULTILINE))
    return {"passed": passed, "failed": failed, "total": passed + failed}


def run_check(root: Path, project: str, check: str, *, timeout: float | None = None) -> dict:
    spec = checks_mod.resolve(project, check, root)
    before = input_snapshot(root, project, check)
    fingerprint = toolchain_fingerprint(spec.get("toolchain", ["python"]))
    started_at = utc_now()
    started = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(spec["cmd"], cwd=spec["cwd"], capture_output=True, text=True,
                              timeout=timeout or spec.get("timeout", 300))
        code = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        code = 124
        stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
    duration = round(time.monotonic() - started, 2)
    after = input_snapshot(root, project, check)
    input_changed = before["digest"] != after["digest"]
    counts = parse_counts(stdout)
    tail = "\n".join((stdout + "\n" + stderr).strip().splitlines()[-40:])
    tail = tail.replace(str(root), "<repo>").replace(str(Path.home()), "~")
    status = "PASS" if (code == 0 and not timed_out) else ("TIMEOUT" if timed_out else "FAIL")
    if input_changed and status == "PASS":
        status = "INPUT_CHANGED"  # 输入在运行中被改变：不得记录为当前有效 PASS
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "project": project,
        "check": check,
        "description": spec.get("description", ""),
        "cmd": [part.replace(str(root), "<repo>") for part in spec["cmd"]],
        "exit_code": code,
        "status": status,
        "input_changed": input_changed,
        "inputs": before["declared"],
        "input_files": before["files"],
        "input_digest": before["digest"],
        "post_input_digest": after["digest"],
        "outputs_declared": spec.get("outputs", []),
        "external": spec.get("external", []),
        "toolchain": fingerprint,
        "started_at": started_at,
        "duration_s": duration,
        "counts": counts if counts["total"] else None,
        "output_sha256": hashlib.sha256((stdout + stderr).encode("utf-8")).hexdigest(),
        "output_tail": tail,
    }
    if status == "PASS" and (project, check) == ("christmas-buddy", "lean_proof"):
        # 只接受本次检查器输出的唯一摘要。不能重读共享文件或借用控制台摘要。
        prefix = "verification.json sha256="
        digests = [line[len(prefix):] for line in stdout.splitlines() if line.startswith(prefix)]
        if len(digests) == 1 and re.fullmatch(r"[0-9a-f]{64}", digests[0]):
            receipt["report_sha256"] = digests[0]
    atomic_write_json(receipt_dir(root, project) / f"{check}.json", receipt)
    return receipt


def load_receipts(root: Path, project: str) -> dict:
    """读取全部回执并按当前声明重新判定：身份、scope、输入摘要、工具链。"""
    result: dict = {}
    directory = receipt_dir(root, project)
    if not directory.is_dir():
        return result
    for path in sorted(directory.glob("*.json")):
        try:
            data = read_json(path)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not str(data.get("schema", "")).startswith("check-receipt/"):
            continue
        check = data.get("check") or path.stem
        reasons: list[str] = []
        # 身份校验：project/check 必须与存储位置一致
        if data.get("project") != project:
            reasons.append(f"project 身份不符: {data.get('project')!r}")
        if data.get("check") != path.stem:
            reasons.append(f"check 身份不符: {data.get('check')!r} ≠ {path.stem}")
        declared_now = checks_mod.declared_scope(project, check)
        if declared_now:
            normalized = [str(x) for x in declared_now]
            if data.get("inputs") != normalized:
                reasons.append("scope 与当前声明不一致（不得复用其他检查的 scope）")
        else:
            reasons.append("检查已不在白名单中")
        if data.get("input_changed"):
            reasons.append("运行时输入发生变化（不得作为有效 PASS）")
        if data.get("schema") != RECEIPT_SCHEMA:
            reasons.append("回执 schema 旧版本（缺少 inputs/toolchain 绑定）")
        else:
            spec = checks_mod.CHECKS.get(project, {}).get(check) or {}
            current_fp = toolchain_fingerprint(spec.get("toolchain", ["python"]))
            if data.get("toolchain") != current_fp:
                reasons.append(f"工具链身份变化: {data.get('toolchain')} → {current_fp}")
            current = input_snapshot(root, project, check)
            if data.get("input_digest") != current["digest"]:
                reasons.append("输入内容身份变化")
        data["stale"] = bool(reasons)
        data["stale_reasons"] = reasons
        result[check] = data
    return result
