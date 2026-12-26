"""Record one run fixture through the tap, against the pinned starter server (P1-D1, P1-D5).

Usage: scripts/record.sh <fixture> [name] [--cut-after N]

The starter runs on a Unix socket in a private directory; the tap listens on 127.0.0.1. Both are
stopped, and the directory removed, on every exit path. Stdlib only.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType
from typing import IO, Any

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path("tests", "fixtures", "runs")
STARTUP = 60  # seconds; these limits only fail a run that hangs
REPLY = 120
SHUTDOWN = 10
SOCKET_PATH_LIMIT = 107  # bytes in sun_path, without the closing NUL
READY_SUBJECT = re.compile(r"Uvicorn running on")
READY_TAP = re.compile(r"tap: listening on http://127\.0\.0\.1:(\d+)\s*$")
SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class RecordError(Exception):
    """A failure to report as one line."""


class Interrupted(BaseException):
    def __init__(self, signum: int) -> None:
        super().__init__(signum)
        self.signum = signum


@dataclass
class Run:
    path: str
    headers: dict[str, str]
    body: dict[str, Any]


class Output:
    """Drains a child's output in a thread, keeping a copy and noticing the ready line."""

    def __init__(self, stream: IO[bytes], ready: re.Pattern[str], log: Path | None) -> None:
        self.match: re.Match[str] | None = None
        self._done = threading.Event()
        self._thread = threading.Thread(
            target=self._pump, args=(stream, ready, log), daemon=True
        )
        self._thread.start()

    def _pump(self, stream: IO[bytes], ready: re.Pattern[str], log: Path | None) -> None:
        sink = log.open("ab") if log else None
        try:
            for line in iter(stream.readline, b""):
                if sink:
                    sink.write(line)
                    sink.flush()
                if self.match is None:
                    self.match = ready.search(line.decode(errors="replace"))
                    if self.match:
                        self._done.set()
        finally:
            if sink:
                sink.close()
            self._done.set()

    def wait_ready(self) -> re.Match[str] | None:
        """The ready line, or None when the output ended or the limit passed without it."""
        self._done.wait(STARTUP)
        return self.match

    def close(self) -> None:
        self._thread.join(SHUTDOWN)


_holding = False
_pending: list[int] = []


@contextmanager
def held() -> Iterator[None]:
    """Keep an interrupt until the block ends, so that what the block starts gets cleaned up.

    A signal mask would do the same, but a child inherits it and could not be terminated.
    """
    global _holding
    _holding = True
    try:
        yield
    finally:
        _holding = False
        if _pending:
            signum = _pending[0]
            _pending.clear()
            raise Interrupted(signum)


def stop(process: subprocess.Popen[bytes]) -> None:
    """Ask a child we started to exit, and kill it if it does not."""
    process.terminate()
    try:
        process.wait(SHUTDOWN)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(SHUTDOWN)


@contextmanager
def child(
    command: list[str],
    ready: re.Pattern[str],
    log: Path | None,
    errors: Path | None = None,
    env: dict[str, str] | None = None,
) -> Iterator[re.Match[str] | None]:
    """Run a command until the block ends; yields its ready line, or None if it never came.

    Standard output is watched for the ready line. Standard error goes to `errors`, or, when
    that is None, is merged into standard output.
    """
    sink = errors.open("ab") if errors else None
    process: subprocess.Popen[bytes] | None = None
    output: Output | None = None
    try:
        with held():
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=sink if sink else subprocess.STDOUT,
            )
        assert process.stdout is not None
        output = Output(process.stdout, ready, log)
        yield output.wait_ready()
    finally:
        if sink:
            sink.close()
        if process:
            stop(process)
        if output:
            output.close()


def shown(path: Path, root: Path) -> str:
    return str(path.relative_to(root)) if path.is_relative_to(root) else path.name


