"""Server-Sent Events: turn the response body's bytes back into events.

The network hands the body over in chunks of any size, so an event can arrive in several chunks
and one chunk can hold several events. `Splitter` keeps what is unfinished between chunks.

The rules, from AG-UI's HTTP + SSE binding (`vendor/ag-ui/docs/spec/1.0/basic/transports/`):

- One event is one JSON object in the `data` field:
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:23` "Each SSE event's `data` payload"
- Producers end lines with LF. A consumer may also accept CR and CRLF, and this one does:
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:26` "A producer MUST frame the stream with LF"
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:28` "a consumer MAY additionally accept"
- Every other field, and every comment line, is skipped:
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:30` "A consumer MUST ignore SSE fields"
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:31` "MUST tolerate SSE comment lines"

The details of lines and fields are the SSE standard's, which the binding links to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

LINE_END = re.compile(rb"\r\n|\r|\n")
BYTE_ORDER_MARK = b"\xef\xbb\xbf"


@dataclass(frozen=True)
class Block:
    """The lines up to one blank line. It is an event only if it had a `data` line."""

    data: str | None  # the `data` lines joined with a newline; None if there was none
    ignored: tuple[str, ...]  # comment lines and other fields, as received
    first_chunk: int  # the chunk where the first `data` line began
    last_chunk: int  # the chunk that held the blank line


@dataclass(frozen=True)
class Leftover:
    """What the stream's end cut off: never an event."""

    ignored: tuple[str, ...]
    unfinished: str  # `data` lines and any half line still waiting for a blank line


class Splitter:
    def __init__(self) -> None:
        self._line = bytearray()  # the line being received, without its end
        self._line_chunk = 0  # the chunk where that line began
        self._after_cr = False  # the last chunk ended in CR, so a first LF belongs to it
        self._at_start = True
        self._data: list[str] = []
        self._ignored: list[str] = []
        self._first_chunk = 0

    def feed(self, chunk: bytes, number: int) -> list[Block]:
        """Take one chunk (`number` names it) and return the blocks it completed."""
        if not chunk:
            return []
        # Rule: CRLF is one line end, even when the two bytes arrive in different chunks.
        if self._after_cr and chunk.startswith(b"\n"):
            chunk = chunk[1:]
        self._after_cr = chunk.endswith(b"\r")

        blocks = []
        start = 0
        for end in LINE_END.finditer(chunk):
            self._add(chunk[start : end.start()], number)
            start = end.end()
            block = self._end_line(number)
            if block is not None:
                blocks.append(block)
        self._add(chunk[start:], number)
        return blocks

    def finish(self) -> Leftover:
        """The stream has ended. Rule: a block with no blank line after it is not dispatched."""
        half = self._line.decode("utf-8", "replace")
        unfinished = [f"data: {value}" for value in self._data] + ([half] if half else [])
        return Leftover(tuple(self._ignored), "\n".join(unfinished))

    def _add(self, part: bytes, number: int) -> None:
        if part and not self._line:
            self._line_chunk = number
        self._line += part

    def _end_line(self, number: int) -> Block | None:
        raw = bytes(self._line)
        self._line.clear()
        # Rule: one byte order mark at the very start of the stream is dropped.
        if self._at_start:
            raw = raw.removeprefix(BYTE_ORDER_MARK)
            self._at_start = False

        # Rule: a blank line ends the block.
        if not raw:
            return self._end_block(number)

        # Rule: bytes are decoded as UTF-8, only once the whole line is here.
        line = raw.decode("utf-8", "replace")

        # Rule: `name: value`, with one space after the colon dropped; no colon means no value.
        # A line that starts with a colon has an empty name: it is a comment.
        name, _, value = line.partition(":")
        if name == "data":
            if not self._data:
                self._first_chunk = self._line_chunk
            self._data.append(value.removeprefix(" "))
        else:
            self._ignored.append(line)
        return None

    def _end_block(self, number: int) -> Block | None:
        if not self._data and not self._ignored:
            return None
        # Rule: several `data` lines are one value, joined with a newline.
        data = "\n".join(self._data) if self._data else None
        first = self._first_chunk if self._data else number
        block = Block(data, tuple(self._ignored), first, number)
        self._data, self._ignored = [], []
        return block
