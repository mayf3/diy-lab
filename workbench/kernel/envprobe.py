"""环境合同与实时探针。

目的：把“用哪个解释器/哪个版本”变成可检查事实，避免环境漂移让旧证据静默失效。
只运行预定义的探针命令（不是任意命令执行接口）。
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .util import read_json, utc_now

CONTRACT_PATH = "workbench/env-contract.json"


def _run(cmd: list[str], timeout: float = 15.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", "not found"
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as exc:  # noqa: BLE001
        return 1, "", f"{type(exc).__name__}: {exc}"


def _first_line(text: str) -> str:
    return (text or "").strip().splitlines()[0][:160] if (text or "").strip() else ""


def _probe_python(executable: str, modules: list[str]) -> dict:
    if not Path(executable).exists():
        return {"status": "missing", "detail": f"{executable} 不存在"}
    code = ("import sys;"
            f"mods={modules!r};"
            "import importlib;"
            "out=[sys.version.split()[0]];"
            "[out.append(m + '=' + (getattr(importlib.import_module(m), '__version__', 'ok'))) for m in mods];"
            "print(' '.join(out))")
    rc, out, err = _run([executable, "-c", code])
    if rc != 0:
        return {"status": "error", "detail": _first_line(err) or "import failed"}
    return {"status": "ok", "version": out.split()[0], "detail": out}


def _probe_lean() -> dict:
    rc, out, _ = _run(["lean", "--version"], timeout=20)
    if rc != 0:
        return {"status": "missing", "detail": "lean not found"}
    match = re.search(r"version\s+([0-9][^\s,]*)", out)
    return {"status": "ok", "version": match.group(1) if match else _first_line(out), "detail": _first_line(out)}


def _probe_lake() -> dict:
    rc, out, _ = _run(["lake", "--version"], timeout=20)
    if rc != 0:
        return {"status": "missing", "detail": "lake not found"}
    match = re.search(r"version\s+([0-9][^\s,]*)", out)
    return {"status": "ok", "version": match.group(1) if match else _first_line(out), "detail": _first_line(out)}


def _probe_jlc() -> dict:
    executable = shutil.which("lceda-pro") or str(Path.home() / '.local/bin/lceda-pro')
    if not Path(executable).exists():
        return {"status": "missing", "detail": "lceda-pro CLI 不存在"}
    rc, out, err = _run([executable, "doctor"], timeout=15)
    if rc != 0:
        return {"status": "error", "detail": _first_line(err) or _first_line(out)}
    try:
        payload = json.loads(out)
    except json.JSONDecodeError:
        return {"status": "error", "detail": "doctor output not JSON"}
    value = payload.get("value") or {}
    connected = bool(value.get("connected"))
    return {
        "status": "ok" if connected else "disconnected",
        "version": value.get("bridgeVersion", "unknown"),
        "detail": f"connected={connected} versionMatch={value.get('versionMatch')}",
        "raw": {"connected": connected, "bridgeVersion": value.get("bridgeVersion")},
    }


def _probe_freecad() -> dict:
    executable = "/Applications/FreeCAD.app/Contents/Resources/bin/python"
    if not Path(executable).exists():
        return {"status": "missing", "detail": "FreeCAD 未安装"}
    env_prefix = "/Applications/FreeCAD.app/Contents/Resources/lib"
    code = "import sys;sys.path.insert(0,%r);import FreeCAD;print('.'.join(str(v) for v in FreeCAD.Version()[:3]))" % env_prefix
    rc, out, err = _run([executable, "-c", code], timeout=60)
    if rc != 0:
        return {"status": "error", "detail": _first_line(err) or "FreeCAD import failed"}
    return {"status": "ok", "version": out.strip(), "detail": "FreeCAD bundled python"}


def _probe_blender() -> dict:
    executable = "/Applications/Blender.app/Contents/MacOS/Blender"
    if not Path(executable).exists():
        return {"status": "missing", "detail": "Blender 未安装"}
    rc, out, err = _run([executable, "--version"], timeout=30)
    text = out or err
    match = re.search(r"Blender\s+([0-9][0-9.]*)", text)
    return {"status": "ok" if rc == 0 else "error", "version": match.group(1) if match else "unknown",
            "detail": _first_line(text)}


def _probe_node() -> dict:
    rc, out, _ = _run(["node", "--version"], timeout=10)
    return {"status": "ok" if rc == 0 else "missing", "version": out.lstrip("v"), "detail": "node runtime"}


def probe(root: Path) -> dict:
    contract = {}
    try:
        contract = read_json(root / CONTRACT_PATH)
    except (OSError, ValueError):
        contract = {"components": [], "error": "contract missing"}

    probes = {
        "python-cad": lambda: _probe_python("/opt/homebrew/bin/python3.14", ["cadquery", "mistune"]),
        "python-default": lambda: _probe_python(shutil.which("python3") or "python3", []),
        "lean": _probe_lean,
        "lake": _probe_lake,
        "jlc-eda-cli": _probe_jlc,
        "freecad": _probe_freecad,
        "blender": _probe_blender,
        "node": _probe_node,
    }
    components = []
    drift = []
    missing = []
    for item in contract.get("components", []):
        cid = item.get("id")
        result = probes.get(cid, lambda: {"status": "unknown", "detail": "no probe"})()
        required = item.get("required")
        status = result.get("status")
        actual = result.get("version")
        satisfied = status == "ok"
        if status == "missing":
            missing.append(cid)
        if satisfied and required and actual and not str(actual).startswith(str(required)):
            satisfied = False
            drift.append({"component": cid, "required": required, "found": actual})
        components.append({
            "id": cid,
            "label": item.get("label", cid),
            "required": required,
            "found": actual,
            "status": "ok" if satisfied else status,
            "satisfied": satisfied,
            "purpose": item.get("purpose"),
            "detail": result.get("detail"),
        })
    return {
        "checked_at": utc_now(),
        "contract": CONTRACT_PATH,
        "components": components,
        "missing": missing,
        "drift": drift,
        "ok": not missing and not drift,
    }
