"""G5: every `vendor:<path>:<line>` "fragment" citation resolves in the checked-out pin.

`vendor:` is vendor/ag-ui/ (bootstrap checks the pin). The fragment is at least 6 characters,
verbatim on that line; `\\"` stands for a quote. A span of the same shape with any other root is
a finding. Scanned: the text files of README.md, docs, tap, agents, clients and exercises.

Usage: python3 tools/check_citations.py [repo-root]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

CITATION = re.compile(r'`([A-Za-z0-9_-]+):([^`\s:]+):(\d+)`\s+"((?:[^"\\]|\\.)*)"')
ROOT_NAME = "vendor"
PIN = "vendor/ag-ui"
SCANNED = ("README.md", "docs", "tap", "agents", "clients", "exercises")
SKIPPED_DIRS = {"__pycache__", "node_modules", ".venv"}
MIN_FRAGMENT = 6


def _unescape(fragment: str) -> str:
    return re.sub(r"\\(.)", r"\1", fragment)


def _scanned_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in SCANNED:
        target = root / name
        if target.is_file():
            files.append(target)
        elif target.is_dir():
            files += sorted(
                p
                for p in target.rglob("*")
                if p.is_file() and not SKIPPED_DIRS.intersection(p.relative_to(root).parts)
            )
    return files


def _checked_out(root: Path) -> bool:
    pin = root / PIN
    return pin.is_dir() and any(pin.iterdir())


def _problem(root: Path, prefix: str, rel: str, line_no: int, fragment: str) -> str | None:
    """Why one citation does not resolve, or None."""
    if prefix != ROOT_NAME:
        return f"unknown root {prefix!r} (only '{ROOT_NAME}:')"
    base = (root / PIN).resolve()
    target = (base / rel).resolve()
    if Path(rel).is_absolute() or not target.is_relative_to(base):
        return f"path is outside {PIN}"
    if len(fragment) < MIN_FRAGMENT:
        return f"fragment must be at least {MIN_FRAGMENT} characters"
    if not target.is_file():
        return f"file does not exist in {PIN}"
    lines = target.read_text(encoding="utf-8", errors="replace").split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # a final newline ends the last line; it does not start another
    if line_no < 1 or line_no > len(lines):
        return f"line {line_no} is past the end ({len(lines)} lines)"
    if fragment not in lines[line_no - 1]:
        return f"fragment is not on line {line_no}"
    return None


def check_text(root: Path, label: str, text: str) -> tuple[int, list[str]]:
    errors: list[str] = []
    count = 0
    for m in CITATION.finditer(text):
        count += 1
        prefix, rel, line_no, raw = m.group(1), m.group(2), int(m.group(3)), m.group(4)
        problem = _problem(root, prefix, rel, line_no, _unescape(raw))
        if problem:
            shown = raw.replace("\n", " ")
            errors.append(f'{label}: `{prefix}:{rel}:{line_no}` "{shown}": {problem}')
    return count, errors


def check(root: Path) -> tuple[int, list[str]]:
    total = 0
    errors: list[str] = []
    checked_out = _checked_out(root)
    for f in _scanned_files(root):
        data = f.read_bytes()
        if b"\0" in data:
            continue  # binary: an image, not text
        label = str(f.relative_to(root))
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            errors.append(f"{label}: not valid UTF-8, citations cannot be checked")
            continue
        if not checked_out:
            total += len(CITATION.findall(text))
            continue
        n, errs = check_text(root, label, text)
        total += n
        errors += errs
    if total and not checked_out:
        errors.append(
            f"{PIN} is not checked out, so {total} citations cannot be checked "
            "(run scripts/bootstrap.sh)"
        )
    return total, errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check_citations.py")
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if not args.root.is_dir():
        parser.error(f"{args.root} is not a directory")
    total, errors = check(args.root)
    for e in errors:
        print(f"citations: {e}", file=sys.stderr)
    if errors:
        return 1
    print(f"citations: ok ({total} checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
