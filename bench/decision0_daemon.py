"""Persistent local loopback daemon for Decision0 scoring (FW-NAKEDAGENT-D0-01 Child A).

Eliminates per-call cold-start overhead by keeping a single scorer instance resident
behind a loopback-only (127.0.0.1) HTTP/JSON endpoint with optional bearer auth and
strict fail-closed error handling. Stdlib only.
"""
from __future__ import annotations

import hmac
import json
import socket
import threading
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class _IPv6ThreadingHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer bound to an IPv6 address (the base class is AF_INET only)."""

    address_family = socket.AF_INET6


class Decision0DaemonServer:
    """Loopback-only persistent HTTP scorer server for Decision0NoulGate."""

    def __init__(
        self,
        scorer: Callable[[dict[str, Any]], dict[str, Any]],
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        auth_token: str | None = None,
        max_body_bytes: int = 65536,
        read_timeout_s: float = 5.0,
    ) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError(f"Decision0DaemonServer must bind loopback only, got {host!r}")
        if read_timeout_s <= 0:
            raise ValueError("read_timeout_s must be positive")
        self._scorer = scorer
        self._auth_token = auth_token
        self._max_body_bytes = max_body_bytes
        self._read_timeout_s = read_timeout_s
        self._lock = threading.Lock()
        self._call_count = 0

        parent = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self) -> None:
                # Bound every socket read/write for this connection. Without
                # this, a client can declare a legal Content-Length, send a
                # partial body, and hold a worker thread indefinitely.
                super().setup()
                self.connection.settimeout(parent._read_timeout_s)

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _send(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/health":
                    self._send(200, {"status": "ok", "calls": parent._call_count})
                else:
                    self._send(404, {"error": "not_found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path != "/score":
                    self._send(404, {"error": "not_found"})
                    return
                if parent._auth_token:
                    hdr = self.headers.get("Authorization", "")
                    expected = f"Bearer {parent._auth_token}"
                    if not hmac.compare_digest(hdr, expected):
                        self._send(401, {"error": "unauthorized"})
                        return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send(400, {"error": "invalid_content_length"})
                    return
                if length <= 0 or length > parent._max_body_bytes:
                    self._send(413, {"error": "payload_too_large"})
                    return
                try:
                    raw = self.rfile.read(length)
                except (TimeoutError, OSError):
                    self.close_connection = True
                    try:
                        self._send(408, {"error": "request_timeout"})
                    except OSError:
                        pass
                    return
                try:
                    case = json.loads(raw.decode("utf-8"))
                    if not isinstance(case, dict):
                        raise ValueError("case must be an object")
                except Exception:
                    self._send(400, {"error": "invalid_json"})
                    return
                try:
                    result = parent._scorer(case)
                    with parent._lock:
                        parent._call_count += 1
                    self._send(200, result)
                except Exception:
                    self._send(500, {"error": "scorer_error"})

        server_cls = _IPv6ThreadingHTTPServer if host == "::1" else ThreadingHTTPServer
        self._httpd = server_cls((host, port), Handler)
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        if ":" in host:  # IPv6 literal: URLs need it in brackets
            host = f"[{host}]"
        return f"http://{host}:{port}"

    def start(self) -> "Decision0DaemonServer":
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        # shutdown() waits for serve_forever() to acknowledge, so calling it on a
        # server that never started blocks forever. Only a started server needs it.
        if self._thread is not None:
            self._httpd.shutdown()
        self._httpd.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None


class Decision0DaemonClient:
    """Callable runner adapter compatible with Decision0NoulGate(runner=...)."""

    def __init__(self, base_url: str, *, auth_token: str | None = None, timeout_s: float = 5.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._auth_token = auth_token
        self._timeout_s = timeout_s
        # The daemon is loopback-only. An empty ProxyHandler prevents
        # environment proxies from receiving the bearer token and scoring
        # payload (or supplying the response) when loopback is absent from
        # NO_PROXY, notably for the IPv6 [::1] form.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def __call__(self, case: dict[str, Any]) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self._auth_token:
            headers["Authorization"] = f"Bearer {self._auth_token}"
        req = urllib.request.Request(
            f"{self._base_url}/score",
            data=json.dumps(case, separators=(",", ":")).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with self._opener.open(req, timeout=self._timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))
