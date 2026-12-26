"""G6: run output and secrets never reach git.

Usage:
  python3 tools/check_no_run_output.py [repo-root]    check every tracked file
  python3 tools/check_no_run_output.py --pre-push     git pre-push hook: read the pushed refs
                                                      from stdin, check every commit being pushed

Exit 0 is clean, 1 is findings (one per line), 2 is a usage error. Stdlib only.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

SECRETS = {
    "GitHub token": re.compile(r"gh[oprsu]_[A-Za-z0-9]{30,}"),
    "GitHub fine-grained token": re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
    "Hugging Face token": re.compile(r"hf_[A-Za-z0-9]{30,}"),
    # OpenAI and Anthropic (sk-ant-) shapes. Not inside a word (risk-...), but after \n, \r, \t.
    "API key": re.compile(r"(?:(?<![A-Za-z0-9])|(?<=\\[nrt]))sk-[A-Za-z0-9_-]{20,}"),
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "Slack token": re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
HOME_PATH = re.compile(r"/(home/[A-Za-z0-9._-]+|Users/[A-Za-z0-9._-]+|root)(?![A-Za-z0-9._-])")
ENV_KEY = re.compile(
    r'\\?"(PATH|HOME|USER|SHELL|PWD)\\?"\s*:'
    r"|^[ \t]*(?:(?:export|declare\s+-x)\s+)?(PATH|HOME|USER|SHELL|PWD)=",
    re.M,
)
ENV_WINDOW = 4000
ENV_FILES = (".env", ".envrc", "local.env")
DIRECTIONS = ("c2s", "s2c", "tap")
EVENT_TYPE = re.compile(r"[A-Z]+(?:_[A-Z]+)*")
SSE_FIELDS = ("data:", "event:", "id:", "retry:", ":")
SYNTHETIC = {"dir": "tap", "event": "synthetic"}
FIXTURES = "tests/fixtures/"
ZERO = "0" * 40


def _decode(data: bytes) -> str:
    """Text by byte-order mark, else UTF-8. A bad byte never hides the rest of the file."""
    if data.startswith((b"\xff\xfe\0\0", b"\0\0\xfe\xff")):
        encoding = "utf-32"
    elif data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    return data.decode(encoding, errors="replace")


def _load(text: str) -> object:
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        return None


def _records(text: str, lines: list[str]) -> list[dict[str, object]]:
    """The JSON objects of a file, read whole or else line by line, with lists flattened."""
    whole = _load(text)
    pending = [whole] if whole is not None else [_load(line) for line in lines]
    records: list[dict[str, object]] = []
    while pending:
        value = pending.pop(0)
        if isinstance(value, list):
            pending[:0] = value
        elif isinstance(value, dict):
            records.append(value)
    return records


def _has_env_dump(text: str) -> bool:
    hits = [(m.start(), m.group(1) or m.group(2)) for m in ENV_KEY.finditer(text)]
    for i, (start, _) in enumerate(hits):
        keys = {k for pos, k in hits[i:] if pos - start <= ENV_WINDOW}
        if len(keys) >= 3:
            return True
    return False


def _is_trace_shaped(records: list[dict[str, object]]) -> bool:
    return any({"seq", "t_ns", "dir"} <= r.keys() and r["dir"] in DIRECTIONS for r in records)


def _is_run(records: Iterable[object]) -> bool:
    """Two or more AG-UI events, one of them the start of a run."""
    types = [str(r.get("type", "")) for r in records if isinstance(r, dict)]
    events = [t for t in types if EVENT_TYPE.fullmatch(t)]
    return len(events) >= 2 and "RUN_STARTED" in events


def _is_sse_capture(lines: list[str]) -> bool:
    """A raw AG-UI stream: a run's events, in a file that is mostly SSE lines (not prose)."""
    filled = [line for line in lines if line.strip()]
    events = [_load(line[5:]) for line in filled if line.startswith("data:")]
    framing = sum(line.startswith(SSE_FIELDS) for line in filled)
    return _is_run(events) and framing * 2 > len(filled)


def check_file(path: str, data: bytes) -> list[str]:
    """Problems with one file, given its repo-relative path and content."""
    problems: list[str] = []
    parts = path.split("/")
    if parts[0] == "runs":
        problems.append(f"{path}: tracked file under runs/")
    if parts[-1] in ENV_FILES or parts[-1].startswith(".env."):
        problems.append(f"{path}: tracked environment file")
    if path.lower().endswith(".gguf") or "models" in parts[:-1]:
        problems.append(f"{path}: tracked model file")
    text = _decode(data)
    lines = text.split("\n")
    records = _records(text, lines)
    if _is_trace_shaped(records):
        if not path.startswith(FIXTURES):
            problems.append(f"{path}: trace-shaped file outside {FIXTURES}")
        if {k: records[0].get(k) for k in SYNTHETIC} != SYNTHETIC:
            problems.append(f"{path}: trace-shaped file does not open with the synthetic marker")
    if not path.startswith(FIXTURES) and _is_sse_capture(lines):
        problems.append(f"{path}: captured SSE stream outside {FIXTURES}")
    if not path.startswith(FIXTURES) and _is_run(records):
        problems.append(f"{path}: AG-UI events of a run outside {FIXTURES}")
    if _has_env_dump(text):
        problems.append(f"{path}: contains an environment dump")
    if HOME_PATH.search(text):
        problems.append(f"{path}: contains a home-directory path")
    for name, pattern in SECRETS.items():
        if pattern.search(text):
            problems.append(f"{path}: contains a {name}")
    return problems


