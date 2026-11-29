"""真实事实来源适配器：只读文件，记录来源、哈希与日期。

两个项目的共性与差异在此显式声明（Batch I 跨项目复用验证的落点）：

- Christmas Buddy 用 M5 发布合同（manifest + release-spec + Lean 回执）。
- Space Buddy 用 ``hardware/check_project.py`` 单入口校验器（自带证据失效机制）。

上层 ``derive`` 只消费统一的 :class:`Fact`，不关心差异。
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .util import as_date, read_json, rel, sha256_file, utc_now


@dataclass
class Fact:
    """一条可追溯事实：值 + 来源 + 版本 + 证据等级。"""
    value: object
    source: str
    as_of: str | None
    evidence: str
    sha256: str | None = None
    note: str | None = None

    def as_dict(self) -> dict:
        return {
            "value": self.value,
            "source": self.source,
            "as_of": self.as_of,
            "evidence": self.evidence,
            "sha256": self.sha256,
            "note": self.note,
        }


@dataclass
class Loaded:
    """一个来源文件的读取结果；缺失不抛异常，如实记录。"""
    path: str
    data: object | None = None
    sha256: str | None = None
    as_of: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.data is not None


@dataclass
class ProjectSources:
    """项目事实清单。``issues`` 记录缺失/损坏，供工作台如实展示。"""
    project_id: str
    title: str
    root: Path
    base: str
    files: dict[str, Loaded] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)

    def load(self, key: str, relative: str) -> Loaded:
        path = self.root / relative
        try:
            data = read_json(path)
            loaded = Loaded(
                path=relative,
                data=data,
                sha256=sha256_file(path),
                as_of=str(data.get("date") or data.get("updated") or "") or None
                if isinstance(data, dict) else None,
            )
        except FileNotFoundError:
            loaded = Loaded(path=relative, error="missing")
            self.issues.append(f"{relative}: missing")
        except (OSError, ValueError, UnicodeError) as exc:
            loaded = Loaded(path=relative, error=f"{type(exc).__name__}: {exc}"[:200])
            self.issues.append(f"{relative}: {loaded.error}")
        self.files[key] = loaded
        return loaded

    def load_text(self, key: str, relative: str) -> Loaded:
        path = self.root / relative
        try:
            loaded = Loaded(
                path=relative,
                data=path.read_text(encoding="utf-8"),
                sha256=sha256_file(path),
                as_of=None,
            )
        except FileNotFoundError:
            loaded = Loaded(path=relative, error="missing")
            self.issues.append(f"{relative}: missing")
        except (OSError, UnicodeError) as exc:
            loaded = Loaded(path=relative, error=f"{type(exc).__name__}: {exc}"[:200])
            self.issues.append(f"{relative}: {loaded.error}")
        self.files[key] = loaded
        return loaded

    def get(self, key: str):
        loaded = self.files.get(key)
        return loaded.data if loaded and loaded.ok else None

    def fact(self, key: str, value, *, evidence: str, note: str | None = None) -> Fact:
        loaded = self.files.get(key)
        return Fact(
            value=value,
            source=loaded.path if loaded else "unknown",
            as_of=(loaded.as_of if loaded else None),
            evidence=evidence,
            sha256=(loaded.sha256 if loaded else None),
            note=note,
        )


def christmas_sources(root: Path) -> ProjectSources:
    src = ProjectSources(
        project_id="christmas-buddy",
        title="Christmas Buddy 圣诞精灵机器人",
        root=root,
        base="source-data/christmas-buddy",
    )
    b = "source-data/christmas-buddy"
    src.load("workflow", f"{b}/workflow.json")
    src.load("manifest", f"{b}/m5_manifest.json")
    src.load("release_spec", f"{b}/release-spec.json")
    src.load("verification", f"{b}/proof/verification.json")
    src.load("tasks", f"{b}/tasks/christmas-buddy-v1.tasks.json")
    src.load("product_spec", f"{b}/tasks/product-spec.json")
    src.load("register", f"{b}/workbench-register.json")
    src.load("netlist", f"{b}/eda/netlist.json")
    src.load("netlist_trace", f"{b}/proof/traceability.json")
    src.load("env", f"{b}/eda/environment-status.json")
    src.load("eda_project", f"{b}/eda/eda-project.json")
    src.load("workspace", f"{b}/eda/workspace-register.json")
    src.load_text("bom", f"{b}/bom.csv")
    return src


def space_buddy_sources(root: Path) -> ProjectSources:
    src = ProjectSources(
        project_id="space-buddy-r1",
        title="Space Buddy Deck R1 宇航员四键键盘",
        root=root,
        base="hardware/space-buddy-r1",
    )
    src.load("project", "hardware/space-buddy-r1/project.json")
    src.load("readback", "hardware/space-buddy-r1/eda-readback.json")
    return src


def run_space_buddy_checker(root: Path, timeout: float = 60.0) -> dict:
    """复用已有单入口校验器；失败时返回结构化错误，不冒充通过。"""
    try:
        proc = subprocess.run(
            [sys.executable, "hardware/check_project.py",
             "--project", "hardware/space-buddy-r1/project.json"],
            capture_output=True, text=True, timeout=timeout, cwd=str(root),
        )
    except Exception as exc:  # noqa: BLE001 - 故障必须可见
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
    if not proc.stdout.strip():
        return {"ok": False, "error": (proc.stderr or "checker produced no output")[:400]}
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": "checker output is not JSON", "raw": proc.stdout[:300]}
    payload["exit_code"] = proc.returncode
    payload["checked_at"] = utc_now()
    return payload


def project_roots(root: Path) -> dict:
    return {
        "christmas-buddy": root / "source-data/christmas-buddy",
        "space-buddy-r1": root / "source-data/agent-button-deck",
    }


def load_environment_record(root: Path) -> Loaded:
    src = ProjectSources(project_id="environment", title="EDA 环境", root=root, base="docs/eda")
    return src.load("env", "docs/eda/environment-status.json")
