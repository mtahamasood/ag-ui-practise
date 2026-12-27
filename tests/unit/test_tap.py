"""The tap, run as a process between a raw client and a scripted Unix-socket upstream."""

from __future__ import annotations

import base64
import http.client
import json
import re
import select
import signal
import socket
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.unit.fake_upstream import TIMEOUT, FakeUpstream

ROOT = Path(__file__).resolve().parents[2]
LISTENING = re.compile(rb"tap: listening on http://127\.0\.0\.1:(\d+)\n")
HOP_BY_HOP = {"connection", "keep-alive", "transfer-encoding"}
BODY = b'{"threadId":"t","runId":"r"}'
Reply = Callable[[socket.socket, bytes], None]


@pytest.fixture
def where() -> Iterator[Path]:
    """A short private directory: a Unix socket path must stay under about 100 bytes."""
    with tempfile.TemporaryDirectory() as name:
        yield Path(name)


class Tap:
    def __init__(self, where: Path, *options: str) -> None:
        self.trace = where / "trace.jsonl"
        command = [sys.executable, "-m", "tap", "--upstream", f"unix:{where / 'up.sock'}"]
        self.process = subprocess.Popen(
            [*command, "--trace", str(self.trace), *options],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        assert self.process.stdout
        ready, _, _ = select.select([self.process.stdout], [], [], TIMEOUT)
        assert ready, "the tap printed nothing"
        self.first_line = self.process.stdout.readline()
        found = LISTENING.fullmatch(self.first_line)
        assert found, f"unexpected first line: {self.first_line!r}"
        self.port = int(found[1])

    def connect(self) -> socket.socket:
        return socket.create_connection(("127.0.0.1", self.port), timeout=TIMEOUT)

    def stop(self) -> int:
        self.process.terminate()
        return self.process.wait(TIMEOUT)

    def records(self) -> list[dict[str, Any]]:
        """Stop the tap, which finishes the trace, and read it."""
        assert self.stop() == 0, "the tap did not exit 0 on SIGTERM"
        return [json.loads(line) for line in self.trace.read_text("utf-8").splitlines()]


@contextmanager
def tapped(where: Path, reply: Reply, *options: str) -> Iterator[tuple[Tap, FakeUpstream]]:
    with FakeUpstream(str(where / "up.sock"), reply) as upstream:
        tap = Tap(where, *options)
        try:
            yield tap, upstream
        finally:
            if tap.process.poll() is None:
                tap.process.kill()
                tap.process.wait(TIMEOUT)


def request(*extra: str, body: bytes = BODY) -> bytes:
    lines = [
        "POST /agentic_chat HTTP/1.1",
        "Host: subject",
        "Content-Type: application/json",
        *extra,
        f"Content-Length: {len(body)}",
    ]
    return "\r\n".join(lines).encode() + b"\r\n\r\n" + body


def send(sock: socket.socket, raw: bytes) -> http.client.HTTPResponse:
    """Send a raw request and read the response head."""
    sock.sendall(raw)
    response = http.client.HTTPResponse(sock, method="POST")
    response.begin()
    return response


def end_to_end(response: http.client.HTTPResponse) -> list[tuple[str, str]]:
    return [(k, v) for k, v in response.getheaders() if k.lower() not in HOP_BY_HOP]


def chunk(data: bytes) -> bytes:
    return b"%x\r\n%b\r\n" % (len(data), data)


HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n"
CHUNKED = HEAD + b"Transfer-Encoding: chunked\r\n\r\n"
EVENTS = [b'data: {"n":1}\n\n', b'data: {"n":2}\n\n', b'data: {"n":3}\n\n']


def says(*pieces: bytes) -> Reply:
    """Write these pieces and close."""

    def reply(conn: socket.socket, _: bytes) -> None:
        for piece in pieces:
            conn.sendall(piece)

    return reply


def body_of(records: list[dict[str, Any]]) -> bytes:
    return b"".join(
        base64.b64decode(r["b64"]) if "b64" in r else r["text"].encode()
        for r in records
        if r["kind"] == "chunk"
    )


def kinds(records: list[dict[str, Any]]) -> list[str]:
    return [r["kind"] for r in records]


FRAMINGS = {
    "content-length": says(
        b"HTTP/1.1 422 Unprocessable Entity\r\nX-Twice: a\r\nX-Twice: b\r\n"
        b"Content-Length: 9\r\n\r\n\x00\xff\r\nbytes"
    ),
    "chunked": says(CHUNKED, *map(chunk, EVENTS), chunk(b"")),
    "close-delimited": says(HEAD + b"Connection: close\r\n\r\n", *EVENTS),
}


@pytest.mark.parametrize("framing", FRAMINGS)
def test_bytes_unchanged(where: Path, framing: str) -> None:
    raw = request("X-Mixed-Case: kept", "Authorization: Basic " + "abc")
    with tapped(where, FRAMINGS[framing]) as (tap, upstream):
        with socket.socket(socket.AF_UNIX) as direct:
            direct.settimeout(TIMEOUT)
            direct.connect(upstream.path)
            first = send(direct, raw)
            expected = (first.status, first.reason, end_to_end(first), first.read())
        with tap.connect() as sock:
            second = send(sock, raw)
            got = (second.status, second.reason, end_to_end(second), second.read())
        assert got == expected, "the response through the tap differs from the direct one"
        assert upstream.requests == [raw, raw], "the upstream did not get the client's bytes"
        assert body_of(tap.records()) == expected[3], "the chunks are not the response body"


def test_record_shape(where: Path) -> None:
    euro = "data: €\n\n".encode()
    pieces = [euro[:7], euro[7:]]  # splits the euro sign across two reads
    read = threading.Event()

    def reply(conn: socket.socket, _: bytes) -> None:
        conn.sendall(CHUNKED + chunk(pieces[0]))
        assert read.wait(TIMEOUT), "the first piece never reached the client"
        conn.sendall(chunk(pieces[1]) + chunk(EVENTS[0]) + chunk(b""))

    with tapped(where, reply, "--pin", "abc123") as (tap, _):
        with tap.connect() as sock:
            response = send(sock, request())
            body = response.read(len(pieces[0]))
            read.set()
            body += response.read()
        records = tap.records()
    assert body == euro + EVENTS[0], "the client got a different body"
    assert [r["seq"] for r in records] == list(range(len(records))), "seq is not 0, 1, 2, ..."
    times = [r["t_ns"] for r in records]
    assert times == sorted(times) and all(isinstance(t, int) for t in times), "t_ns not monotonic"
    assert {r["dir"] for r in records} == {"c2s", "s2c", "tap"}, "a record has an odd dir"
    start, sent, got = records[0], records[1], records[2]
    assert (start["kind"], start["pin"], start["upstream"]) == ("start", "abc123", "unix")
    assert (sent["kind"], sent["method"], sent["path"]) == ("request", "POST", "/agentic_chat")
    assert sent["body"] == BODY.decode() and ["Host", "subject"] in sent["headers"]
    assert (got["kind"], got["status"], got["reason"]) == ("response", 200, "OK")
    assert ["Content-Type", "text/event-stream"] in got["headers"] and got["dropped"] == []
    assert kinds(records)[3:] == ["chunk"] * (len(records) - 4) + ["upstream-closed"]
    assert records[-1]["clean"] is True, "a complete stream must be recorded as clean"
    assert "b64" in records[3] and "b64" in records[4], "split UTF-8 must be recorded as b64"
    assert "text" in records[-2], "a UTF-8 chunk must be recorded as text"
    assert body_of(records) == body, "the chunks joined are not the response body"


def test_credentials_dropped(where: Path) -> None:
    secrets = {name: "hush-" + name.lower() for name in ("Authorization", "X-API-Key", "Cookie")}
    secrets["Proxy-Authorization"] = "hush-proxy"
    head = b"HTTP/1.1 200 OK\r\nSet-Cookie: id=hush-set\r\nContent-Length: 2\r\n\r\nok"
    with tapped(where, says(head)) as (tap, upstream):
        with tap.connect() as sock:
            response = send(sock, request(*(f"{k}: {v}" for k, v in secrets.items())))
            assert response.getheader("Set-Cookie") == "id=hush-set", "cookie not forwarded"
            response.read()
        records = tap.records()
    for value in secrets.values():
        assert value.encode() in upstream.requests[0], "a credential was not forwarded"
    assert b"hush-" not in tap.trace.read_bytes(), "a credential value is in the trace"
    by_kind = {r["kind"]: r for r in records}
    assert by_kind["request"]["dropped"] == list(secrets)
    assert by_kind["response"]["dropped"] == ["Set-Cookie"]


def test_loopback_only(where: Path) -> None:
    with tapped(where, says()) as (tap, _):
        assert LISTENING.fullmatch(tap.first_line), "the first line does not report the port"
        with pytest.raises(ConnectionRefusedError):
            # All of 127.0.0.0/8 is loopback: a wildcard bind would accept this.
            socket.create_connection(("127.0.0.2", tap.port), timeout=TIMEOUT)
        tap.connect().close()


def test_streams_as_it_arrives(where: Path) -> None:
    seen = threading.Event()

    def reply(conn: socket.socket, _: bytes) -> None:
        conn.sendall(CHUNKED + chunk(EVENTS[0]))
        assert seen.wait(TIMEOUT), "the tap held back the first event"
        conn.sendall(chunk(EVENTS[1]) + chunk(b""))

    with tapped(where, reply) as (tap, _):
        with tap.connect() as sock:
            response = send(sock, request())
            assert response.read(len(EVENTS[0])) == EVENTS[0]
            seen.set()
            assert response.read() == EVENTS[1]


@pytest.mark.parametrize("newline", [b"\n", b"\r\n", b"\r"], ids=["lf", "crlf", "cr"])
def test_cut_after(where: Path, newline: bytes) -> None:
    stream = b": comment\n\nevent: x\ndata: 1\n\ndata: 2\n\ndata: 3\n\n".replace(b"\n", newline)
    kept = stream[: stream.index(b"data: 3")]
    # One read per small piece in the first half, then the rest (with event 3) at once.
    with tapped(where, says(CHUNKED, chunk(stream[:15]), chunk(stream[15:]), chunk(b"")),
                "--cut-after", "2") as (tap, _):
        with tap.connect() as sock:
            response = send(sock, request())
            with pytest.raises(http.client.IncompleteRead) as cut:
                response.read()
        records = tap.records()
    assert cut.value.partial == kept, "the client should get exactly the first two events"
    assert body_of(records) == kept, "the trace should hold what the client got"
    assert records[-1]["kind"] == "cut" and records[-1]["after"] == 2
    assert "upstream-closed" not in kinds(records)


def test_client_disconnect(where: Path) -> None:
    hung_up = threading.Event()

    def reply(conn: socket.socket, _: bytes) -> None:
        conn.sendall(CHUNKED + chunk(EVENTS[0]))
        if conn.recv(1) == b"":  # says nothing more: only the client leaving can end this
            hung_up.set()

    with tapped(where, reply) as (tap, _):
        with tap.connect() as sock:
            assert send(sock, request()).read(len(EVENTS[0])) == EVENTS[0]
            sock.shutdown(socket.SHUT_RDWR)
        assert hung_up.wait(TIMEOUT), "the tap did not hang up on the upstream"
        records = tap.records()
    assert kinds(records)[-1] == "client-closed" and "upstream-closed" not in kinds(records)


@pytest.mark.parametrize("how", ["refuses", "says nothing"])
def test_upstream_fails_before_response(where: Path, how: str) -> None:
    with tapped(where, says()) as (tap, upstream):
        if how == "refuses":
            Path(upstream.path).unlink()
        with tap.connect() as sock:
            response = send(sock, request())
            assert (response.status, response.read()) == (502, b"")
        records = tap.records()
    assert kinds(records) == ["start", "request", "upstream-closed", "no-response"]
    assert records[2]["clean"] is False, "nothing came back, so the end was not clean"
    gave_up = records[-1]
    assert (gave_up["dir"], gave_up["status"]) == ("tap", 502), "the 502 is the tap's own"
    assert set(gave_up) == {"seq", "t_ns", "dir", "kind", "status", "reason"}
    assert gave_up["reason"], "no reason given"


@pytest.mark.parametrize(
    "reply",
    [
        says(CHUNKED, chunk(EVENTS[0])),
        says(HEAD + b"Content-Length: 99\r\n\r\n" + EVENTS[0]),
    ],
    ids=["chunked", "content-length"],
)
def test_upstream_dies_mid_stream(where: Path, reply: Reply) -> None:
    with tapped(where, reply) as (tap, _):
        with tap.connect() as sock:
            with pytest.raises(http.client.IncompleteRead) as cut:
                send(sock, request()).read()
        records = tap.records()
    assert cut.value.partial == EVENTS[0], "the client should get what did arrive"
    assert kinds(records)[-2:] == ["chunk", "upstream-closed"]
    assert records[-1]["clean"] is False, "a broken stream must not look like a clean end"


def test_answer_before_the_whole_request_is_kept(where: Path) -> None:
    """A server may refuse a request without reading all of it. That is still its answer."""
    finished = threading.Event()

    def refuse_early(listener: socket.socket) -> None:
        conn, _ = listener.accept()
        with conn:
            conn.recv(1024)
            conn.sendall(b"HTTP/1.1 413 Too Large\r\nContent-Length: 7\r\n\r\ntoo big")
            conn.shutdown(socket.SHUT_RD)  # the tap's blocked write now fails
            finished.wait(TIMEOUT)

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(str(where / "up.sock"))
        listener.listen()
        server = threading.Thread(target=refuse_early, args=(listener,), daemon=True)
        server.start()
        tap = Tap(where)
        try:
            with tap.connect() as sock:
                response = send(sock, request(body=b"x" * 4_000_000))
                assert (response.status, response.read()) == (413, b"too big")
            records = tap.records()
        finally:
            finished.set()
            server.join(TIMEOUT)
            if tap.process.poll() is None:
                tap.process.kill()
                tap.process.wait(TIMEOUT)
    assert [r["status"] for r in records if r["kind"] == "response"] == [413]
    assert "no-response" not in [r["kind"] for r in records]


def test_cut_after_leading_bom(where: Path) -> None:
    bom = b"\xef\xbb\xbf"
    reply = says(CHUNKED, chunk(bom[:2]), chunk(bom[2:] + b"".join(EVENTS)), chunk(b""))
    with tapped(where, reply, "--cut-after", "1") as (tap, _):
        with tap.connect() as sock:
            with pytest.raises(http.client.IncompleteRead) as cut:
                send(sock, request()).read()
        records = tap.records()
    assert cut.value.partial == bom + EVENTS[0], "the BOM hid the first event from the count"
    assert records[-1]["kind"] == "cut"


def test_request_body_not_utf8(where: Path) -> None:
    raw = b"\xff\x00 not text"
    with tapped(where, says(b"HTTP/1.1 204 No Content\r\n\r\n")) as (tap, upstream):
        with tap.connect() as sock:
            send(sock, request(body=raw)).read()
        records = tap.records()
    assert upstream.requests[0].endswith(raw), "the body was not forwarded as sent"
    sent = records[1]
    assert "body" not in sent, "a body that is not UTF-8 must not be recorded as text"
    assert base64.b64decode(sent["b64"]) == raw


@pytest.mark.parametrize("length", ["abc", "-1", "+3", ""])
def test_bad_content_length(where: Path, length: str) -> None:
    head = f"POST /x HTTP/1.1\r\nHost: subject\r\nContent-Length: {length}\r\n\r\n"
    with tapped(where, says()) as (tap, upstream):
        with tap.connect() as sock:
            assert send(sock, head.encode()).status == 400, "expected 400 at once"
        records = tap.records()
    assert tap.process.stderr and tap.process.stderr.read() == b"", "the tap printed a traceback"
    assert upstream.requests == [] and kinds(records) == ["start"]


@pytest.mark.parametrize("signal_name", ["SIGTERM", "SIGINT"])
def test_signal_mid_stream_exits_zero(where: Path, signal_name: str) -> None:
    def reply(conn: socket.socket, _: bytes) -> None:
        conn.sendall(CHUNKED + chunk(EVENTS[0]))
        conn.recv(1)

    with tapped(where, reply) as (tap, _):
        with tap.connect() as sock:
            assert send(sock, request()).read(len(EVENTS[0])) == EVENTS[0]
            tap.process.send_signal(getattr(signal, signal_name))
            assert tap.process.wait(TIMEOUT) == 0
    lines = tap.trace.read_text("utf-8").splitlines()
    assert [json.loads(line)["kind"] for line in lines] == ["start", "request", "response", "chunk"]


@pytest.mark.parametrize(
    "options",
    [["--upstream", "http://example"], ["--upstream", "unix:x", "--cut-after", "0"]],
)
def test_usage_errors(where: Path, options: list[str]) -> None:
    command = [sys.executable, "-m", "tap", "--trace", str(where / "t.jsonl"), *options]
    done = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=TIMEOUT)
    assert done.returncode == 2 and b"usage" in done.stderr
