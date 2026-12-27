"""The recording reverse proxy: one HTTP request and its response per run.

It listens on 127.0.0.1 and forwards to a Unix socket. The client gets the upstream's status,
reason, end-to-end headers (order, names, values) and body bytes, each read forwarded at once.
Only the framing between tap and client is the tap's own: a body without Content-Length is
re-chunked, one chunk per read, and every connection is closed after its response.

Recorded: the request (with its body), the response head, the body as read after transfer
decoding, and how the stream ended: exactly one of `upstream-closed` (the upstream ended it,
with `clean` false if it broke off), `client-closed` (the client hung up first) or `cut`.
A 502 the tap makes up because the upstream sent no response is recorded as `no-response`,
never as a response.
Not recorded: the values of credential headers, chunk sizes and trailers, TCP boundaries, and
SSE events as such (turning chunks into events is the viewer's job).

Ported from mcps-practise tap/http.py at 01ed03a (HTTP mode), cut down to one POST per run.
"""

from __future__ import annotations

import base64
import codecs
import http.client
import http.server
import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

CHUNK = 65536
CREDENTIALS = frozenset(
    {"authorization", "x-api-key", "cookie", "set-cookie", "proxy-authorization"}
)
# Headers about one connection, not about the message: each side of the tap has its own.
HOP_BY_HOP = frozenset(
    {"connection", "keep-alive", "proxy-connection", "te", "trailer", "transfer-encoding",
     "upgrade"}
)

Headers = list[tuple[str, str]]


def end_to_end(headers: Headers) -> Headers:
    """The headers to forward: all but the hop-by-hop ones and any that `Connection` names."""
    skip = set(HOP_BY_HOP)
    for name, value in headers:
        if name.lower() == "connection":
            skip.update(token.strip().lower() for token in value.split(","))
    return [(name, value) for name, value in headers if name.lower() not in skip]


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

    def head(self, direction: str, kind: str, headers: Headers, **fields: Any) -> None:
        """A request or response record. Credential values never reach the file."""
        kept = [(n, v) for n, v in headers if n.lower() not in CREDENTIALS]
        dropped = [n for n, _ in headers if n.lower() in CREDENTIALS]
        self.record(direction, kind, **fields, headers=kept, dropped=dropped)

    def chunk(self, data: bytes) -> None:
        try:
            self.record("s2c", "chunk", text=data.decode("utf-8"))
        except UnicodeDecodeError:
            self.record("s2c", "chunk", b64=base64.b64encode(data).decode("ascii"))

    def close(self) -> None:
        with self._lock:
            self._file.close()


class EventCounter:
    """Finds where the Nth server-sent event ends, in a stream read piece by piece.

    An event here is a block of lines, ended by a blank line, with at least one `data:` line.
    A line ends at LF, CRLF or CR.
    """

    def __init__(self, wanted: int) -> None:
        self.wanted = wanted
        self._count = 0
        self._line = bytearray()
        self._has_data = False
        self._after_cr = False
        self._first_line = True

    def end_of_last(self, piece: bytes) -> int | None:
        """How much of `piece` completes event number `wanted`, or None if it does not."""
        for index, byte in enumerate(piece):
            if byte == ord("\n") and self._after_cr:
                self._after_cr = False  # the second half of a CRLF
                continue
            self._after_cr = byte == ord("\r")
            if byte not in b"\r\n":
                self._line.append(byte)
                continue
            line = bytes(self._line)
            self._line.clear()
            if self._first_line:
                line = line.removeprefix(codecs.BOM_UTF8)  # a stream may open with one
                self._first_line = False
            if line:
                self._has_data = self._has_data or line.startswith(b"data:")
            elif self._has_data:
                self._has_data = False
                self._count += 1
                if self._count == self.wanted:
                    end = index + 1
                    return end + 1 if piece[index : end + 1] == b"\r\n" else end
        return None


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str) -> None:
        super().__init__("localhost")
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.path)


class Tap(http.server.ThreadingHTTPServer):
    daemon_threads = True  # a stream still open does not stop the tap from exiting

    def __init__(self, upstream: str, trace: Trace, cut_after: int | None = None) -> None:
        super().__init__(("127.0.0.1", 0), Exchange)
        self.upstream = upstream
        self.trace = trace
        self.cut_after = cut_after


