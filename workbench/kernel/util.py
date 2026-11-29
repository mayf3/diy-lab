"""共享工具：规范化 JSON、确定性哈希、原子写入、时间解析。仅标准库。"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

EXCLUDE_NAMES = {".DS_Store", "Thumbs.db"}
EXCLUDE_SUFFIXES = (".log", ".tmp", "~", ".bak", ".swp")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def as_date(value) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json(value) -> str:
    """语义无序对象的规范形式：键排序、无多余空白、保留 Unicode。"""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_json(path: Path, maximum: int = 16 * 1024 * 1024):
    with path.open("rb") as handle:
        raw = handle.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError(f"JSON exceeds size limit: {path}")
    return json.loads(raw.decode("utf-8"))


def atomic_write_json(path: Path, payload, *, indent: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, ensure_ascii=False, indent=indent) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def tree_hashes(root: Path, *, exclude: set[str] | None = None) -> dict:
    """确定性目录快照：相对 POSIX 路径 → sha256。

    排除临时文件、点文件、符号链接（不跟随，只登记），以及调用方给出的
    相对路径前缀（生成物 / 回执，避免自引用）。
    """
    exclude = exclude or set()
    result: dict[str, str] = {}
    if not root.is_dir():
        return result
    for path in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in {"__pycache__", ".lake", "lake-packages", ".git"} for part in path.parts):
            continue
        if any(rel == e or rel.startswith(e.rstrip("/") + "/") for e in exclude):
            continue
        if path.name in EXCLUDE_NAMES or path.name.startswith(".") or path.name.endswith(EXCLUDE_SUFFIXES):
            continue
        result[rel] = sha256_file(path)
    return result


def tree_digest(root: Path, *, exclude: set[str] | None = None) -> tuple[str, int]:
    """目录快照的单一摘要，用于回执失效判定。返回 (digest, file_count)。"""
    hashes = tree_hashes(root, exclude=exclude)
    digest = hashlib.sha256(canonical_json(hashes).encode("utf-8")).hexdigest()
    return digest, len(hashes)


def directory_manifest(path: Path, base: Path) -> dict:
    """与 m5_manifest.directory_manifest 相同的目录工件规范（负向一致性由测试保证）。"""
    files, skipped = [], []
    if path.exists():
        for item in sorted(path.rglob("*"), key=lambda q: q.name):
            if item.is_symlink():
                skipped.append(item.relative_to(base).as_posix())
                continue
            if not item.is_file():
                continue
            rel = item.relative_to(base).as_posix()
            if (item.name in EXCLUDE_NAMES or item.name.startswith(".")
                    or item.name.endswith(EXCLUDE_SUFFIXES)):
                continue
            files.append({"path": rel, "bytes": item.stat().st_size, "sha256": sha256_file(item)})
    files.sort(key=lambda entry: entry["path"])
    skipped.sort()
    digest = hashlib.sha256()
    for entry in files:
        digest.update(entry["path"].encode())
        digest.update(str(entry["bytes"]).encode())
        digest.update(entry["sha256"].encode())
    return {"files": files, "dir_sha256": digest.hexdigest(), "skipped_symlinks": skipped}


def rel(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return str(path)
