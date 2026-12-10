"""Tests for persistent loopback Decision0DaemonServer/Client (FW-NAKEDAGENT-D0-01)."""
from __future__ import annotations

import importlib.util
import unittest
import urllib.error
from pathlib import Path

_MOD_PATH = Path(__file__).resolve().parents[1] / "bench" / "decision0_daemon.py"
_SPEC = importlib.util.spec_from_file_location("bench_decision0_daemon", _MOD_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)
Decision0DaemonClient = _MOD.Decision0DaemonClient
Decision0DaemonServer = _MOD.Decision0DaemonServer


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