@contextmanager
def subject(root: Path, log: Path) -> Iterator[Path]:
    """The starter server on a Unix socket in a mode 0700 directory; yields the socket path.

    Its output goes to `log`. The directory is a short temporary one, because a Unix socket
    path holds about 107 bytes and a run directory's path can be longer than that.
    """
    uvicorn = root / ".venv-subject" / "bin" / "uvicorn"
    if not uvicorn.is_file():
        raise RecordError(".venv-subject is missing; run scripts/bootstrap.sh")
    private: Path | None = None
    try:
        with held():
            private = Path(tempfile.mkdtemp(prefix="agui-"))
        sock = private / "subject.sock"
        if len(os.fsencode(sock)) > SOCKET_PATH_LIMIT:
            raise RecordError("TMPDIR is too long for a Unix socket; set it to a shorter one")
        # An allowlist: nothing else of the caller's environment (no keys) reaches the subject.
        env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "LANG": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
        command = [str(uvicorn), "example_server:app", "--uds", str(sock)]
        with child(command, READY_SUBJECT, log, env=env) as ready:
            if not ready:
                raise RecordError(f"the subject server did not start (see {shown(log, root)})")
            yield sock
    finally:
        if private:
            shutil.rmtree(private, ignore_errors=True)


def pin() -> str | None:
    """The commit of the checked-out submodule, or None."""
    sub = ROOT / "vendor" / "ag-ui"
    if not (sub / ".git").exists():
        return None
    done = subprocess.run(
        ["git", "-C", str(sub), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30
    )
    return done.stdout.strip() if done.returncode == 0 else None


@contextmanager
def tap(sock: Path, run_dir: Path, cut_after: int | None) -> Iterator[int]:
    """The recording proxy in front of the subject; yields the loopback port it listens on."""
    command = [sys.executable, "-B", "-m", "tap", "--upstream", f"unix:{sock}"]
    command += ["--trace", str(run_dir / "trace.jsonl")]
    if cut_after is not None:
        command += ["--cut-after", str(cut_after)]
    commit = pin()
    if commit:
        command += ["--pin", commit]
    errors = run_dir / "tap-stderr.txt"
    with child(command, READY_TAP, None, errors=errors) as ready:
        if not ready:
            raise RecordError(
                f"the tap did not start (see {shown(errors, ROOT)}; "
                f"subject: {shown(run_dir / 'stderr.txt', ROOT)})"
            )
        yield int(ready[1])


def post(port: int, run: Run) -> bool:
    """Send one run and read the whole reply; the tap records it. False if the reply stopped early.

    Any HTTP status is a reply.
    """
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=REPLY)
    try:
        headers = {"content-type": "application/json", **run.headers}
        connection.request("POST", run.path, json.dumps(run.body).encode(), headers)
        response = connection.getresponse()
        try:
            while response.read(65536):
                pass
        except (http.client.IncompleteRead, ConnectionError):
            return False
        return not response.length  # bytes still owed under Content-Length
    finally:
        connection.close()


def recorded_kinds(trace: Path) -> set[str]:
    """The kinds of record in a trace."""
    return {json.loads(line)["kind"] for line in trace.read_text(encoding="utf-8").splitlines()}


