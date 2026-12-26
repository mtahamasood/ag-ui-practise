"""G8: every row of a phase spec's `## Checks` table names checks, and each one named exists.

The table is `Id | Claim | Named check` in specs/phases/NN-*/spec.md. A named check is a backtick
span in the last column that contains `/` or `::`. Other spans and plain words are commentary
(for example "and CI on `solutions`", a branch name); a row with no named check is a finding.

A named check is a path that must exist inside the repo, or `<file>.py::<function>` (defined at
module level) or `<file>.py::<Class>::<method>`, both found with `ast`.

Usage: python3 tools/check_claims.py [--phases NN[,NN...]] [repo-root]
"""

from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

PHASE_DIR = re.compile(r"^(\d\d)-")
SPAN = re.compile(r"`([^`]+)`")
COLUMN = "Named check"


def _split_cells(line: str) -> list[str]:
    """Cells of a table row: split on `|` outside backtick spans and not escaped as `\\|`."""
    cells: list[str] = []
    cur: list[str] = []
    in_code = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and not in_code and line[i + 1 : i + 2] == "|":
            cur.append("|")
            i += 2
            continue
        if ch == "`":
            in_code = not in_code
        if ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells[1:-1] if line.rstrip().endswith("|") else cells[1:]


def _rows(text: str) -> list[tuple[str, str]]:
    """(row id, Named check cell) for each row of the table under `## Checks`.

    A row whose cell count differs from the header's gets an empty cell, so it fails as naming
    no check.
    """
    rows: list[tuple[str, str]] = []
    in_section = False
    column: int | None = None
    width = 0
    for line in text.split("\n"):
        if line.startswith("## "):
            in_section = line.strip() == "## Checks"
            column = None
            continue
        if not in_section or not line.startswith("|"):
            continue
        cells = _split_cells(line)
        if cells and cells[0] == "Id":
            width = len(cells)
            column = cells.index(COLUMN) if COLUMN in cells else None
            continue
        if not cells or set(cells[0]) <= {"-", " ", ":"} or column is None:
            continue
        rows.append((cells[0], cells[column] if len(cells) == width else ""))
    return rows


def _defined(body: list[ast.stmt], names: list[str]) -> bool:
    """Whether `names` is a function here, or a class holding the rest of the names."""
    head, rest = names[0], names[1:]
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == head and not rest:
                return True
        elif isinstance(node, ast.ClassDef) and node.name == head and rest:
            return _defined(node.body, rest)
    return False


def _problem(root: Path, item: str) -> str | None:
    """Why a named check does not exist, or None."""
    path, sep, member = item.partition("::")
    target = (root / path).resolve()
    if not target.is_relative_to(root.resolve()) or not target.exists():
        return f"{item}: file does not exist"
    if not sep:
        return None
    if not target.is_file() or target.suffix != ".py":
        return f"{item}: not a Python file"
    try:
        tree = ast.parse(target.read_text(encoding="utf-8"))
    except SyntaxError:
        return f"{item}: file does not parse"
    if not _defined(tree.body, member.split("::")):
        return f"{item}: {member or '(none named)'} is not defined in {path}"
    return None


def check(root: Path, phases: list[str] | None = None) -> list[str]:
    errors: list[str] = []
    base = root / "specs" / "phases"
    found = {
        m.group(1): d
        for d in (sorted(base.iterdir()) if base.is_dir() else [])
        if d.is_dir() and (m := PHASE_DIR.match(d.name))
    }
    for number in phases if phases is not None else sorted(found):
        if number not in found:
            errors.append(f"claims: phase {number}: no such phase under specs/phases")
            continue
        name = found[number].name
        spec = found[number] / "spec.md"
        rows = _rows(spec.read_text(encoding="utf-8")) if spec.is_file() else []
        if not rows:
            errors.append(f"claims: {name}: no Checks table in spec.md")
        for row, cell in rows:
            items = [s for s in SPAN.findall(cell) if "/" in s or "::" in s]
            if not items:
                errors.append(f"claims: {name} {row}: names no check")
            for item in items:
                problem = _problem(root, item)
                if problem:
                    errors.append(f"claims: {name} {row}: {problem}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check_claims.py")
    parser.add_argument("--phases", type=lambda s: s.split(","))
    parser.add_argument("root", nargs="?", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    if not (args.root / "specs").is_dir():
        parser.error(f"{args.root} is not a directory containing specs/")
    errors = check(args.root, args.phases)
    for e in errors:
        print(e, file=sys.stderr)
    if errors:
        return 1
    print("claims: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
