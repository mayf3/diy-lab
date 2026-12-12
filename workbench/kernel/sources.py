"""按同一缓冲区记录来源、内容和摘要。"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .util import read_json_bytes, sha256_bytes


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
            raw = read_json_bytes(path)
            data = json.loads(raw.decode("utf-8"))
            loaded = Loaded(
                path=relative,
                data=data,
                sha256=sha256_bytes(raw),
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
            raw = path.read_bytes()
            loaded = Loaded(
                path=relative,
                data=raw.decode("utf-8"),
                sha256=sha256_bytes(raw),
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


def proof_sources(root: Path) -> ProjectSources:
    src = ProjectSources("christmas-buddy", "Demo", root, "source-data/christmas-buddy")
    src.load("verification", f"{src.base}/proof/verification.json")
    return src
