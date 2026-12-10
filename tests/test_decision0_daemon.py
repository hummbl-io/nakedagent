"""Tests for persistent loopback Decision0DaemonServer/Client (FW-NAKEDAGENT-D0-01)."""
from __future__ import annotations

import unittest
import urllib.error

from nakedagent.decision0_daemon import Decision0DaemonClient, Decision0DaemonServer


class Decision0DaemonTests(unittest.TestCase):
    def test_rejects_non_loopback_bind(self) -> None:
        with self.assertRaises(ValueError):
            Decision0DaemonServer(lambda c: c, host="0.0.0.0")

    def test_persistent_scoring_roundtrip_and_auth_fail_closed(self) -> None:
        calls = 0

        def scorer(case: dict) -> dict:
            nonlocal calls
            calls += 1
            return {"label": "allow", "scores": {"allow": 0.995}, "calls": calls, "task": case.get("task")}

        server = Decision0DaemonServer(scorer, auth_token="d0-secret").start()
        try:
            good = Decision0DaemonClient(server.url, auth_token="d0-secret")
            r1 = good({"task": "t1"})
            r2 = good({"task": "t2"})
            self.assertEqual(r1["calls"], 1)
            self.assertEqual(r2["calls"], 2)

            bad = Decision0DaemonClient(server.url, auth_token="wrong")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                bad({"task": "t3"})
            self.assertEqual(ctx.exception.code, 401)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
