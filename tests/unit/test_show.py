"""The trace viewer and its SSE splitter: checks C6, C8 and the unit half of C9."""

import base64
import json
from pathlib import Path
from typing import Any

import pytest

from tap import show
from tap.sse import Splitter

Record = dict[str, Any]


def event(type_: str, **fields: Any) -> bytes:
    return f"data: {json.dumps({'type': type_, **fields})}\n\n".encode()


def chunk(data: bytes) -> Record:
    try:
        return {"dir": "s2c", "kind": "chunk", "text": data.decode()}
    except UnicodeDecodeError:
        return {"dir": "s2c", "kind": "chunk", "b64": base64.b64encode(data).decode()}


def write_trace(
    tmp_path: Path,
    *chunks: bytes,
    status: int = 200,
    content_type: str = "text/event-stream; charset=utf-8",
    body: Record | None = None,
    head: Record | None = None,
    tail: tuple[Record, ...] = ({"dir": "tap", "kind": "upstream-closed"},),
) -> Path:
    """A trace of one POST: start (seq 0), request (1), response (2), the chunks from seq 3.

    `head` replaces the response record, and `tail` the records after the last chunk.
    """
    request = body if body is not None else {"threadId": "T-9", "runId": "R-9", "messages": []}
    records: list[Record] = [
        {"dir": "tap", "kind": "start", "pin": None, "upstream": "unix"},
        {
            "dir": "c2s",
            "kind": "request",
            "method": "POST",
            "path": "/agentic_chat",
            "headers": [["content-type", "application/json"]],
            "dropped": [],
            "body": json.dumps(request),
        },
        head
        or {
            "dir": "s2c",
            "kind": "response",
            "status": status,
            "reason": "",
            "headers": [["Content-Type", content_type]],
            "dropped": [],
        },
        *(chunk(c) for c in chunks),
        *tail,
    ]
    path = tmp_path / "trace.jsonl"
    path.write_text(
        "".join(
            json.dumps({"seq": n, "t_ns": n * 1_000_000, **rec}) + "\n"
            for n, rec in enumerate(records)
        ),
        encoding="utf-8",
    )
    return path


def view(capsys: pytest.CaptureFixture[str], *argv: str | Path) -> tuple[int, str, str]:
    code = show.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def rows(out: str, type_: str) -> list[str]:
    return [line for line in out.splitlines() if type_ in line.split()]


def split(*chunks: bytes) -> tuple[list[str], list[str], str]:
    """Feed the chunks; return each event's data, the ignored lines and the unfinished text."""
    splitter = Splitter()
    blocks = [b for n, c in enumerate(chunks) for b in splitter.feed(c, n)]
    last = splitter.finish()
    ignored = [line for b in blocks for line in b.ignored] + list(last.ignored)
    return [b.data for b in blocks if b.data is not None], ignored, last.unfinished


def test_sse_framing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # The splitter alone: the three line endings, multi-line data, one optional space.
    for end in (b"\n", b"\r\n", b"\r"):
        wire = end.join([b"data: a", b"data:  b", b"data", b"", b"data:c", b"", b""])
        assert split(wire)[0] == ["a\n b\n", "c"], f"line ending {end!r}"
        one_byte_reads = [wire[i : i + 1] for i in range(len(wire))]
        assert split(*one_byte_reads)[0] == ["a\n b\n", "c"], f"byte by byte, {end!r}"
    assert split(b"\xef\xbb\xbfdata: a\n\n")[0] == ["a"], "a leading byte order mark is dropped"
    data, ignored, unfinished = split(b": ping\n\nevent: x\nid: 1\nretry: 5\ndata: a\n\n")
    assert (data, ignored, unfinished) == (["a"], [": ping", "event: x", "id: 1", "retry: 5"], "")
    assert split(b"data: a\n\ndata: b\n") == (["a"], [], "data: b"), "no blank line: not an event"
    assert split(b"data: a") == ([], [], "data: a"), "no line end: not an event"
    accent = "data: é\n\n".encode()
    assert split(accent[:7], accent[7:])[0] == ["é"], "bytes are joined before decoding"

    # The viewer: one line per event, and the framing marks.
    start = event("RUN_STARTED", threadId="T-9", runId="R-9")
    text = 'data: {"type":"TEXT_MESSAGE_CONTENT","messageId":"M","delta":"é"}\n\n'.encode()
    cut = text.index(b"\xc3") + 1
    finish = event("RUN_FINISHED", threadId="T-9", runId="R-9")
    path = write_trace(
        tmp_path,
        b": keep-alive\n\n" + start + text[:cut],  # seq 3
        text[cut:],  # seq 4
        b"event: x\nid: 7\n" + finish + b"data: {half",  # seq 5
    )
    code, out, err = view(capsys, path)
    assert (code, err) == (0, "")
    [started] = rows(out, "RUN_STARTED")
    [content] = rows(out, "TEXT_MESSAGE_CONTENT")
    [finished] = rows(out, "RUN_FINISHED")
    assert started.split()[0] == "3" and content.split()[0] == "4" and finished.split()[0] == "5"
    assert '"é"' in content and "[split: chunks 3-4]" in content
    assert "in this chunk" not in out, "each chunk completed one event"
    for ignored_line in (": keep-alive", "event: x", "id: 7"):
        [line] = [s for s in out.splitlines() if ignored_line in s]
        assert "ignored" in line
    assert "not an event" in out and "{half" in out
    assert out.splitlines()[-1] == "complete"

    code, out, _ = view(capsys, write_trace(tmp_path, start + finish))
    assert code == 0
    assert all("[2 events in this chunk]" in row for row in rows(out, "t1"))
    assert "split" not in out

    code, out, _ = view(capsys, write_trace(tmp_path, start, finish), "--raw")
    assert code == 0
    raw = [s for s in out.splitlines() if "\\n\\n" in s]
    assert len(raw) == 2 and "RUN_STARTED" in raw[0] and "RUN_FINISHED" in raw[1]

    code, out, _ = view(capsys, write_trace(tmp_path, start))
    assert out.splitlines()[-1] == "truncated (stream ended without RUN_FINISHED or RUN_ERROR)"


