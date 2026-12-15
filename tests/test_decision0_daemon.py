"""Tests for persistent loopback Decision0DaemonServer/Client (FW-NAKEDAGENT-D0-01)."""
from __future__ import annotations

import importlib.util
import os
import socket
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

_MOD_PATH = Path(__file__).resolve().parents[1] / "bench" / "decision0_daemon.py"
_SPEC = importlib.util.spec_from_file_location("bench_decision0_daemon", _MOD_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)
Decision0DaemonClient = _MOD.Decision0DaemonClient
Decision0DaemonServer = _MOD.Decision0DaemonServer


def _ipv6_loopback_available() -> bool:
    """Probe with a raw socket, so a daemon that cannot bind ::1 fails instead of skipping."""
    if not socket.has_ipv6:
        return False
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(("::1", 0))
    except OSError:
        return False
    return True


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

    def test_stop_without_start_returns_and_frees_port(self) -> None:
        server = Decision0DaemonServer(lambda c: c)
        port = int(server.url.rsplit(":", 1)[1])
        done = threading.Event()
        worker = threading.Thread(target=lambda: (server.stop(), done.set()), daemon=True)
        worker.start()
        self.assertTrue(done.wait(5), "stop() before start() must not block")
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", port))  # the socket was closed

    def test_stop_twice_after_start_is_safe(self) -> None:
        server = Decision0DaemonServer(lambda c: c).start()
        server.stop()
        server.stop()

    @unittest.skipUnless(_ipv6_loopback_available(), "::1 is not bindable on this host")
    def test_ipv6_loopback_binds_and_serves(self) -> None:
        server = Decision0DaemonServer(lambda c: {"echo": c.get("task")}, host="::1").start()
        try:
            self.assertTrue(server.url.startswith("http://[::1]:"), server.url)
            self.assertEqual(Decision0DaemonClient(server.url)({"task": "v6"}), {"echo": "v6"})
        finally:
            server.stop()

    def test_client_ignores_environment_proxy_for_loopback(self) -> None:
        server = Decision0DaemonServer(lambda c: {"echo": c.get("task")}).start()
        proxy_env = {
            "http_proxy": "http://127.0.0.1:9",
            "https_proxy": "http://127.0.0.1:9",
            "HTTP_PROXY": "http://127.0.0.1:9",
            "HTTPS_PROXY": "http://127.0.0.1:9",
            "no_proxy": "",
            "NO_PROXY": "",
        }
        try:
            with mock.patch.dict(os.environ, proxy_env, clear=False):
                client = Decision0DaemonClient(server.url)
                self.assertEqual(client({"task": "direct"}), {"echo": "direct"})
        finally:
            server.stop()

    def test_partial_body_times_out_and_daemon_stays_available(self) -> None:
        server = Decision0DaemonServer(lambda c: {"echo": c.get("task")}, read_timeout_s=0.1).start()
        try:
            host, port_text = server.url.removeprefix("http://").rsplit(":", 1)
            with socket.create_connection((host, int(port_text)), timeout=2) as conn:
                conn.settimeout(2)
                conn.sendall(
                    b"POST /score HTTP/1.1\r\n"
                    b"Host: loopback\r\n"
                    b"Content-Type: application/json\r\n"
                    b"Content-Length: 10\r\n"
                    b"\r\n"
                    b"{"
                )
                response = conn.recv(4096)
            self.assertIn(b" 408 ", response)
            self.assertEqual(Decision0DaemonClient(server.url)({"task": "after"}), {"echo": "after"})
        finally:
            server.stop()

    def test_ipv4_loopback_url_unbracketed(self) -> None:
        server = Decision0DaemonServer(lambda c: c)
        try:
            self.assertTrue(server.url.startswith("http://127.0.0.1:"), server.url)
        finally:
            server.stop()


if __name__ == "__main__":
    unittest.main()