class Exchange(http.server.BaseHTTPRequestHandler):
    """One request and response.

    Every record is written before the bytes it describes are sent on, so the trace is
    already complete when the client sees the end of the response.
    """

    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    server: Tap

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        self.close_connection = True
        self.ended = False
        self.ending = threading.Lock()
        if "Transfer-Encoding" in self.headers:
            self.send_error(411)  # AG-UI clients send a Content-Length
            return
        declared = self.headers.get("Content-Length", "0").strip()
        if not (declared.isascii() and declared.isdigit()):
            self.send_error(400, "Bad Content-Length")
            return
        length = int(declared)
        body = self.rfile.read(length)
        headers: Headers = self.headers.items()
        try:
            recorded = {"body": body.decode("utf-8")}
        except UnicodeDecodeError:
            recorded = {"b64": base64.b64encode(body).decode("ascii")}
        self.server.trace.head(
            "c2s",
            "request",
            headers,
            method=self.command,
            path=self.path,
            **recorded,
        )
        if len(body) < length:
            self.end("client-closed")
            return
        conn = UnixConnection(self.server.upstream)
        try:
            self.relay(conn, headers, body)
        finally:
            conn.close()

    do_GET = do_POST

    def end(self, kind: str, **fields: Any) -> bool:
        """Record how the exchange ended. Only the first caller's record is written."""
        with self.ending:
            if self.ended:
                return False
            self.ended = True
            self.server.trace.record("tap", kind, **fields)
            return True

    def watch_client(self, upstream: socket.socket) -> None:
        """Wait for the client to hang up, then hang up on the upstream.

        Without this a client that leaves a quiet stream would go unnoticed. `relay` wakes
        the wait when the exchange is over, and `end` then ignores it.
        """
        try:
            if self.connection.recv(1, socket.MSG_PEEK):
                return  # more bytes from the client, not a hang-up
        except OSError:
            pass
        if self.end("client-closed"):
            try:
                upstream.shutdown(socket.SHUT_RDWR)  # wakes a blocked read
            except OSError:
                pass

    def relay(self, conn: UnixConnection, headers: Headers, body: bytes) -> None:
        watch = None
        try:
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for name, value in end_to_end(headers):
                if name.lower() != "expect":  # already answered by this server
                    conn.putheader(name, value)
            try:
                conn.endheaders(body)
            except BrokenPipeError:
                pass  # it stopped reading, but may have answered first: getresponse() tells
            assert conn.sock
            watch = threading.Thread(target=self.watch_client, args=(conn.sock,), daemon=True)
            watch.start()
            response = conn.getresponse()
            self.respond(response)
        except (OSError, ValueError, http.client.HTTPException) as problem:
            # No response head from the upstream: the client has been sent nothing yet.
            if self.end("upstream-closed", clean=False):
                # The type only: the message can quote a header value.
                self.bad_gateway(type(problem).__name__)
        finally:
            if watch:
                try:
                    self.connection.shutdown(socket.SHUT_RD)  # wakes the watch
                except OSError:
                    pass
                watch.join()

    def bad_gateway(self, why: str) -> None:
        self.server.trace.record("tap", "no-response", status=502, reason=why)
        try:
            self.send_response_only(502, "Bad Gateway")
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
        except OSError:
            pass

    def respond(self, response: http.client.HTTPResponse) -> None:
        """Send the response head, then the body. Never raises for a peer that has gone."""
        headers = response.getheaders()
        self.server.trace.head(
            "s2c", "response", headers, status=response.status, reason=response.reason
        )
        has_body = response.status not in (204, 304)
        sized = not response.chunked and response.getheader("Content-Length") is not None
        chunked = has_body and not sized and self.request_version != "HTTP/1.0"
        if not has_body or response.length == 0:
            self.end("upstream-closed", clean=True)
        try:
            self.send_response_only(response.status, response.reason)
            for name, value in end_to_end(headers):
                if not (response.chunked and name.lower() == "content-length"):
                    self.send_header(name, value)
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            if has_body:
                self.pump(response, chunked)
        except OSError:
            self.end("client-closed")

    def pump(self, response: http.client.HTTPResponse, chunked: bool) -> None:
        """Forward the body read by read; a broken or cut body gets no clean end."""
        counter = None
        kind = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
        if self.server.cut_after and kind == "text/event-stream":
            counter = EventCounter(self.server.cut_after)
        clean = True
        while True:
            try:
                data = response.read1(CHUNK)
            except (OSError, http.client.HTTPException):
                clean = False
                break
            if not data:
                clean = not response.length  # bytes still owed under Content-Length
                break
            if self.ended:
                return  # the client has left
            keep = counter.end_of_last(data) if counter else None
            if keep is not None:
                data = data[:keep]
            self.server.trace.chunk(data)
            if keep is not None:
                self.end("cut", after=self.server.cut_after)
            elif response.length == 0:
                self.end("upstream-closed", clean=True)  # this is the last piece
            self.wfile.write(b"%x\r\n%b\r\n" % (len(data), data) if chunked else data)
            if keep is not None:
                return
        self.end("upstream-closed", clean=clean)
        if clean and chunked:
            self.wfile.write(b"0\r\n\r\n")