def test_id_normalisation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_trace(
        tmp_path,
        event("RUN_STARTED", threadId="thread-aaa", runId="run-bbb"),
        event("TEXT_MESSAGE_START", messageId="msg-zzz"),
        event("TOOL_CALL_START", toolCallId="call-yyy", parentMessageId="msg-zzz"),
        event("TEXT_MESSAGE_START", messageId="msg-aaa"),
        event("TOOL_CALL_RESULT", messageId="msg-ccc", toolCallId="call-yyy"),
        event("RUN_FINISHED", threadId="thread-aaa", runId="run-bbb"),
        body={"threadId": "thread-aaa", "runId": "run-bbb", "messages": []},
    )
    real = ("thread-aaa", "run-bbb", "msg-zzz", "msg-aaa", "msg-ccc", "call-yyy")

    code, out, _ = view(capsys, path, "--full")
    assert code == 0
    assert not [name for name in real if name in out], "every id is replaced, also in --full"
    lines = [s.split() for s in out.splitlines() if s.split()[:1] and s.split()[0].isdigit()]
    ids = [(words[2], words[3:]) for words in lines]
    assert ids == [
        ("RUN_STARTED", ["t1", "r1"]),
        ("TEXT_MESSAGE_START", ["m1"]),
        ("TOOL_CALL_START", ["tc1"]),
        ("TEXT_MESSAGE_START", ["m2"]),
        ("TOOL_CALL_RESULT", ["m3", "tc1"]),
        ("RUN_FINISHED", ["t1", "r1"]),
    ]
    assert '"parentMessageId": "m1"' in out

    code, out, _ = view(capsys, path, "--real-ids", "--full")
    assert code == 0
    assert all(name in out for name in real)
    assert " t1 " not in out and " m1" not in out


WALKTHROUGH = """# Walkthrough

## other

- `CUSTOM`: not this section

## hello

Some prose, and a list that is not a note:

- plain item

- `RUN_STARTED r1`: the run opens
- `TEXT_MESSAGE_CONTENT m1 *`: a piece of the text
- `TEXT_MESSAGE_CONTENT m1 #2`: the second piece,
  which continues on this line
- `RUN_FINISHED r1`: the run closes

## rejected

- `HTTP 422`: refused before any stream
"""