def _git(root: Path, *args: str) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True).stdout


def check_tracked(root: Path) -> list[str]:
    """Every tracked file as the index holds it, and as the working tree holds it if different.

    A symlink is checked by its target, which is the content of its blob. The working-tree entry
    is read whenever it differs from the index entry, whatever either one's type: a regular file
    by its content, a symlink by its target path (never followed). Submodule gitlinks are skipped.
    """
    problems: list[str] = []
    entries = _git(root, "ls-files", "-s", "-z").decode("utf-8", errors="replace").split("\0")
    for entry in entries:
        meta, _, rel = entry.partition("\t")
        fields = meta.split()
        if not rel or len(fields) != 3 or fields[0] == "160000":
            continue
        _mode, blob, _stage = fields
        indexed = _git(root, "cat-file", "blob", blob)
        found = check_file(rel, indexed)
        path = root / rel
        current: bytes | None = None
        if path.is_symlink():
            current = os.readlink(os.fsencode(path))
        elif path.is_file():
            current = path.read_bytes()
        if current is not None and current != indexed:
            found += [p for p in check_file(rel, current) if p not in found]
        problems += found
    return problems


def check_commit(root: Path, commit: str) -> list[str]:
    """Files added or modified by one commit, as they were in that commit.

    A merge commit is compared with each parent (-m); a file is checked once per path and blob.
    """
    raw = _git(
        root, "diff-tree", "-m", "--root", "-r", "--no-commit-id", "--diff-filter=AMT", "-z", commit
    )
    fields = raw.decode("utf-8", errors="replace").split("\0")
    problems: list[str] = []
    seen: set[tuple[str, str]] = set()
    for meta, rel in zip(fields[0::2], fields[1::2], strict=False):
        parts = meta.split()
        if len(parts) < 4 or parts[1] == "160000" or (rel, parts[3]) in seen:
            continue
        seen.add((rel, parts[3]))
        for p in check_file(rel, _git(root, "cat-file", "blob", parts[3])):
            problems.append(f"{commit[:10]} {p}")
    return problems


class UnknownRemoteTip(Exception):
    """The remote's ref points at an object this repo does not have, so no range can be read."""


def pushed_commits(root: Path, stdin: Iterable[str], remote: str) -> list[str]:
    commits: list[str] = []
    for line in stdin:
        parts = line.split()
        if len(parts) != 4:
            continue
        _, local_sha, _, remote_sha = parts
        if local_sha == ZERO:
            continue
        if remote_sha != ZERO:
            known = subprocess.run(
                ["git", "-C", str(root), "cat-file", "-e", remote_sha], capture_output=True
            )
            if known.returncode:
                raise UnknownRemoteTip(remote_sha)
            rev = [f"{remote_sha}..{local_sha}"]
        else:
            rev = [local_sha, "--not", f"--remotes={remote}"]
        out = _git(root, "rev-list", *rev).decode().split()
        commits += [c for c in out if c not in commits]
    return commits


def _usage() -> int:
    print("usage: check_no_run_output.py [repo-root | --pre-push]", file=sys.stderr)
    return 2


def main(argv: list[str]) -> int:
    args = argv[1:]
    if args[:1] == ["--pre-push"]:
        # git passes the hook the remote's name and URL.
        root = Path(
            subprocess.run(
                ["git", "rev-parse", "--show-toplevel"], check=True, capture_output=True, text=True
            ).stdout.strip()
        )
        remote = args[1] if len(args) > 1 else "origin"
        problems: list[str] = []
        try:
            commits = pushed_commits(root, sys.stdin, remote)
        except UnknownRemoteTip as tip:
            print(
                f"no-run-output: the remote tip {str(tip)[:10]} is not fetched; "
                "run git fetch, then push again",
                file=sys.stderr,
            )
            return 1
        for commit in commits:
            problems += check_commit(root, commit)
        scope = "pushed commits"
    else:
        if len(args) > 1 or (args and (args[0].startswith("-") or not Path(args[0]).is_dir())):
            return _usage()
        root = Path(args[0]) if args else Path(__file__).resolve().parent.parent
        problems = check_tracked(root)
        scope = "tracked files"
    for p in problems:
        print(f"no-run-output: {p}", file=sys.stderr)
    if problems:
        return 1
    print(f"no-run-output: ok ({scope})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
