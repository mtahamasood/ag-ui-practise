"""C13: nothing on the recording path waits with `sleep`; readiness comes from process output."""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def python_sleeps(source: str) -> list[int]:
    """Lines that call or import a `sleep`, or name it as a command to run."""
    found: list[int] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name == "sleep":
                found.append(node.lineno)
        elif isinstance(node, ast.ImportFrom):
            if any(alias.name == "sleep" for alias in node.names):
                found.append(node.lineno)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if re.match(r"sleep($|\s)", node.value):
                found.append(node.lineno)
    return sorted(found)


def shell_sleeps(source: str) -> list[int]:
    return [
        number
        for number, line in enumerate(source.splitlines(), 1)
        if re.search(r"(?<![\w-])sleep(?![\w-])", line.split("#", 1)[0])
    ]


def test_the_detector_sees_a_sleep() -> None:
    assert python_sleeps("import time\ntime.sleep(1)\n") == [2]
    assert python_sleeps("from asyncio import sleep\n") == [1]
    assert python_sleeps("run(['sleep', '1'])\n") == [1]
    assert python_sleeps('"""Nothing here will sleep."""\n') == []
    assert shell_sleeps("true # sleep\nsleep 1\n") == [2]


def test_nothing_on_the_recording_path_sleeps() -> None:
    e2e = sorted((ROOT / "tests" / "e2e").glob("test_*.py"))
    assert e2e, "no e2e tests found under tests/e2e/"
    record = ROOT / "tools" / "record.py"
    assert record.is_file(), "tools/record.py is missing"
    found = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in [*e2e, record, *sorted((ROOT / "tap").glob("*.py"))]
        for line in python_sleeps(path.read_text())
    ]
    for script in ("record.sh", "bootstrap.sh", "gate.sh"):
        path = ROOT / "scripts" / script
        found += [f"scripts/{script}:{line}" for line in shell_sleeps(path.read_text())]
    assert not found, f"sleep used to wait at: {found}"
