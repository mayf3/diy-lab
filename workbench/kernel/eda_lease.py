"""EDA 外部工程资源租约（A3，最小领域实现）。

背景：primitives / agent-core 中没有可直接复用的通用资源租约原语（已检索：
只有治理锁/规范治理，无外部资源写锁）——因此这里实现**仅覆盖 EDA 工程**的最小租约，
不扩展为通用平台。

语义：
- 身份：规范化真实路径（Path.resolve()）→ sha256；与 git 工作树、cwd 无关，
  因此换 worktree 也绕不过同一把锁。
- 单一写入者：原子创建租约文件（O_CREAT|O_EXCL），冲突即拒绝写入。
- 可追溯：holder / session / pid / host / started_at / scope / heartbeat / 事件历史。
- 安全恢复：持锁进程已死或心跳超时 → 可被 reclaim，旧记录完整保留在 events。
- 校验：verify 同时校验 token、路径身份、scope、pid 存活与心跳。

租约文件在仓库外：~/Documents/DIY/eda-toolchain/leases/eda-<sha256>.json。
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import socket
import sys
import time
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DIR = Path.home() / "Documents/DIY/eda-toolchain/leases"
SCHEMA = "eda-lease/1.0"
SCOPES = {"read", "write", "write-wire", "write-pcb", "write-symbol"}


class LeaseError(RuntimeError):
    def __init__(self, code: str, message: str, holder: dict | None = None):
        super().__init__(message)
        self.code = code
        self.holder = holder


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class EdaLease:
    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory or DEFAULT_DIR).expanduser()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)

    # ---- identity ----
    @staticmethod
    def canonical(project: Path) -> Path:
        path = Path(project).expanduser()
        if not path.exists():
            raise LeaseError("project_missing", f"工程路径不存在: {path}")
        return path.resolve()

    def identity(self, project: Path) -> tuple[str, Path]:
        canon = self.canonical(project)
        digest = hashlib.sha256(str(canon).encode("utf-8")).hexdigest()[:32]
        return digest, self.directory / f"eda-{digest}.json"

    # ---- locking ----
    @contextmanager
    def _guard(self, lease_file: Path):
        guard = lease_file.with_suffix(".guard")
        with guard.open("a+") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _read(self, lease_file: Path) -> dict | None:
        if not lease_file.is_file():
            return None
        try:
            return json.loads(lease_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _write(self, lease_file: Path, payload: dict) -> None:
        tmp = lease_file.with_suffix(f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, lease_file)

    @staticmethod
    def _stale(payload: dict, ttl: int) -> tuple[bool, str]:
        if not _pid_alive(payload.get("pid")):
            return True, "holder pid 已不存在"
        from datetime import datetime, timezone
        try:
            beat_dt = datetime.fromisoformat(payload["heartbeat_at"])
            if beat_dt.tzinfo is None:
                beat_dt = beat_dt.replace(tzinfo=timezone.utc)
            beat = (datetime.now(timezone.utc) - beat_dt).total_seconds()
        except (KeyError, ValueError):
            return True, "心跳时间不可解析"
        if beat > ttl:
            return True, f"心跳超时（>{ttl}s）"
        return False, ""

    # ---- api ----
    def acquire(self, project: Path, holder: str, scope: str = "write", *,
                session_id: str | None = None, ttl: int = 900) -> dict:
        if scope not in SCOPES:
            raise LeaseError("bad_scope", f"scope 必须是 {sorted(SCOPES)}")
        canon = self.canonical(project)
        digest, lease_file = self.identity(canon)
        with self._guard(lease_file):
            current = self._read(lease_file)
            now = _now()
            if current and current.get("status") == "held":
                stale, why = self._stale(current, ttl)
                if not stale:
                    raise LeaseError(
                        "lease_conflict",
                        f"工程已被 {current.get('holder')} 持有（pid={current.get('pid')}，"
                        f"session={current.get('session_id')}，scope={current.get('scope')}）", current)
                history = current.get("events") or []
                history.append({"at": now, "event": "reclaim_stale", "reason": why,
                                "previous_holder": current.get("holder"),
                                "previous_pid": current.get("pid")})
            else:
                history = (current or {}).get("events") or []
            token = hashlib.sha256(
                f"{digest}:{holder}:{now}:{os.getpid()}:{time.time_ns()}".encode()).hexdigest()[:32]
            payload = {
                "schema": SCHEMA,
                "status": "held",
                "identity": digest,
                "canonical_path": str(canon),
                "holder": holder,
                "session_id": session_id,
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "scope": scope,
                "started_at": now,
                "heartbeat_at": now,
                "ttl_s": ttl,
                "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
                "events": history + [{"at": now, "event": "acquire", "holder": holder,
                                       "scope": scope, "pid": os.getpid()}],
            }
            self._write(lease_file, payload)
            return {"ok": True, "token": token, "lease_file": str(lease_file),
                    "identity": digest, "canonical_path": str(canon), "holder": holder,
                    "scope": scope, "started_at": now, "pid": os.getpid(),
                    "reclaimed": bool(current and (current.get("status") == "held"))}

    def status(self, project: Path, ttl: int = 900) -> dict:
        canon = self.canonical(project)
        digest, lease_file = self.identity(canon)
        payload = self._read(lease_file)
        if not payload:
            return {"state": "free", "identity": digest, "canonical_path": str(canon)}
        stale, why = self._stale(payload, payload.get("ttl_s", ttl))
        return {"state": "stale" if (payload.get("status") == "held" and stale) else payload.get("status"),
                "identity": digest, "canonical_path": str(canon),
                "holder": payload.get("holder"), "session_id": payload.get("session_id"),
                "pid": payload.get("pid"), "scope": payload.get("scope"),
                "started_at": payload.get("started_at"), "heartbeat_at": payload.get("heartbeat_at"),
                "stale_reason": why if stale else None,
                "events": payload.get("events", [])[-5:]}

    def _verify_payload(self, payload: dict | None, token: str, scope: str, ttl: int) -> None:
        if not payload or payload.get("status") != "held":
            raise LeaseError("lease_missing", "没有有效租约；写入前必须先 acquire")
        if hashlib.sha256(token.encode()).hexdigest() != payload.get("token_sha256"):
            raise LeaseError("token_mismatch", "token 与租约不匹配")
        stale, why = self._stale(payload, payload.get("ttl_s", ttl))
        if stale:
            raise LeaseError("lease_stale", f"租约已失效：{why}")
        allowed = {"read": {"read"},
                   "write": {"read", "write", "write-wire", "write-pcb", "write-symbol"}}
        if scope not in allowed.get(payload.get("scope"), {payload.get("scope")}):
            raise LeaseError("scope_denied",
                             f"租约 scope={payload.get('scope')} 不允许 {scope} 操作")

    def verify(self, project: Path, token: str, scope: str = "write", ttl: int = 900) -> dict:
        canon = self.canonical(project)
        digest, lease_file = self.identity(canon)
        with self._guard(lease_file):
            payload = self._read(lease_file)
            self._verify_payload(payload, token, scope, ttl)
        return {"ok": True, "holder": payload.get("holder"),
                "scope": payload.get("scope"), "canonical_path": str(canon)}

    def renew(self, project: Path, token: str, ttl: int = 900) -> dict:
        canon = self.canonical(project)
        digest, lease_file = self.identity(canon)
        with self._guard(lease_file):
            payload = self._read(lease_file)
            self._verify_payload(payload, token, "read", ttl)
            payload["heartbeat_at"] = _now()
            self._write(lease_file, payload)
        return {"ok": True, "heartbeat_at": payload["heartbeat_at"]}

    def release(self, project: Path, token: str) -> dict:
        canon = self.canonical(project)
        digest, lease_file = self.identity(canon)
        with self._guard(lease_file):
            payload = self._read(lease_file)
            if not payload:
                return {"ok": True, "released": False, "note": "无租约"}
            if hashlib.sha256(token.encode()).hexdigest() != payload.get("token_sha256"):
                raise LeaseError("token_mismatch", "token 与租约不匹配，拒绝释放他人租约")
            payload["status"] = "released"
            payload["released_at"] = _now()
            payload["events"] = (payload.get("events") or []) + [
                {"at": payload["released_at"], "event": "release", "holder": payload.get("holder")}]
            self._write(lease_file, payload)
        return {"ok": True, "released": True, "released_at": payload["released_at"]}


def project_from_register(root: Path) -> Path:
    register = json.loads((root / "source-data/christmas-buddy/eda/workspace-register.json")
                          .read_text(encoding="utf-8"))
    return Path(register["project"]["path"]).expanduser()


def main(argv: list[str]) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Christmas Buddy EDA 工程写锁（最小领域租约）")
    parser.add_argument("action", choices=["acquire", "status", "verify", "renew", "release"])
    parser.add_argument("--project", type=Path, default=None, help="默认取 workspace-register")
    parser.add_argument("--holder", default="unknown")
    parser.add_argument("--session", default=None)
    parser.add_argument("--scope", default="write")
    parser.add_argument("--token", default=None)
    parser.add_argument("--ttl", type=int, default=900)
    parser.add_argument("--dir", type=Path, default=None, help="租约目录（测试用）")
    args = parser.parse_args(argv[1:])
    root = Path(__file__).resolve().parents[2]  # kernel/ → workbench/ → repo
    project = args.project or project_from_register(root)
    lease = EdaLease(args.dir)
    try:
        if args.action == "acquire":
            out = lease.acquire(project, args.holder, args.scope,
                                session_id=args.session, ttl=args.ttl)
        elif args.action == "status":
            out = lease.status(project, ttl=args.ttl)
        elif args.action == "verify":
            out = lease.verify(project, args.token or "", args.scope, ttl=args.ttl)
        elif args.action == "renew":
            out = lease.renew(project, args.token or "", ttl=args.ttl)
        else:
            out = lease.release(project, args.token or "")
    except LeaseError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "error": str(exc),
                          "holder": exc.holder}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