def test_explain_strict(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    started = event("RUN_STARTED", threadId="T-9", runId="R-9")
    piece = event("TEXT_MESSAGE_CONTENT", messageId="M", delta="x")
    finished = event("RUN_FINISHED", threadId="T-9", runId="R-9")
    notes = tmp_path / "walk.md"
    notes.write_text(WALKTHROUGH, encoding="utf-8")
    good = write_trace(tmp_path, started, piece, piece, piece, finished)

    for flags in ([], ["--real-ids"]):
        code, out, err = view(capsys, good, "--explain", f"{notes}#hello", *flags)
        assert (code, err) == (0, ""), out
    assert out.count("a piece of the text") == 1, "a * note is printed in full once"
    assert out.count("(same note)") == 2, "and every later event it covers says so"
    assert out.index("a piece of the text") < out.index("(same note)")
    assert out.count("the second piece, which continues on this line") == 1
    assert out.index("RUN_STARTED") < out.index("the run opens") < out.index("a piece")
    assert "not this section" not in out

    # An event with no note.
    extra = write_trace(tmp_path, started, piece, piece, event("CUSTOM", name="n"), finished)
    code, out, _ = view(capsys, extra, "--explain", f"{notes}#hello")
    assert code == 1 and "no note for `CUSTOM`" in out

    # A note with no event: #2 has nothing to match.
    short = write_trace(tmp_path, started, piece, finished)
    code, out, _ = view(capsys, short, "--explain", f"{notes}#hello")
    assert code == 1 and "`TEXT_MESSAGE_CONTENT m1 #2` matches no event" in out

    # A key with neither a number nor * covers the first occurrence only.
    twice = write_trace(tmp_path, started, piece, piece, finished, finished)
    code, out, _ = view(capsys, twice, "--explain", f"{notes}#hello")
    assert code == 1 and "no note for `RUN_FINISHED r1 #2`" in out

    # A rejected request has the one key HTTP <status>.
    rejected = write_trace(
        tmp_path, b'{"detail":"no"}', status=422, content_type="application/json"
    )
    code, out, _ = view(capsys, rejected, "--explain", f"{notes}#rejected")
    assert code == 0 and "refused before any stream" in out
    code, out, _ = view(capsys, rejected, "--explain", f"{notes}#hello")
    assert code == 1 and "no note for `HTTP 422`" in out

    for target in (f"{notes}#nowhere", str(notes), f"{tmp_path / 'gone.md'}#hello"):
        code, _, err = view(capsys, good, "--explain", target)
        assert code == 2 and err.startswith("show: ") and err.count("\n") == 1, target


def test_rejection_and_run_error_are_readable(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rejected = write_trace(
        tmp_path,
        b'{"detail":"runId ',
        b'missing"}',
        status=422,
        content_type="application/json",
        body={"threadId": "T"},
    )
    code, out, _ = view(capsys, rejected)
    assert code == 0 and "HTTP 422" in out and '{"detail":"runId missing"}' in out
    assert out.splitlines()[-1] == "rejected (HTTP 422, no event stream)"

    failed = write_trace(
        tmp_path,
        event("RUN_STARTED", threadId="T", runId="R"),
        event("RUN_ERROR", message="boom\x1b[2J " + "long " * 40),
    )
    code, out, _ = view(capsys, failed)
    assert code == 0 and out.splitlines()[-1] == "complete (the run ended in RUN_ERROR)"
    [row] = rows(out, "RUN_ERROR")
    assert "boom\\u001b[2J" in row and "\x1b" not in out and "..." in row and len(row) < 120


def test_unreadable_trace_is_one_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for bad in (b"data: {nope\n\n", b"data: [1]\n\n", b"data:\n\n"):
        code, _, err = view(capsys, write_trace(tmp_path, bad))
        assert code == 2 and err.startswith("show: ") and "seq 3" in err, bad
        assert err.count("\n") == 1
    path = tmp_path / "broken.jsonl"
    start = '{"seq": 0, "t_ns": 0, "dir": "tap", "kind": "start"}\n'
    for line in ("{torn", "[1]", '{"seq": 1, "t_ns": 1, "dir": "s2c", "kind": "chunk"}'):
        path.write_text(start + line + "\n", encoding="utf-8")
        code, _, err = view(capsys, path)
        assert code == 2 and err.startswith("show: ") and "seq" in err, line
        assert err.count("\n") == 1
    code, _, err = view(capsys, tmp_path / "gone.jsonl")
    assert code == 2 and err.startswith("show: ")


STARTED = event("RUN_STARTED", threadId="T-9", runId="R-9")
FINISHED = event("RUN_FINISHED", threadId="T-9", runId="R-9")
TRUNCATED = "truncated (stream ended without RUN_FINISHED or RUN_ERROR)"


def test_second_request_is_refused(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    again: Record = {
        "dir": "c2s",
        "kind": "request",
        "method": "POST",
        "path": "/agentic_chat",
        "headers": [],
        "body": "{}",
    }
    code, out, err = view(capsys, write_trace(tmp_path, STARTED, FINISHED, tail=(again,)))
    assert (code, out) == (2, ""), "no verdict at all"
    assert err.startswith("show: ") and err.count("\n") == 1
    assert "one run per trace" in err


def test_no_response_from_the_subject(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    head: Record = {"dir": "tap", "kind": "no-response", "status": 502, "reason": "it\x1b hung up"}
    code, out, err = view(capsys, write_trace(tmp_path, head=head, tail=()))
    assert (code, err) == (0, "")
    assert "no response from the subject (it\\x1b hung up)" in out
    assert out.splitlines()[-1] == (
        "no response (the subject did not answer; the tap sent HTTP 502)"
    )
    assert "rejected" not in out


def test_broken_and_closed_connections(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for record, words in (
        ({"kind": "upstream-closed", "clean": False}, "the connection broke"),
        ({"kind": "upstream-closed", "clean": True}, None),
        ({"kind": "upstream-closed"}, None),
        ({"kind": "client-closed"}, "the client closed the connection"),
    ):
        path = write_trace(tmp_path, STARTED, tail=({"dir": "tap", **record},))
        code, out, _ = view(capsys, path)
        assert code == 0 and out.splitlines()[-1] == TRUNCATED, record
        if words:
            assert words in out, record
        else:
            assert "broke" not in out and "closed" not in out, record


def test_bad_event_keeps_the_rest(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_trace(tmp_path, STARTED, b"data: {nope\n\n", FINISHED)
    for flags in ([], ["--raw"], ["--full"]):
        code, out, err = view(capsys, path, *flags)
        assert code == 2, flags
        assert err == "show: 1 event could not be read (seq 4)\n"
        assert rows(out, "RUN_STARTED") and rows(out, "RUN_FINISHED")
        [bad] = [line for line in out.splitlines() if "unreadable event" in line]
        assert bad.split()[0] == "4" and "not JSON" in bad and "{nope" in bad
        assert out.splitlines()[-1] == "complete"


def test_finished_run_then_unfinished_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = view(capsys, write_trace(tmp_path, STARTED, FINISHED, STARTED))
    assert code == 0 and out.splitlines()[-1] == TRUNCATED


def test_cut_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    for after, ordinal in ((1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th")):
        path = write_trace(tmp_path, STARTED, tail=({"dir": "tap", "kind": "cut", "after": after},))
        code, out, _ = view(capsys, path)
        assert code == 0
        assert f"the tap cut the stream after the {ordinal} event (--cut-after {after})" in out


def test_snapshot_messages_and_nested_ids(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    user = {"id": "msg-user", "role": "user", "content": "hi"}
    call = {"id": "call-abc", "type": "function", "function": {"name": "f", "arguments": "{}"}}
    messages = [
        user,
        {"id": "msg-asks", "role": "assistant", "toolCalls": [call]},
        {"id": "msg-result", "role": "tool", "toolCallId": "call-abc", "content": "ok"},
    ]
    body = {"threadId": "T-9", "runId": "R-9", "messages": [user]}
    snapshot = event("MESSAGES_SNAPSHOT", messages=messages)
    path = write_trace(tmp_path, STARTED, snapshot, FINISHED, body=body)

    code, out, _ = view(capsys, path, "--full")
    assert code == 0
    [row] = [s for s in rows(out, "MESSAGES_SNAPSHOT") if s.split()[0] == "4"]
    assert row.endswith("3 messages: user, assistant, tool")
    assert not [real for real in ("msg-user", "msg-asks", "msg-result", "call-abc") if real in out]
    assert '"id": "tc1"' in out and '"toolCallId": "tc1"' in out
    assert out.count('"id": "m1"') == 2, "the user message has one name, in request and snapshot"

    # A nested id never takes the number of a message that events name.
    text = event("TEXT_MESSAGE_START", messageId="msg-reply")
    code, out, _ = view(capsys, write_trace(tmp_path, STARTED, text, body=body), "--full")
    [row] = rows(out, "TEXT_MESSAGE_START")
    assert row.split()[-1] == "m1" and '"id": "m2"' in out


def test_unanswered_request_is_not_a_broken_connection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The order the tap writes when the subject does not answer.
    closed: Record = {"dir": "tap", "kind": "upstream-closed", "clean": False}
    none: Record = {"dir": "tap", "kind": "no-response", "status": 502, "reason": "OSError"}
    code, out, err = view(capsys, write_trace(tmp_path, head=closed, tail=(none,)))
    assert (code, err) == (0, "")
    assert "no response from the subject (OSError)" in out
    assert "broke" not in out and "rejected" not in out
    assert out.splitlines()[-1].startswith("no response (")


def test_request_body_that_is_not_utf8(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = write_trace(tmp_path, STARTED, FINISHED)
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    del records[1]["body"]
    records[1]["b64"] = base64.b64encode(b'{"a":"\xff\x1b"}').decode()
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    for flags in ([], ["--full"]):
        code, out, err = view(capsys, path, *flags)
        assert (code, err) == (0, ""), flags
        assert "request:  POST /agentic_chat  (body is not UTF-8)" in out
        assert "\x1b" not in out and out.splitlines()[-1] == "complete"
    assert "\\xff\\x1b" in out, "--full shows the bytes, escaped"
