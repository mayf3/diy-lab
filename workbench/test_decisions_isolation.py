#!/usr/bin/env python3
"""决策库隔离回归：HTTP 服务必须只读写 --decisions-file 指定的库。

背景：Batch 4 的 HTTP 测试曾把测试回执写入真实决策库
（见 source-data/christmas-buddy/phase5/incidents/2026-11-29-decisions-store-pollution.md）。
本测试验证：隔离服务 + 临时库写入/读取期间，真实库字节与条数完全不变。
运行：python3 workbench/test_decisions_isolation.py
"""
from __future__ import annotations

import hashlib
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from workbench.kernel import gates  # noqa: E402

REAL = Path.home() / "Documents/DIY/eda-toolchain/workbench-decisions.json"


def digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "MISSING"


def count(p: Path) -> int:
    if not p.exists():
        return 0
    try:
        return len(json.loads(p.read_text()).get("receipts", []))
    except Exception:
        return -1


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.loads(r.read().decode())


def main() -> int:
    before_hash, before_count = digest(REAL), count(REAL)
    tmp = Path(tempfile.mkdtemp(prefix="cbu_dec_iso_"))
    store = tmp / "decisions.json"
    state = tmp / "state.json"
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "workbench/serve.py"), "--port", str(port),
         "--state-file", str(state), "--decisions-file", str(store)],
        cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(60):
            try:
                get(base + "/api/status")
                break
            except Exception:
                time.sleep(0.25)
        else:
            print("[FAIL] 隔离服务未就绪"); return 1
        v0 = get(base + "/api/decisions")
        n0 = len(v0["christmas-buddy"]["receipts"])
        rec = gates.make_receipt("christmas-buddy", "eda_route", "local",
                                   note="B5-isolation-test", root=ROOT)
        gates.DecisionStore(store).add(rec)
        v1 = get(base + "/api/decisions")
        n1 = len(v1["christmas-buddy"]["receipts"])
        store_field = v1["christmas-buddy"]["store"]
        real_now_hash, real_now_count = digest(REAL), count(REAL)
        checks = {
            "isolated_store_read_zero": n0 == 0,
            "isolated_store_visible_after_write": n1 == 1,
            "server_points_to_isolated_store": str(store) == store_field,
            "real_store_hash_unchanged": real_now_hash == before_hash,
            "real_store_count_unchanged": real_now_count == before_count,
        }
        for k, v in checks.items():
            print(f"[{'PASS' if v else 'FAIL'}] {k}")
        print(f"real store receipts: {real_now_count} (before {before_count})")
        return 0 if all(checks.values()) else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
