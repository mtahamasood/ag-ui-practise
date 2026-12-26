"""C2: the gate's order and its stop at the first failure.

A copy of scripts/gate.sh runs in a temp tree with a stub `uv` on PATH that logs its arguments and
fails on demand, so the real checks never run (and the gate never runs itself).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "scripts" / "gate.sh"

# (gate id, arguments to uv), in the order the gate must run them.
COMMANDS = [
    ("G1", "run --frozen ruff check ."),
    ("G1", "run --frozen mypy"),
    ("G2", "run --frozen pytest -q tests/unit"),
    ("G3", "run --frozen pytest -q tests/e2e"),
    ("G4", "run --frozen python tools/check_lessons.py"),
    ("G5", "run --frozen python tools/check_citations.py"),
    ("G6", "run --frozen python tools/check_no_run_output.py"),
    ("G7", "run --frozen python tools/check_exercises.py"),
    ("G8", "run --frozen python tools/check_claims.py --phases 00,01"),
]


class Copy:
    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "repo"
        (self.root / "scripts").mkdir(parents=True)
        shutil.copy(GATE, self.root / "scripts" / "gate.sh")
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.log = tmp / "uv.log"
        uv = self.bin / "uv"
        uv.write_text(
            "#!/usr/bin/env bash\n"
            f'echo "$*" >> "{self.log}"\n'
            '[ "$PWD" = "$EXPECT_PWD" ] || exit 9\n'
            '[ "$*" != "${FAIL_ON:-}" ] || exit 7\n'
        )
        uv.chmod(0o755)

    def e2e_test(self) -> None:
        (self.root / "tests" / "e2e").mkdir(parents=True)
        (self.root / "tests" / "e2e" / "test_wire.py").touch()

    def run(self, *args: str, fail_on: str = "") -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env.update(
            PATH=f"{self.bin}{os.pathsep}{env['PATH']}",
            EXPECT_PWD=str(self.root),
            FAIL_ON=fail_on,
        )
        return subprocess.run(
            [str(self.root / "scripts" / "gate.sh"), *args],
            cwd=self.bin,  # not the repo: the gate finds it from its own location
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []


@pytest.fixture
def copy(tmp_path: Path) -> Copy:
    return Copy(tmp_path)


def banners(stdout: str) -> list[str]:
    return [line for line in stdout.splitlines() if line.startswith("== ")]


def test_runs_every_gate_in_order(copy: Copy) -> None:
    copy.e2e_test()
    done = copy.run()
    assert done.returncode == 0, done.stderr
    assert copy.calls() == [command for _, command in COMMANDS]
    assert banners(done.stdout) == [f"== {gate}: uv {command}" for gate, command in COMMANDS]
    lines = done.stdout.splitlines()
    assert lines[-1] == "gate: all green"
    assert lines[-2].startswith("gate: total ") and lines[-2].endswith(" s")


def test_without_e2e_tests_g3_only_says_so(copy: Copy) -> None:
    done = copy.run()
    assert done.returncode == 0, done.stderr
    assert copy.calls() == [command for gate, command in COMMANDS if gate != "G3"]
    assert banners(done.stdout)[3] == "== G3: no e2e tests yet"


IDS = [f"{gate}-{command.split()[-1]}" for gate, command in COMMANDS]


@pytest.mark.parametrize("at", range(len(COMMANDS)), ids=IDS)
def test_stops_at_the_first_failure(copy: Copy, at: int) -> None:
    copy.e2e_test()
    done = copy.run(fail_on=COMMANDS[at][1])
    assert done.returncode == 7
    assert copy.calls() == [command for _, command in COMMANDS[: at + 1]]
    assert "all green" not in done.stdout


def test_help_runs_nothing(copy: Copy) -> None:
    done = copy.run("--help")
    assert done.returncode == 0
    assert "usage: scripts/gate.sh" in done.stdout
    assert copy.calls() == []


def test_unknown_argument_is_a_usage_error(copy: Copy) -> None:
    done = copy.run("--fast")
    assert done.returncode == 2
    assert "unexpected argument: --fast" in done.stderr
    assert copy.calls() == []
