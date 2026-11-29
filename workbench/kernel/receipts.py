"""检查回执：真实运行一次检查，落盘证据，并据此判定过期。

A4 失效模型：
- 每个检查声明 inputs / outputs / external / toolchain（见 kernel/checks.py）。
- 新鲜度只看 **inputs 的内容身份**（哈希），不看 mtime；
  outputs（检查自己的产物）不参与判定——Lean 回执不因 verification.json 被重写而自我失效。
- Manifest 是 M5 check 的真实输入（``m5_dynamic`` 展开），不因是生成文件而被排除。
- 仓库外真实工件（EDA 工程）按内容快照绑定，工程变化 → 旧 EDA 证据失效。
- 运行前后各算一次输入摘要：输入在运行中被改变 → 不得记录为当前有效 PASS。
- 回执身份校验：project/check 必须与文件名和声明一致；scope 必须等于该检查当前声明。
"""
from __future__ import annotations

import hashlib
import re
import subprocess
import time
from pathlib import Path

from . import checks as checks_mod
from .util import atomic_write_json, canonical_json, read_json, tree_hashes, utc_now

RECEIPT_SCHEMA = "check-receipt/2.0"

BASE_REL = "source-data/christmas-buddy"


def receipt_dir(root: Path, project: str) -> Path:
    if project == "christmas-buddy":
        return root / BASE_REL / "receipts"
    return root / "hardware/space-buddy-r1/receipts"


def _base(root: Path, project: str) -> Path:
    return root / BASE_REL if project == "christmas-buddy" else root


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _hash_target(root: Path, target: Path, key_prefix: str, into: dict,
                 external: bool = False) -> None:
    """把一个输入目标（文件或目录）的内容身份写入 into；缺失/越界记为显式标记。

    路径比较统一走 realpath（/tmp 是符号链接；不解析会把仓内输入误判 OUT_OF_REPO）。
    ``external=True``（EDA 工程等登记在仓库外的真实工件）不做仓库包含检查——
    它们本来就在仓库外，且必须按内容快照绑定。"""
    import os
    if not external:
        try:
            Path(os.path.realpath(target)).relative_to(Path(os.path.realpath(root)))
        except ValueError:
            into[key_prefix] = "OUT_OF_REPO"
            return
    if not target.exists():
        into[key_prefix] = "MISSING"
        return
    if target.is_file():
        into[key_prefix] = _sha_file(target)
        return
    for rel_path, value in tree_hashes(target, exclude=set()).items():
        into[f"{key_prefix.rstrip('/')}/{rel_path}"] = value


def _external_targets(root: Path, project: str, keys: list[str]) -> dict[str, Path]:
    """解析仓库外工件路径（来自项目自身的登记文件，不在工作台硬编码）。"""
    targets: dict[str, Path] = {}
    if project != "christmas-buddy":
        return targets
    register_path = root / BASE_REL / "eda/workspace-register.json"
    for key in keys:
        try:
            register = read_json(register_path)
            if key == "eda_project":
                targets[key] = Path(register["project"]["path"]).expanduser().resolve()
            elif key == "eda_probe_project":
                targets[key] = Path(register["connectivity_probe"]["path"]).expanduser().resolve()
            else:
                targets[key] = register_path.parent / "REGISTER_MISSING"
        except (OSError, ValueError, KeyError, TypeError):
            targets[key] = register_path.parent / "REGISTER_MISSING"
    return targets


def _m5_dynamic_inputs(root: Path) -> list[str]:
    """展开 M5 check 的真实输入：验证器 + 清单 + 受控输入 + 全部登记工件。"""
    from .adapters.m5 import load_m5

    base = root / BASE_REL
    M5 = load_m5(base)
    paths = [f"{BASE_REL}/m5_manifest.py", f"{BASE_REL}/m5_manifest.json",
             f"{BASE_REL}/release-spec.json"]
    for row in M5.ARTIFACT_TABLE:
        paths.append(f"{BASE_REL}/{row[0]}")
    return paths


def input_snapshot(root: Path, project: str, check: str) -> dict:
    """计算一个检查声明的全部输入的内容身份快照（含仓库外工件）。"""
    spec = checks_mod.CHECKS.get(project, {}).get(check) or {}
    raw_inputs = spec.get("inputs", [])
    inputs = _m5_dynamic_inputs(root) if raw_inputs == "m5_dynamic" else [str(x) for x in raw_inputs]
    snapshot: dict[str, str] = {}
    for item in inputs:
        if item.startswith(f"{BASE_REL}/"):
            target = root / item
            key = f"cb/{item[len(BASE_REL) + 1:]}"
        else:
            target = root / item
            key = f"repo/{item}"
        _hash_target(root, target, key, snapshot)
    for key, target in _external_targets(root, project, spec.get("external", [])).items():
        _hash_target(root, target, f"ext/{key}", snapshot, external=True)
    # 自己的回执不是自己的输入（防止写回执使自身失效）；
    # 按后缀匹配以覆盖 space-buddy 的 hardware/space-buddy-r1/receipts/ 等路径
    for key in [k for k in snapshot if k.endswith(f"receipts/{check}.json")]:
        snapshot.pop(key, None)
    digest = hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()
    return {"digest": digest, "files": len(snapshot), "snapshot": snapshot,
            "declared": inputs if raw_inputs != "m5_dynamic" else ["m5_dynamic"]}


def _run_quiet(cmd: list[str]) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return proc.returncode, proc.stdout, proc.stderr
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def toolchain_fingerprint(components: list[str]) -> dict:
    """解释器/工具身份；同进程内缓存（cadquery 导入较慢）。"""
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
    if "cadquery" in components:
        exe = checks_mod.preferred_python()
        probe = subprocess.run([exe, "-c", "import cadquery;print(cadquery.__version__)"],
                               capture_output=True, text=True, timeout=120)
        fingerprint["cadquery"] = probe.stdout.strip() or "missing"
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
            normalized = (["m5_dynamic"] if declared_now == "m5_dynamic"
                          else [str(x) for x in declared_now])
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


def summary(project: str, receipts: dict) -> dict:
    fresh = {k: v for k, v in receipts.items()
             if v.get("status") == "PASS" and not v.get("stale")}
    stale = sorted(k for k, v in receipts.items() if v.get("stale"))
    failed = sorted(k for k, v in receipts.items()
                    if v.get("status") != "PASS" and not v.get("stale"))
    total_cases = sum((v.get("counts") or {}).get("total", 0) for v in fresh.values())
    return {
        "checks_total": len(receipts),
        "checks_pass": len(fresh),
        "checks_stale": stale,
        "checks_failed": failed,
        "derived_cases": total_cases,
    }
