"""`scripts/your-turn.sh NN`: run one exercise and say whether it passes."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "your-turn.sh"


@pytest.fixture
def lab(tmp_path: Path) -> Path:
    """A throwaway repo with one solved and one unsolved exercise, and a fake offline `uv`."""
    root = tmp_path / "lab"
    (root / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, root / "scripts" / SCRIPT.name)
    for number, body in (("00", "assert True"), ("01", "raise NotImplementedError")):
        folder = root / "exercises" / f"{number}-demo"
        folder.mkdir(parents=True)
        (folder / f"test_{number}.py").write_text(f"def test_it() -> None:\n    {body}\n")
    uv = tmp_path / "bin" / "uv"
    uv.parent.mkdir()
    # `uv run --frozen pytest ...` becomes this interpreter's pytest.
    uv.write_text(f'#!/bin/sh\nshift 3\nexec "{sys.executable}" -m pytest "$@"\n')
    uv.chmod(0o755)
    return root


def your_turn(lab: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PATH": f"{lab.parent / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    env.pop("PYTEST_ADDOPTS", None)
    command = [str(lab / "scripts" / "your-turn.sh"), *args]
    return subprocess.run(
        command, cwd=lab.parent, env=env, capture_output=True, text=True, check=False
    )


def test_a_passing_exercise_exits_zero_from_any_directory(lab: Path) -> None:
    run = your_turn(lab, "00")
    assert run.returncode == 0, run.stdout + run.stderr
    assert run.stdout.splitlines()[-1] == "your-turn 00: PASS"


def test_a_failing_exercise_exits_nonzero(lab: Path) -> None:
    run = your_turn(lab, "01")
    assert run.returncode == 1, run.stdout + run.stderr
    assert "1 failed" in run.stdout
    assert run.stdout.splitlines()[-1] == "your-turn 01: FAIL"


@pytest.mark.parametrize("args", [(), ("0",), ("abc",), ("../00",), ("07",), ("00", "01")])
def test_a_bad_or_unknown_number_is_one_line(lab: Path, args: tuple[str, ...]) -> None:
    run = your_turn(lab, *args)
    assert run.returncode == 2
    assert run.stdout == ""
    assert len(run.stderr.splitlines()) == 1


def test_a_failing_exercise_prints_short_tracebacks(lab: Path) -> None:
    body = "def stub(*args: object) -> None:\n    raise NotImplementedError\n\n\n"
    body += "def test_it() -> None:\n    marker = 'only-in-a-long-traceback'\n"
    body += "    result = [stub(marker, marker)]\n"
    (lab / "exercises" / "01-demo" / "test_01.py").write_text(body)
    run = your_turn(lab, "01")
    assert run.returncode == 1, run.stdout + run.stderr
    assert "raise NotImplementedError" in run.stdout
    assert "only-in-a-long-traceback'" not in run.stdout
    assert "^^^^" not in run.stdout
