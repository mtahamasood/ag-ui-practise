"""The trace viewer: what one recorded run sent and got back (phase 1, P1-D3 and P1-D4).

A trace is JSON lines written by the tap; this file reads it, splits the response into SSE
events (`tap/sse.py`) and prints one line per event.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import os
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tap.sse import Splitter

HELP = """\
The request and the response each get one line, then every SSE event gets one:

  seq   the trace record (a chunk of the response) that completed the event
  time  milliseconds since the tap started
  type  the event's type, then its ids, then its text if it carries any

ids are renamed in order of first appearance: threads t1, runs r1, messages m1,
tool calls tc1. The `id` of an entry in messages or toolCalls gets the same name as the
messageId or toolCallId that refers to it; if no member like that does, it is numbered after
those that have one. --real-ids keeps ids as sent.

framing marks, after an event:
  [split: chunks 3-4]        the event began in chunk 3 and was complete only in chunk 4
  [2 events in this chunk]   that chunk completed two events
  ignored: ...               a comment line, or a field other than data: a consumer skips it
  not an event: ...          the stream ended before the blank line that would complete it

last line: complete, truncated (no RUN_FINISHED or RUN_ERROR), rejected (no event stream),
or no response (the subject did not answer, and the tap answered for it).

--explain <file>#<section> reads the list items under `## <section>`:
  - `TEXT_MESSAGE_CONTENT m1 #2`: the second such event (no number means #1)
  - `TEXT_MESSAGE_CONTENT m1 *`: every such event (printed once, then `(same note)`)
It fails on an event with no note, and on a note that matches no event.

exit status: 0 ok, 1 --explain mismatch, 2 usage, unreadable trace or unreadable event.
"""

ID_PREFIX = {
    "threadId": "t",
    "runId": "r",
    "parentRunId": "r",
    "messageId": "m",
    "parentMessageId": "m",
    "toolCallId": "tc",
}
SHOWN_IDS = ("threadId", "runId", "messageId", "toolCallId")
NESTED_ID = {"messages": "m", "toolCalls": "tc"}  # lists whose entries have an `id` of that kind
KEY_IDS = ("toolCallId", "messageId", "runId")  # most specific first
TERMINAL = ("RUN_FINISHED", "RUN_ERROR")
TEXT_WIDTH = 40
NOTE = re.compile(r"- `([^`]+)`:\s*(.*)")


class ShowError(Exception):
    """Input the viewer cannot read; main prints it as one `show:` line and exits 2."""


def esc(text: str) -> str:
    """Escape control characters, so text from the server cannot rewrite the terminal."""
    return "".join(
        ch.encode("unicode_escape").decode("ascii")
        if unicodedata.category(ch) in ("Cc", "Cs", "Zl", "Zp")
        else ch
        for ch in text
    )


def esc_block(text: str) -> str:
    """esc() for several lines: the newlines between them stay."""
    return "\n".join(esc(line) for line in text.split("\n"))


def pretty(value: Any) -> str:
    return esc_block(json.dumps(value, indent=2, ensure_ascii=False))


def shorten(text: str) -> str:
    return text if len(text) <= TEXT_WIDTH else text[: TEXT_WIDTH - 3] + "..."


class Ids:
    """Rename ids in order of first appearance (t1, r1, m1, tc1)."""

    def __init__(self) -> None:
        self._names: dict[tuple[str, str], str] = {}
        self._counts: Counter[str] = Counter()

    def name(self, prefix: str, real: str) -> str:
        if (prefix, real) not in self._names:
            self._counts[prefix] += 1
            self._names[prefix, real] = f"{prefix}{self._counts[prefix]}"
        return self._names[prefix, real]

    def learn(self, value: Any) -> None:
        """Name the ids held in `...Id` members. Do this for the whole trace before `rename`,
        so that an `id` inside messages or toolCalls never takes one of their numbers."""
        if isinstance(value, list):
            for item in value:
                self.learn(item)
        elif isinstance(value, dict):
            for key, item in value.items():
                if key in ID_PREFIX and isinstance(item, str):
                    self.name(ID_PREFIX[key], item)
                else:
                    self.learn(item)

    def rename(self, value: Any, id_prefix: str | None = None) -> Any:
        """A copy of a JSON value with every id renamed; `id_prefix` is the kind of `id` here."""
        if isinstance(value, list):
            return [self.rename(item, id_prefix) for item in value]
        if not isinstance(value, dict):
            return value
        out = {}
        for key, item in value.items():
            prefix = id_prefix if key == "id" else ID_PREFIX.get(key)
            if prefix and isinstance(item, str):
                out[key] = self.name(prefix, item)
            else:
                out[key] = self.rename(item, NESTED_ID.get(key))
        return out


# -- reading the trace ------------------------------------------------------------------------


@dataclass
class Trace:
    request: dict[str, Any] | None = None
    response: dict[str, Any] | None = None
    chunks: list[tuple[int, int, bytes]] = field(default_factory=list)  # seq, t_ns, bytes
    cut_after: int | None = None
    no_response: dict[str, Any] | None = None  # the tap answered because the subject did not
    broken: bool = False  # the subject's response did not end cleanly
    client_closed: bool = False


def _is_headers(value: Any) -> bool:
    return isinstance(value, list) and all(
        isinstance(pair, list) and len(pair) == 2 and all(isinstance(s, str) for s in pair)
        for pair in value
    )


def _add_record(trace: Trace, record: dict[str, Any]) -> None:
    """File one record; raise ValueError if a member it needs is missing or of the wrong type."""
    kind = record["kind"]
    if kind == "request":
        if trace.request is not None:
            raise ShowError(
                f"record seq {record['seq']} is a second request: "
                "the viewer reads one run per trace for now"
            )
        if isinstance(record.get("b64"), str):  # a body that is not UTF-8
            data = base64.b64decode(record["b64"], validate=True)
            body = data.decode("utf-8", "backslashreplace")
            record = {**record, "body": body, "binary": True}
        if not all(isinstance(record.get(k), str) for k in ("method", "path", "body")):
            raise ValueError("a request needs method, path, and body or b64")
        if not _is_headers(record.get("headers")):
            raise ValueError("headers must be [name, value] pairs")
        trace.request = record
    elif kind == "response":
        if not isinstance(record.get("status"), int) or not _is_headers(record.get("headers")):
            raise ValueError("a response needs status and headers")
        trace.response = record
    elif kind == "chunk":
        if isinstance(record.get("text"), str):
            data = record["text"].encode("utf-8", "replace")
        elif isinstance(record.get("b64"), str):
            data = base64.b64decode(record["b64"], validate=True)
        else:
            raise ValueError("a chunk needs text or b64")
        trace.chunks.append((record["seq"], record["t_ns"], data))
    elif kind == "cut":
        if not isinstance(record.get("after"), int):
            raise ValueError("a cut needs after")
        trace.cut_after = record["after"]
    elif kind == "no-response":
        if not isinstance(record.get("status"), int) or not isinstance(record.get("reason"), str):
            raise ValueError("a no-response needs status and reason")
        trace.no_response = record
    elif kind == "upstream-closed":
        trace.broken = record.get("clean") is False
    elif kind == "client-closed":
        trace.client_closed = True


def load(path: Path) -> Trace:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ShowError(f"cannot read {path}: {exc}") from exc
    trace = Trace()
    previous = "none"
    for number, line in enumerate(text.split("\n"), 1):
        if not line:
            continue
        where = f"{path}: line {number} (after seq {previous})"
        try:
            record = json.loads(line)
            if not (
                isinstance(record, dict)
                and isinstance(record.get("seq"), int)
                and isinstance(record.get("t_ns"), int)
                and isinstance(record.get("kind"), str)
            ):
                raise ValueError("a record needs seq, t_ns and kind")
            where = f"{path}: record seq {record['seq']}"
            _add_record(trace, record)
        except (ValueError, binascii.Error, RecursionError) as exc:
            raise ShowError(f"{where}: not a trace record: {exc}") from exc
        previous = str(record["seq"])
    if trace.request is None:
        raise ShowError(f"{path}: no request record (seq 1) in this trace")
    return trace


def header(record: dict[str, Any], name: str) -> str:
    for key, value in record["headers"]:
        if key.lower() == name:
            return str(value)
    return ""


def is_stream(response: dict[str, Any]) -> bool:
    media = header(response, "content-type").split(";")[0].strip().lower()
    return media == "text/event-stream"


# -- the response as lines ----------------------------------------------------------------------


@dataclass
class Event:
    seq: int
    t_ns: int
    type: str
    json: dict[str, Any]  # as sent
    key: str = ""  # what --explain matches: type, id, and #n
    marks: list[str] = field(default_factory=list)


@dataclass
class Unreadable:
    """An SSE event whose data is not a protocol event."""

    seq: int
    t_ns: int
    data: str
    problem: str
    marks: list[str] = field(default_factory=list)


@dataclass
class Raw:
    seq: int
    t_ns: int
    data: bytes


@dataclass
class Stream:
    items: list[Event | Unreadable | Raw | str]  # in order; a str is a line to print as it is
    events: list[Event]


def parse_event(data: str) -> dict[str, Any]:
    """The event in one `data` value; raise ValueError saying why it is not one."""
    try:
        value = json.loads(data)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"data is not JSON: {exc}") from exc
    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
        raise ValueError("data is not an object with a type")
    return value


def read_stream(trace: Trace, ids: Ids) -> Stream:
    splitter = Splitter()
    stream = Stream([], [])
    occurrences: Counter[str] = Counter()
    for seq, t_ns, data in trace.chunks:
        stream.items.append(Raw(seq, t_ns, data))
        completed: list[Event | Unreadable] = []
        for block in splitter.feed(data, seq):
            stream.items.extend(ignored_line(line) for line in block.ignored)
            if block.data is None:
                continue
            item: Event | Unreadable
            try:
                value = parse_event(block.data)
            except ValueError as exc:
                item = Unreadable(seq, t_ns, block.data, str(exc))
            else:
                ids.learn(value)
                key = event_key(ids, value)
                occurrences[key] += 1
                item = Event(seq, t_ns, value["type"], value, f"{key} #{occurrences[key]}")
                stream.events.append(item)
            if block.first_chunk != block.last_chunk:
                item.marks.append(f"[split: chunks {block.first_chunk}-{block.last_chunk}]")
            completed.append(item)
            stream.items.append(item)
        if len(completed) > 1:
            for item in completed:
                item.marks.append(f"[{len(completed)} events in this chunk]")
    leftover = splitter.finish()
    stream.items.extend(ignored_line(line) for line in leftover.ignored)
    if leftover.unfinished:
        shown = shorten(esc(leftover.unfinished))
        stream.items.append(f"      not an event: the stream ended before a blank line: {shown}")
    return stream


def ignored_line(line: str) -> str:
    what = "a comment line" if line.startswith(":") else "a field other than data"
    return f'      ignored: "{shorten(esc(line))}" ({what})'


def event_key(ids: Ids, value: dict[str, Any]) -> str:
    for name in KEY_IDS:
        if isinstance(value.get(name), str):
            return f"{value['type']} {ids.name(ID_PREFIX[name], value[name])}"
    return str(value["type"])


# -- printing -----------------------------------------------------------------------------------


def parse_body(request: dict[str, Any]) -> dict[str, Any] | None:
    if request.get("binary"):
        return None
    try:
        body = json.loads(request["body"])
    except (ValueError, RecursionError):
        return None
    return body if isinstance(body, dict) else None


def request_body(request: dict[str, Any], ids: Ids, real: bool) -> tuple[str, str]:
    """The summary of the request body, and the whole body to print under --full."""
    body = parse_body(request)
    if body is None:
        problem = "not UTF-8" if request.get("binary") else "not a JSON object"
        return f"(body is {problem})", esc_block(request["body"])
    named = ids.rename(body)
    shown = body if real else named
    parts = [f"{k}={esc(shown[k])}" for k in ("threadId", "runId") if isinstance(shown.get(k), str)]
    if isinstance(body.get("messages"), list):
        count = len(body["messages"])
        parts.append(f"messages={count}")
    return " ".join(parts), pretty(shown)


def messages_text(messages: list[Any]) -> str:
    roles = [m.get("role") if isinstance(m, dict) else None for m in messages]
    named = ", ".join(role if isinstance(role, str) else "?" for role in roles)
    count = f"{len(messages)} message" + ("" if len(messages) == 1 else "s")
    return shorten(f"{count}: {named}" if named else count)


def event_line(event: Event, shown: dict[str, Any], width: int) -> str:
    """One event's line; `shown` is its JSON with the ids as they are to be printed."""
    ids = " ".join(esc(shown[k]) for k in SHOWN_IDS if isinstance(shown.get(k), str))
    text = ""
    for name in ("delta", "message", "content"):
        if isinstance(shown.get(name), str):
            text = shorten(json.dumps(shown[name], ensure_ascii=False))
            break
    if event.type == "MESSAGES_SNAPSHOT" and isinstance(shown.get("messages"), list):
        text = messages_text(shown["messages"])
    parts = [f"{event.seq:>5}  {event.t_ns / 1e6:8.1f}  {esc(event.type):<{width}}  {ids:<8}"]
    parts += [esc(text), *event.marks]
    return "  ".join(p for p in parts if p).rstrip()


def unreadable_line(item: Unreadable) -> str:
    start = f"{item.seq:>5}  {item.t_ns / 1e6:8.1f}  unreadable event: {esc(item.problem)}"
    return "  ".join([start, shorten(esc(item.data)), *item.marks])


def ordinal(number: int) -> str:
    teen = number % 100 in (11, 12, 13)
    suffix = "th" if teen else {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def connection_lines(trace: Trace) -> list[str]:
    """What the tap saw happen to the connections."""
    out = []
    if trace.cut_after is not None:
        after = trace.cut_after
        out.append(f"the tap cut the stream after the {ordinal(after)} event (--cut-after {after})")
    if trace.broken and trace.no_response is None:  # with no response there is nothing to break
        out.append("the connection broke: the subject's response did not end cleanly")
    if trace.client_closed:
        out.append("the client closed the connection before the response ended")
    return out


def raw_line(chunk: Raw) -> str:
    text = chunk.data.decode("utf-8", "backslashreplace")
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    return f"{chunk.seq:>5}  {chunk.t_ns / 1e6:8.1f}  chunk  {esc(text)}"


def summary(trace: Trace, events: list[Event]) -> str:
    if trace.no_response is not None:
        status = trace.no_response["status"]
        return f"no response (the subject did not answer; the tap sent HTTP {status})"
    if trace.response is not None and not is_stream(trace.response):
        return f"rejected (HTTP {trace.response['status']}, no event stream)"
    last = None
    for event in events:
        if event.type == "RUN_STARTED" or event.type in TERMINAL:
            last = event.type
    if last == "RUN_FINISHED":
        return "complete"
    if last == "RUN_ERROR":
        return "complete (the run ended in RUN_ERROR)"
    return "truncated (stream ended without RUN_FINISHED or RUN_ERROR)"


def render(
    trace: Trace, full: bool, raw: bool, real: bool, notes: Notes | None
) -> tuple[list[str], list[int]]:
    """The lines to print, and the seq of each event that could not be read."""
    assert trace.request is not None  # load() checked it
    ids = Ids()
    request = trace.request
    # Read everything before naming anything for printing: see Ids.learn.
    ids.learn(parse_body(request))
    streamed = trace.response is not None and is_stream(trace.response)
    stream = read_stream(trace, ids) if streamed or trace.response is None else Stream([], [])
    described, body = request_body(request, ids, real)
    out = [f"request:  {esc(request['method'])} {esc(request['path'])}  {described}".rstrip()]
    if full:
        out += [f"  {esc(name)}: {esc(value)}" for name, value in request["headers"]]
        out.append(body)

    response = trace.response
    unreadable = []
    if trace.no_response is not None:
        out.append(f"no response from the subject ({esc(trace.no_response['reason'])})")
    elif response is None:
        out.append("response: none recorded")
    else:
        media = header(response, "content-type") or "(no content type)"
        out.append(f"response: HTTP {response['status']} {esc(media)}")
        if full:
            out += [f"  {esc(name)}: {esc(value)}" for name, value in response["headers"]]

    if response is not None and not is_stream(response):
        if raw:
            out += [raw_line(Raw(*chunk)) for chunk in trace.chunks]
        data = b"".join(chunk[2] for chunk in trace.chunks)
        out.append(f"body:     {esc_block(data.decode('utf-8', 'replace'))}")
        if notes is not None:
            out += notes.take(f"HTTP {response['status']} #1")
    else:
        width = max([len(esc(e.type)) for e in stream.events], default=5)
        if stream.events:
            out += ["", f"{'seq':>5}  {'ms':>8}  {'type':<{width}}  ids"]
        for item in stream.items:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, Raw):
                if raw:
                    out.append(raw_line(item))
            elif isinstance(item, Unreadable):
                unreadable.append(item.seq)
                out.append(unreadable_line(item))
                if full:
                    out.append(esc_block(item.data))
            else:
                shown = item.json if real else ids.rename(item.json)
                out.append(event_line(item, shown, width))
                if full:
                    out.append(pretty(shown))
                if notes is not None:
                    out += notes.take(item.key)
    out += connection_lines(trace)
    out += ["", summary(trace, stream.events)]
    return out, unreadable


# -- --explain ----------------------------------------------------------------------------------


class Notes:
    """The notes of one walkthrough section, matched to events by key, never by position."""

    def __init__(self, notes: dict[str, str]) -> None:
        self._notes = notes  # "TYPE id #n" or "TYPE id *" -> text
        self._used: set[str] = set()
        self.problems: list[str] = []

    def take(self, key: str) -> list[str]:
        """The notes for one event (`key` ends in its #n), recording any mismatch."""
        every = key.rsplit(" #", 1)[0] + " *"
        found = [k for k in (key, every) if k in self._notes]
        lines = [
            "(same note)" if k == every and k in self._used else esc(self._notes[k]) for k in found
        ]
        self._used.update(found)
        if not found:
            self.problems.append(f"no note for `{key.removesuffix(' #1')}`")
            return ["         (no note)"]
        return [f"         {line}" for line in lines]

    def unmatched(self) -> list[str]:
        return [
            f"the note `{key.removesuffix(' #1')}` matches no event"
            for key in self._notes
            if key not in self._used
        ]


def read_notes(target: str) -> Notes:
    """Read the list items under `## <section>` of `<file>#<section>`."""
    name, _, section = target.partition("#")
    if not section:
        raise ShowError(f"--explain needs <file>#<section>, got {target}")
    try:
        text = Path(name).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ShowError(f"cannot read {name}: {exc}") from exc

    notes: dict[str, str] = {}
    sections: list[str] = []
    current: str | None = None  # the key whose text may continue on the next line
    inside = fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            current = None
        elif fenced:
            continue
        elif line.startswith(("# ", "## ")):
            sections += [line[3:].strip()] if line.startswith("## ") else []
            inside = line.startswith("## ") and line[3:].strip() == section
            current = None
        elif inside and (item := NOTE.fullmatch(line.rstrip())):
            current = item[1].strip()
            if not current.endswith(" *") and not re.search(r" #\d+$", current):
                current += " #1"
            if current in notes:
                raise ShowError(f"{name}: two notes for `{item[1]}` under ## {section}")
            notes[current] = item[2]
        elif current is not None and line.startswith(" ") and line.strip():
            notes[current] = f"{notes[current]} {line.strip()}".strip()
        else:
            current = None
    if section not in sections:
        raise ShowError(f"{name} has no section `## {section}`; sections: {', '.join(sections)}")
    return Notes(notes)


# -- command line -------------------------------------------------------------------------------


def arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python3 -m tap.show",
        description="Read a recorded run: the request, then one line per event.",
        epilog=HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("trace", type=Path, help="the trace.jsonl that scripts/record.sh printed")
    parser.add_argument("--full", action="store_true", help="also print headers and JSON")
    parser.add_argument("--raw", action="store_true", help="also print each chunk, \\n visible")
    parser.add_argument("--real-ids", action="store_true", help="do not rename ids")
    parser.add_argument("--explain", metavar="FILE#SECTION", help="print a note under each event")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    try:
        args = arguments(argv)
    except SystemExit as exc:  # argparse has printed the help or the usage error
        return int(exc.code or 0)
    try:
        notes = None if args.explain is None else read_notes(args.explain)
        lines, unreadable = render(load(args.trace), args.full, args.raw, args.real_ids, notes)
        # A lone surrogate in a JSON string cannot be encoded: show it escaped, do not crash.
        text = "\n".join(lines).encode("utf-8", "backslashreplace").decode("utf-8")
        print(text)
        problems = [] if notes is None else notes.problems + notes.unmatched()
        for problem in problems:
            print(f"explain: {problem}")
        sys.stdout.flush()
        if unreadable:
            count = f"{len(unreadable)} event" + ("" if len(unreadable) == 1 else "s")
            where = ", ".join(str(seq) for seq in unreadable)
            raise ShowError(f"{count} could not be read (seq {where})")
        return 1 if problems else 0
    except ShowError as exc:
        print(f"show: {esc(str(exc))}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        # The reader went away: send the exit-time flush somewhere quiet.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
