"""The recording reverse proxy: one HTTP request and response per run.

Ported from mcps-practise tap/http.py at 01ed03a (HTTP mode), cut down to one POST per run.
"""

from __future__ import annotations

import base64
import http.client
import http.server
import json
import socket
import threading
import time
from pathlib import Path
from typing import Any


class Trace:
    """The trace file: one JSON object per line, flushed as each is written."""

    def __init__(self, path: Path) -> None:
        self._file = path.open("w", encoding="utf-8")
        self._lock = threading.Lock()
        self._seq = 0
        self._start = time.monotonic_ns()

    def record(self, direction: str, kind: str, **fields: Any) -> None:
        with self._lock:
            if self._file.closed:
                return
            record: dict[str, Any] = {"seq": self._seq, "t_ns": time.monotonic_ns() - self._start}
            record.update(dir=direction, kind=kind, **fields)
            self._file.write(json.dumps(record) + "\n")
            self._file.flush()
            self._seq += 1

    def chunk(self, data: bytes) -> None:
        try:
            self.record("s2c", "chunk", text=data.decode("utf-8"))
        except UnicodeDecodeError:
            self.record("s2c", "chunk", b64=base64.b64encode(data).decode("ascii"))

    def close(self) -> None:
        with self._lock:
            self._file.close()


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str) -> None:
        super().__init__("localhost")
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.path)


class Tap(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, upstream: str, trace: Trace) -> None:
        super().__init__(("127.0.0.1", 0), Exchange)
        self.upstream = upstream
        self.trace = trace


class Exchange(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    server: Tap

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        trace = self.server.trace
        self.close_connection = True
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        trace.record(
            "c2s",
            "request",
            method=self.command,
            path=self.path,
            headers=self.headers.items(),
            dropped=[],
            body=body.decode("utf-8", "replace"),
        )
        conn = UnixConnection(self.server.upstream)
        conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
        for name, value in self.headers.items():
            conn.putheader(name, value)
        conn.endheaders(body)
        response = conn.getresponse()
        trace.record(
            "s2c",
            "response",
            status=response.status,
            reason=response.reason,
            headers=response.getheaders(),
            dropped=[],
        )
        chunked = response.getheader("Content-Length") is None
        self.send_response_only(response.status, response.reason)
        for name, value in response.getheaders():
            if name.lower() not in ("transfer-encoding", "connection"):
                self.send_header(name, value)
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        self.send_header("Connection", "close")
        self.end_headers()
        while data := response.read1(65536):
            trace.chunk(data)
            self.wfile.write(b"%x\r\n%b\r\n" % (len(data), data) if chunked else data)
        trace.record("tap", "upstream-closed")
        if chunked:
            self.wfile.write(b"0\r\n\r\n")
        conn.close()
