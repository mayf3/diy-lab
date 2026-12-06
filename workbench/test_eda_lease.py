"""A3：EDA 资源租约测试（独立临时目录，不触碰真实工程与真实租约目录）。"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import eda_lease  # noqa: E402


class EdaLeaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.project = base / "proj" / "P.eprj3"
        self.project.parent.mkdir(parents=True)
        self.project.write_text("{}", encoding="utf-8")
        self.leases = base / "leases"
        self.store = eda_lease.EdaLease(self.leases)

    def tearDown(self):
        self.tmp.cleanup()

    def test_single_writer_conflict(self):
        first = self.store.acquire(self.project, "alice", "write", session_id="s1")
        self.assertTrue(first["ok"])
        self.assertEqual(self.store.status(self.project)["holder"], "alice")
        with self.assertRaises(eda_lease.LeaseError) as ctx:
            self.store.acquire(self.project, "bob", "write")
        self.assertEqual(ctx.exception.code, "lease_conflict")
        self.assertEqual(ctx.exception.holder["holder"], "alice")
        self.store.release(self.project, first["token"])
        self.assertEqual(self.store.status(self.project)["state"], "released")
        second = self.store.acquire(self.project, "bob", "write")
        self.assertEqual(self.store.status(self.project)["holder"], "bob")
        self.store.release(self.project, second["token"])

    def test_verify_token_scope_and_pid(self):
        lease = self.store.acquire(self.project, "alice", "write", session_id="s1")
        self.store.verify(self.project, lease["token"], "write-wire")
        with self.assertRaises(eda_lease.LeaseError) as ctx:
            self.store.verify(self.project, "wrong-token", "write")
        self.assertEqual(ctx.exception.code, "token_mismatch")
        read_only = self.store.acquire(self.project, "alice", "read") if False else None
        # read 租约不能写：释放后以 read 获取
        self.store.release(self.project, lease["token"])
        read_lease = self.store.acquire(self.project, "alice", "read")
        with self.assertRaises(eda_lease.LeaseError) as ctx:
            self.store.verify(self.project, read_lease["token"], "write-wire")
        self.assertEqual(ctx.exception.code, "scope_denied")
        self.store.release(self.project, read_lease["token"])

    def test_stale_lease_reclaimed_with_audit(self):
        lease = self.store.acquire(self.project, "dead-agent", "write")
        digest, path = self.store.identity(self.project)
        payload = json.loads(path.read_text())
        payload["pid"] = 999999  # 不存在
        payload["heartbeat_at"] = "2026-01-01T00:00:00+00:00"
        path.write_text(json.dumps(payload))
        self.assertEqual(self.store.status(self.project)["state"], "stale")
        new = self.store.acquire(self.project, "alice", "write")
        self.assertTrue(new["reclaimed"])
        events = [e["event"] for e in json.loads(path.read_text())["events"]]
        self.assertIn("reclaim_stale", events)
        self.store.release(self.project, new["token"])

    def test_heartbeat_timeout_reclaim(self):
        lease = self.store.acquire(self.project, "slow-agent", "write", ttl=1)
        digest, path = self.store.identity(self.project)
        payload = json.loads(path.read_text())
        payload["heartbeat_at"] = "2026-01-01T00:00:00+00:00"
        path.write_text(json.dumps(payload))
        self.store.acquire(self.project, "alice", "write", ttl=1)
        state = self.store.status(self.project)
        self.assertEqual(state["holder"], "alice")

    def test_different_paths_same_identity_via_realpath(self):
        link = Path(self.tmp.name) / "link.eprj3"
        os.symlink(self.project, link)
        lease = self.store.acquire(link, "alice", "write")
        with self.assertRaises(eda_lease.LeaseError):
            self.store.acquire(self.project, "bob", "write")
        self.store.release(self.project, lease["token"])

    def test_concurrent_acquire_only_one_wins(self):
        results = []

        def attempt(name):
            try:
                out = self.store.acquire(self.project, name, "write")
                results.append((name, "ok", out["token"]))
            except eda_lease.LeaseError as exc:
                results.append((name, exc.code, None))

        threads = [threading.Thread(target=attempt, args=(f"h{i}",)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        winners = [r for r in results if r[1] == "ok"]
        losers = [r for r in results if r[1] == "lease_conflict"]
        self.assertEqual(len(winners), 1, f"应只有一个写入者: {results}")
        self.assertEqual(len(losers), 7)
        self.store.release(self.project, winners[0][2])

    def test_release_by_other_token_denied(self):
        lease = self.store.acquire(self.project, "alice", "write")
        with self.assertRaises(eda_lease.LeaseError) as ctx:
            self.store.release(self.project, "someone-else")
        self.assertEqual(ctx.exception.code, "token_mismatch")
        self.assertEqual(self.store.status(self.project)["holder"], "alice")
        self.store.release(self.project, lease["token"])


if __name__ == "__main__":
    unittest.main()
