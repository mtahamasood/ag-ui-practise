"""G7: the exercises are honest.

Usage: check_exercises.py [repo-root]

AGUI_LAB_EXERCISES picks what is enforced:
  unset, empty or "stub"  every exercise test fails because the stub raises NotImplementedError
  "solved"                every exercise test passes
  "turn"                  results are printed, nothing is enforced (the owner's turn/NN branches)
"""

import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

MODES = {"": "stub", "stub": "stub", "solved": "solved", "turn": "turn"}
PASSED_ON_STUB = "passed against the stub"
TURN_HINT = (
    "hint: if you solved an exercise on a turn/NN branch, "
    "run AGUI_LAB_EXERCISES=turn scripts/gate.sh there"
)


def outcome(case: ET.Element) -> tuple[str, str]:
    """A junit test case as (passed | failed | error | skipped, message)."""
    # An error (setup, teardown, collection) outranks a failure of the same test.
    for tag, name in (("error", "error"), ("failure", "failed"), ("skipped", "skipped")):
        found = case.find(tag)
        if found is not None:
            lines = found.get("message", "").splitlines()
            return name, lines[0] if lines else ""
    return "passed", ""


def run_folder(root: Path, folder: Path) -> list[tuple[str, str, str]]:
    """Run one exercise folder's tests; return (test name, outcome, message) per test."""
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "junit.xml"
        env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        command += [f"--rootdir={root}", f"--junitxml={report}", str(folder)]
        run = subprocess.run(command, cwd=root, env=env, capture_output=True, check=False)
        if not report.is_file():
            return [("", "error", f"pytest exited {run.returncode} without a report")]
        cases = ET.parse(report).getroot().iter("testcase")
        results = [(case.get("name", ""), *outcome(case)) for case in cases]
    # 0: all passed, 1: some failed, 5: nothing collected. Anything else did not run properly.
    if run.returncode not in (0, 1, 5) and all(state != "error" for _, state, _ in results):
        results.append(("", "error", f"pytest exited {run.returncode}"))
    return results


def finding(mode: str, state: str, message: str) -> str | None:
    """Why this result breaks the mode's rule, or None if it keeps it."""
    detail = f": {message}" if message else ""
    if state == "error":
        return f"did not run{detail}"
    if state == "skipped":
        return f"was skipped{detail}"
    if mode == "solved":
        return None if state == "passed" else f"failed{detail}"
    if state == "passed":
        return PASSED_ON_STUB
    if message == "NotImplementedError" or message.startswith("NotImplementedError:"):
        return None
    return f"failed, but not because the stub raised NotImplementedError{detail}"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    value = os.environ.get("AGUI_LAB_EXERCISES", "")
    root = Path(args[0]) if args else Path(__file__).parents[1]
    if len(args) > 1 or not root.is_dir() or value not in MODES:
        print("usage: check_exercises.py [repo-root]", file=sys.stderr)
        print("AGUI_LAB_EXERCISES is unset, stub, solved or turn", file=sys.stderr)
        return 2
    root = root.resolve()
    mode = MODES[value]

    exercises = root / "exercises"
    folders = sorted(
        path
        for path in exercises.glob("*")
        if path.is_dir() and not path.name.startswith((".", "__"))
    )
    findings = [] if folders else ["exercises: no exercises found"]
    total = 0
    for folder in folders:
        where = folder.relative_to(root).as_posix()
        results = run_folder(root, folder)
        if not results:
            findings.append(f"{where}: no tests")
        for name, state, message in results:
            label = f"{where}::{name}" if name else where
            total += 1
            if mode == "turn":
                print(f"{label}: {state}")
            elif problem := finding(mode, state, message):
                findings.append(f"{label}: {problem}")

    for line in findings:
        print(line)
    if any(line.endswith(PASSED_ON_STUB) for line in findings):
        print(TURN_HINT)
    if mode == "turn":
        return 0
    if findings:
        return 1
    expected = "pass" if mode == "solved" else "fail against their stubs (expected on main)"
    print(f"check_exercises: {total} exercise tests {expected}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
