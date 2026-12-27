"""End to end: scripts/record.sh against the real, pinned starter server (P1-D1, P1-D5)."""

from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from tools import record

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "scripts" / "record.sh"
WALKTHROUGH = ROOT / "docs" / "walkthrough" / "01-the-wire.md"
FIXTURES = ("hello", "frontend-tool", "backend-tool", "bad-input")
TIMEOUT = 90


@dataclass
class Recorded:
    done: subprocess.CompletedProcess[str]
    trace: Path

    def records(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    def show(self, *options: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "tap.show", str(self.trace), *options],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )


def processes_naming(text: str) -> list[str]:
    """Command lines of running processes that mention `text` (Linux)."""
    found = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        try:
            line = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if text in line:
            found.append(line)
    return found


@pytest.fixture(scope="module")
def scratch(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A short TMPDIR for record.sh: a Unix socket path holds about 107 bytes."""
    import tempfile

    path = Path(tempfile.mkdtemp(prefix="e2e-"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture(scope="module")
def run_dirs() -> Iterator[list[Path]]:
    """Run directories made by this module, removed afterwards."""
    made: list[Path] = []
    yield made
    for path in made:
        shutil.rmtree(path, ignore_errors=True)


def run_record(scratch: Path, run_dirs: list[Path], *args: str) -> Recorded:
    done = subprocess.run(
        [str(RECORD), *args],
        cwd=scratch,  # not the repo: record.sh finds it from its own location
        env={**os.environ, "TMPDIR": str(scratch)},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )
    assert done.returncode == 0, f"record.sh failed: {done.stderr}"
    lines = done.stdout.splitlines()
    assert len(lines) == 2, f"expected the trace and read-it lines, got: {done.stdout}"
    found = re.fullmatch(r"trace: (runs/\d{8}T\d{6}Z-[\w.-]+/trace\.jsonl)", lines[0])
    assert found, f"unexpected first line: {lines[0]}"
    assert lines[1] == f"read it: python3 -m tap.show {found[1]}"
    trace = ROOT / found[1]
    run_dirs.append(trace.parent)
    assert list(scratch.iterdir()) == [], "record.sh left a temporary directory"
    assert processes_naming(str(scratch)) == [], "record.sh left a process running"
    return Recorded(done, trace)


@pytest.fixture(scope="module")
def recordings(scratch: Path, run_dirs: list[Path]) -> dict[str, Recorded]:
    return {}


def recorded(
    cache: dict[str, Recorded], scratch: Path, run_dirs: list[Path], name: str
) -> Recorded:
    """One fresh recording of a fixture, shared by the tests of this module."""
    if name not in cache:
        cache[name] = run_record(scratch, run_dirs, name)
    return cache[name]


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: Path) -> None:
        super().__init__("localhost", timeout=TIMEOUT)
        self.path = path

    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(TIMEOUT)
        self.sock.connect(str(self.path))


def test_subject_on_private_socket(tmp_path: Path) -> None:
    log = tmp_path / "stderr.txt"
    with record.subject(ROOT, log) as sock:
        assert stat.S_ISSOCK(sock.stat().st_mode)
        assert stat.S_IMODE(sock.parent.stat().st_mode) == 0o700
        assert processes_naming(str(ROOT / ".venv-subject" / "bin" / "uvicorn"))
        connection = UnixConnection(sock)
        connection.request("GET", "/openapi.json")
        paths = json.loads(connection.getresponse().read())["paths"]
        connection.close()
        assert "/agentic_chat" in paths
    assert not sock.parent.exists(), "the socket directory was left behind"
    assert processes_naming(str(sock)) == [], "the subject is still running"
    assert "Uvicorn running on" in log.read_text()


def test_hello_is_complete(
    recordings: dict[str, Recorded], scratch: Path, run_dirs: list[Path]
) -> None:
    run = recorded(recordings, scratch, run_dirs, "hello")
    shown = run.show()
    assert shown.returncode == 0, shown.stderr
    order = ["RUN_STARTED", "TEXT_MESSAGE_START", "TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END"]
    at = [shown.stdout.index(kind) for kind in [*order, "RUN_FINISHED"]]
    assert at == sorted(at), shown.stdout
    assert shown.stdout.rstrip().splitlines()[-1].endswith("complete")


def test_cut_is_truncated(scratch: Path, run_dirs: list[Path]) -> None:
    run = run_record(scratch, run_dirs, "hello", "cut", "--cut-after", "2")
    assert run.trace.parent.name.endswith("-cut")
    assert {"dir": "tap", "kind": "cut", "after": 2}.items() <= next(
        r for r in run.records() if r["kind"] == "cut"
    ).items()
    shown = run.show()
    assert shown.returncode == 0, shown.stderr
    last = shown.stdout.rstrip().splitlines()[-1]
    assert "truncated (stream ended without RUN_FINISHED or RUN_ERROR)" in last
    assert "RUN_STARTED" in shown.stdout
    assert "RUN_FINISHED" not in shown.stdout.replace(last, "")


def test_bad_input_rejected(
    recordings: dict[str, Recorded], scratch: Path, run_dirs: list[Path]
) -> None:
    run = recorded(recordings, scratch, run_dirs, "bad-input")
    responses = [r for r in run.records() if r["kind"] == "response"]
    assert [r["status"] // 100 for r in responses] == [4], "expected one HTTP 4xx response"
    types = [v.lower() for k, v in responses[0]["headers"] if k.lower() == "content-type"]
    assert types and "text/event-stream" not in types[0], f"got a stream: {types}"
    status = responses[0]["status"]
    shown = run.show()
    assert shown.returncode == 0, shown.stderr
    assert f"rejected (HTTP {status}, no event stream)" in shown.stdout


def test_walkthrough_01_explains(
    recordings: dict[str, Recorded], scratch: Path, run_dirs: list[Path]
) -> None:
    assert WALKTHROUGH.is_file(), "docs/walkthrough/01-the-wire.md is not written yet"
    for name in FIXTURES:
        run = recorded(recordings, scratch, run_dirs, name)
        shown = run.show("--explain", f"{WALKTHROUGH}#{name}")
        assert shown.returncode == 0, f"{name}: {shown.stdout}{shown.stderr}"


def test_interrupt_leaves_nothing_running(scratch: Path, run_dirs: list[Path]) -> None:
    before = set((ROOT / "runs").glob("*-interrupted*"))
    process = subprocess.Popen(
        [str(RECORD), "hello", "interrupted"],
        env={**os.environ, "TMPDIR": str(scratch)},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stderr is not None
        line = process.stderr.readline()
        assert line.startswith("record: running /agentic_chat"), line
        process.send_signal(signal.SIGINT)
        out, err = process.communicate(timeout=TIMEOUT)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=TIMEOUT)
        run_dirs.extend(set((ROOT / "runs").glob("*-interrupted*")) - before)
    assert process.returncode == 130, err
    assert out == ""
    assert "record: interrupted" in err and "Traceback" not in err
    assert list(scratch.iterdir()) == [], "record.sh left a temporary directory"
    assert processes_naming(str(scratch)) == [], "record.sh left a process running"


def lab_copy(tmp_path: Path) -> Path:
    """The recorder alone in a fresh directory, with no subject environment."""
    copy = tmp_path / "lab"
    for rel in ("scripts/record.sh", "tools/__init__.py", "tools/record.py"):
        (copy / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, copy / rel)
    shutil.copytree(ROOT / "tests" / "fixtures" / "runs", copy / "tests" / "fixtures" / "runs")
    shutil.copytree(ROOT / "tap", copy / "tap", ignore=shutil.ignore_patterns("__pycache__"))
    return copy


def record_in(copy: Path, scratch: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(copy / "scripts" / "record.sh"), *(args or ("hello",))],
        env={**os.environ, "TMPDIR": str(scratch)},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )


def test_missing_subject_env_says_bootstrap(tmp_path: Path, scratch: Path) -> None:
    done = record_in(lab_copy(tmp_path), scratch)
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stderr.splitlines() == [
        "record: .venv-subject is missing; run scripts/bootstrap.sh"
    ]


def test_dead_subject_is_one_line_with_its_stderr(tmp_path: Path, scratch: Path) -> None:
    copy = lab_copy(tmp_path)
    fake = copy / ".venv-subject" / "bin" / "uvicorn"
    fake.parent.mkdir(parents=True)
    fake.write_text("#!/usr/bin/env bash\necho 'subject broke' >&2\nexit 3\n")
    fake.chmod(0o755)
    done = record_in(copy, scratch)
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == ""
    found = re.fullmatch(
        r"record: the subject server did not start \(see (runs/\S+/stderr\.txt)\)\n",
        done.stderr,
    )
    assert found, done.stderr
    assert "subject broke" in (copy / found[1]).read_text()
    assert list(scratch.iterdir()) == [], "record.sh left a temporary directory"


def fake_subject(copy: Path, body: str) -> None:
    """A stand-in for .venv-subject's uvicorn, run with the lab's own python."""
    fake = copy / ".venv-subject" / "bin" / "uvicorn"
    fake.parent.mkdir(parents=True)
    fake.write_text(f"#!{sys.executable}\n{body}")
    fake.chmod(0o755)


# Listens on the --uds path, says it is ready, reads one request, sends `REPLY` and exits.
DIES_ON_REQUEST = """
import re, socket, sys
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(sys.argv[sys.argv.index("--uds") + 1])
server.listen()
print("Uvicorn running on the fake", file=sys.stderr, flush=True)
client, _ = server.accept()
data = b""
while b"\\r\\n\\r\\n" not in data:
    data += client.recv(65536)
head, _, body = data.partition(b"\\r\\n\\r\\n")
wanted = int(re.search(rb"(?i)content-length: *(\\d+)", head)[1])
while len(body) < wanted:  # hanging up on an unread body would reset the connection
    body += client.recv(65536)
client.sendall(REPLY)
client.close()
"""
HALF_A_STREAM = (
    b"HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\n"
    b"transfer-encoding: chunked\r\n\r\n9\r\ndata: 1\n\n\r\n"
)


@pytest.mark.parametrize(
    ("reply", "kind", "says"),
    [
        (b"", "no-response", "the subject server did not answer"),
        (HALF_A_STREAM, "upstream-closed", "the subject server broke off its reply"),
    ],
    ids=["before-the-response", "mid-stream"],
)
def test_subject_death_fails_and_keeps_the_trace(
    tmp_path: Path, scratch: Path, reply: bytes, kind: str, says: str
) -> None:
    copy = lab_copy(tmp_path)
    fake_subject(copy, f"REPLY = {reply!r}\n{DIES_ON_REQUEST}")
    done = record_in(copy, scratch)
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stdout == ""
    lines = done.stderr.splitlines()
    assert lines[:-1] == ["record: running /agentic_chat"], done.stderr
    found = re.fullmatch(
        rf"record: {says} \(see (runs/\S+)/stderr\.txt; trace kept: (runs/\S+)/trace\.jsonl\)",
        lines[-1],
    )
    assert found and found[1] == found[2], done.stderr
    trace = copy / found[1] / "trace.jsonl"
    assert kind in [json.loads(line)["kind"] for line in trace.read_text().splitlines()]
    assert list(scratch.iterdir()) == [], "record.sh left a temporary directory"


def write_fixture(path: Path, *headers: dict[str, str]) -> str:
    runs = [{"path": "/agentic_chat", "headers": each, "body": {}} for each in headers]
    path.write_text(json.dumps({"runs": runs}))
    return str(path)


SECRET = "hush-" + "credential"


@pytest.mark.parametrize(
    "header",
    [
        {"Authorization": f"Bearer {SECRET}\n"},
        {"Authorization": f"Bearer {SECRET}\u2603"},
        {f"Authorization: Bearer {SECRET}": "x"},
    ],
    ids=["newline", "not-latin-1", "value-in-the-name"],
)
def test_bad_header_never_prints_the_credential(
    tmp_path: Path, scratch: Path, header: dict[str, str]
) -> None:
    copy = lab_copy(tmp_path)
    fake_subject(copy, f"REPLY = b''\n{DIES_ON_REQUEST}")
    done = record_in(copy, scratch, write_fixture(tmp_path / "bad.json", header))
    assert done.returncode == 1, done.stdout + done.stderr
    assert len(done.stderr.splitlines()) == 1 and done.stderr.startswith("record: bad.json"), (
        done.stderr
    )
    assert SECRET not in done.stdout + done.stderr
    assert not (copy / "runs").exists(), "a run directory was made for a refused fixture"


def test_several_runs_are_refused_before_anything_starts(tmp_path: Path, scratch: Path) -> None:
    copy = lab_copy(tmp_path)
    done = record_in(copy, scratch, write_fixture(tmp_path / "two.json", {}, {}))
    assert done.returncode == 1, done.stdout + done.stderr
    assert done.stderr.splitlines() == [
        "record: two.json has 2 runs; only one is supported until phase 4"
    ]
    assert not (copy / "runs").exists()


def test_cut_after_zero_is_a_usage_error(tmp_path: Path, scratch: Path) -> None:
    done = record_in(lab_copy(tmp_path), scratch, "hello", "--cut-after", "0")
    assert done.returncode == 2, done.stdout + done.stderr
    assert "--cut-after" in done.stderr.splitlines()[-1]


def test_subject_gets_only_the_allowed_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = "sk-" + "not-a-real-key" * 2
    monkeypatch.setenv("OPENAI_API_KEY", key)
    copy = lab_copy(tmp_path)
    fake_subject(
        copy,
        "import json, os, signal\n"
        "print(json.dumps(dict(os.environ)), flush=True)\n"
        "print('Uvicorn running on the fake', flush=True)\n"
        "signal.pause()\n",
    )
    log = tmp_path / "stderr.txt"
    with record.subject(copy, log):
        pass
    seen = json.loads(log.read_text().splitlines()[0])
    assert set(seen) == {"PATH", "LANG", "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED"}
    assert key not in log.read_text()


def test_signal_while_starting_is_deferred() -> None:
    before = {each: signal.getsignal(each) for each in record.SIGNALS}
    reached = False
    try:
        with pytest.raises(record.Interrupted):
            with record.held():
                record.interrupt(signal.SIGTERM, None)
                reached = True
    finally:
        for each, handler in before.items():
            signal.signal(each, handler)
    assert reached, "the signal cut the start-up short"
