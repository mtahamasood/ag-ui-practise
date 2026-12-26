"""G4: every lesson has its sections in order, and its runnable blocks run and print what they say.

A runnable block is a ```console block preceded by `<!-- run -->`; an expected block is a
```text block preceded by `<!-- expect -->` right after it (specs/tech-stack.md, Conventions).
A run or expect marker outside fenced and inline code that is not part of such a block is a
finding, so a block written another way is never skipped. Blocks run from the repo root. Zero
lessons passes unless --min-lessons asks for more.

Usage: python3 tools/check_lessons.py [--min-lessons N] [repo-root]
"""

from __future__ import annotations

import argparse
import os
import re
import signal
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

SECTIONS = (
    "Goal",
    "Predict",
    "Run",
    "Read the trace",
    "Read the source",
    "Experiments",
    "Your turn",
    "Check yourself",
    "Answers",
)
BLOCK = re.compile(
    r"(?P<run_marker><!-- run -->)[ \t]*\n```console\n(?P<cmd>.*?)\n```"
    r"(?:[ \t]*\n+(?P<expect_marker><!-- expect -->)[ \t]*\n```text\n(?P<expect>.*?)\n```)?",
    re.DOTALL,
)
OPEN_FENCE = re.compile(r"^(`{3,}(?=[^`]*$)|~{3,})")
MARKER = re.compile(r"<!--\s*(?:run|expect)[^>]*-->", re.IGNORECASE)
CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+\1")
TIMEOUT_S = 120


def _normalize(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().split("\n"))


def _script(block: str) -> str:
    lines = block.split("\n")
    return "\n".join(line[2:] if line.startswith("$ ") else line for line in lines)


def _prose(text: str) -> Iterator[tuple[int, str]]:
    """(offset, line) for each line outside fenced code (CommonMark): three or more backticks or
    tildes open a fence; only a line of the same character, at least as long, with nothing after
    it but spaces or tabs, closes it. A fence never closed runs to the end of the text."""
    offset = 0
    fence: str | None = None
    for line in text.split("\n"):
        if fence is None:
            m = OPEN_FENCE.match(line)
            if m:
                fence = m.group(1)
            else:
                yield offset, line
        else:
            body = line.rstrip(" \t")
            if len(body) >= len(fence) and body == fence[0] * len(body):
                fence = None
        offset += len(line) + 1


def check_markers(label: str, text: str) -> list[str]:
    """Every run or expect marker in the prose must belong to a block that BLOCK matches."""
    used = {
        m.start(group)
        for m in BLOCK.finditer(text)
        for group in ("run_marker", "expect_marker")
    }
    errors: list[str] = []
    for offset, line in _prose(text):
        # Blank out inline code, keeping the offsets: a marker shown as code is not a marker.
        visible = CODE_SPAN.sub(lambda m: " " * len(m.group()), line)
        for marker in MARKER.finditer(visible):
            at = offset + marker.start()
            if at not in used:
                number = text.count("\n", 0, at) + 1
                errors.append(
                    f"{label}:{number}: {marker.group()} is not part of a runnable block"
                )
    return errors


def check_sections(label: str, text: str) -> list[str]:
    """The `##` headings for SECTIONS must exist, outside code fences, in that order."""
    prose = "\n".join(line for _, line in _prose(text))
    headings = [h.strip().lower() for h in re.findall(r"^##\s+(.+)$", prose, re.MULTILINE)]
    errors: list[str] = []
    positions: list[int] = []
    for s in SECTIONS:
        at = next((i for i, h in enumerate(headings) if h.startswith(s.lower())), None)
        if at is None:
            errors.append(f"{label}: missing section '{s}'")
        else:
            positions.append(at)
    if positions != sorted(positions):
        errors.append(f"{label}: sections are out of order (expected {' -> '.join(SECTIONS)})")
    return errors


def run_block(script: str, root: Path) -> tuple[int | None, str]:
    """Run one block with `bash -eo pipefail` in its own session, and kill that session's whole
    process group when the block ends, however it ends. A block that starts a server with `&`
    and fails (or times out) before its `kill` leaves nothing running, and a background child
    holding the block's output open cannot keep the check waiting. Returns the exit code (None
    for a timeout) and what the block printed, stdout then stderr."""
    with (
        tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as out,
        tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as err,
    ):
        proc = subprocess.Popen(
            ["bash", "-eo", "pipefail", "-c", script],
            cwd=root,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        try:
            code: int | None = proc.wait(timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            code = None
        finally:
            try:
                os.killpg(proc.pid, signal.SIGKILL)  # the group id is the pid: new session
            except ProcessLookupError:
                pass  # nothing of the block is left
            proc.wait()
        out.seek(0)
        err.seek(0)
        return code, out.read() + err.read()


def check_blocks(root: Path, label: str, text: str) -> list[str]:
    errors: list[str] = []
    for n, m in enumerate(BLOCK.finditer(text), start=1):
        script = _script(m.group("cmd"))
        where = f"{label}: runnable block {n}"
        code, printed = run_block(script, root)
        if code is None:
            errors.append(f"{where}: timed out after {TIMEOUT_S}s")
            continue
        if code != 0:
            errors.append(f"{where}: exited {code}: {script.splitlines()[0]}")
            continue
        expect = m.group("expect")
        if expect is not None and _normalize(expect) not in _normalize(printed):
            errors.append(f"{where}: expected output not found: {_normalize(expect)[:60]!r}")
    return errors


def check(root: Path, min_lessons: int) -> tuple[int, list[str]]:
    lessons = sorted((root / "docs" / "lessons").glob("*.md"))
    if len(lessons) < min_lessons:
        return len(lessons), [f"found {len(lessons)} lessons in docs/lessons, need {min_lessons}"]
    errors: list[str] = []
    for lesson in lessons:
        text = lesson.read_text(encoding="utf-8")
        label = str(lesson.relative_to(root))
        errors += check_sections(label, text)
        errors += check_markers(label, text)
        errors += check_blocks(root, label, text)
    return len(lessons), errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check_lessons.py")
    parser.add_argument("--min-lessons", type=int, default=0)
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        parser.error(f"{args.root} is not a directory")
    count, errors = check(args.root, args.min_lessons)
    for e in errors:
        print(f"lessons: {e}", file=sys.stderr)
    if errors:
        return 1
    print(f"lessons: ok ({count} checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