def check_header(fixture: str, name: object, value: object) -> None:
    """Refuse what cannot be sent. No message holds a value: it may be a credential."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+", name):
        raise RecordError(f"{fixture}: a header name is not valid")
    if not isinstance(value, str) or not re.fullmatch(r"[\t\x20-\x7e\x80-\xff]*", value):
        raise RecordError(f"{fixture}: header '{name}' has a value that cannot be sent")


def find_fixture(given: str) -> Path:
    """A path, or a bare name from tests/fixtures/runs/."""
    for path in (Path(given), ROOT / FIXTURES / given, ROOT / FIXTURES / f"{given}.json"):
        if path.is_file():
            return path
    raise RecordError(f"no such fixture: {given}")


def load_fixture(path: Path) -> list[Run]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        runs = [Run(r["path"], dict(r["headers"]), r["body"]) for r in data["runs"]]
    except Exception as error:
        # The type only: a message can quote the file, and a header can be a credential.
        raise RecordError(
            f'{path.name} is not a fixture ({{"runs": [{{"path", "headers", "body"}}]}}): '
            f"{type(error).__name__}"
        ) from None
    if not runs:
        raise RecordError(f"{path.name} has no runs")
    if len(runs) > 1:
        raise RecordError(f"{path.name} has {len(runs)} runs; only one is supported until phase 4")
    for name, value in runs[0].headers.items():
        check_header(path.name, name, value)
    return runs


def new_run_dir(name: str) -> Path:
    """runs/<UTC timestamp>-<name>/, with a number added while that name is taken."""
    (ROOT / "runs").mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = ROOT / "runs" / f"{stamp}-{name}"
    number = 1
    while True:
        try:
            path.mkdir()
            return path
        except FileExistsError:
            number += 1
            path = ROOT / "runs" / f"{stamp}-{name}-{number}"


def record(runs: list[Run], name: str, cut_after: int | None) -> Path:
    """Record the runs into a new run directory and return the trace path."""
    if not (ROOT / ".venv-subject" / "bin" / "uvicorn").is_file():
        raise RecordError(".venv-subject is missing; run scripts/bootstrap.sh")
    run_dir = new_run_dir(name)
    log = run_dir / "stderr.txt"
    see = f"(see {shown(log, ROOT)})"
    trace = run_dir / "trace.jsonl"
    with subject(ROOT, log) as sock, tap(sock, run_dir, cut_after) as port:
        for run in runs:
            print(f"record: running {run.path}", file=sys.stderr, flush=True)
            try:
                complete = post(port, run)
            except TimeoutError:
                reason = f"did not answer within {REPLY} s"
                raise RecordError(f"the subject server {reason} {kept(trace, log)}") from None
            except Exception as error:
                # The type only: the message can quote a header's value.
                reason = type(error).__name__
                raise RecordError(f"{run.path} got no response: {reason} {see}") from None
            kinds = recorded_kinds(trace)
            if "no-response" in kinds:
                raise RecordError(f"the subject server did not answer {kept(trace, log)}")
            if not complete and "cut" not in kinds:
                raise RecordError(f"the subject server broke off its reply {kept(trace, log)}")
    if not trace.is_file() or not trace.stat().st_size:
        raise RecordError(f"no trace was written {see}")
    return trace


def kept(trace: Path, log: Path) -> str:
    return f"(see {shown(log, ROOT)}; trace kept: {shown(trace, ROOT)})"


def count(text: str) -> int:
    number = int(text)
    if number < 1:
        raise ValueError(text)
    return number


def run_name(text: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", text):
        raise ValueError(text)
    return text


def interrupt(signum: int, frame: FrameType | None) -> None:
    # One is enough: a second signal must not cut the clean-up short.
    for each in SIGNALS:
        signal.signal(each, signal.SIG_IGN)
    if _holding:
        _pending.append(signum)
        return
    raise Interrupted(signum)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="scripts/record.sh",
        description="Record a run fixture through the tap, against the pinned starter server.",
    )
    parser.add_argument("fixture", help=f"a file, or a name in {FIXTURES.as_posix()}/")
    parser.add_argument("name", nargs="?", type=run_name, help="run directory suffix")
    parser.add_argument(
        "--cut-after", type=count, metavar="N", help="end the stream to the client after N events"
    )
    args = parser.parse_args(argv[1:])
    for each in SIGNALS:
        signal.signal(each, interrupt)
    try:
        fixture = find_fixture(args.fixture)
        name = args.name or re.sub(r"[^A-Za-z0-9_-]+", "-", fixture.stem)
        trace = record(load_fixture(fixture), name, args.cut_after)
    except RecordError as error:
        print(f"record: {error}", file=sys.stderr)
        return 1
    except Interrupted as stopped:
        print("record: interrupted", file=sys.stderr)
        return 128 + stopped.signum
    print(f"trace: {shown(trace, ROOT)}")
    print(f"read it: python3 -m tap.show {shown(trace, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
