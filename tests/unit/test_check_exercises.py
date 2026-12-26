"""C7: G7 judges every exercise test against its stub, or against the answer."""

from pathlib import Path

import pytest

from tools.check_exercises import main

STUB = "def answer() -> int:\n    raise NotImplementedError\n"
SOLVED = "def answer() -> int:\n    return 42\n"
CHECK = "from mod_{n} import answer\n\n\ndef test_answer() -> None:\n    assert answer() == 42\n"


def exercise(root: Path, n: str, module: str, test: str | None = None) -> Path:
    folder = root / "exercises" / f"{n}-demo"
    folder.mkdir(parents=True)
    (folder / f"mod_{n}.py").write_text(module)
    (folder / f"test_{n}.py").write_text(test if test is not None else CHECK.format(n=n))
    return folder


def check(
    root: Path, mode: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> tuple[int, str]:
    monkeypatch.setenv("AGUI_LAB_EXERCISES", mode)
    code = main([str(root)])
    return code, capsys.readouterr().out


@pytest.mark.parametrize("mode", ["", "stub"])
def test_stub_mode_is_ok_when_every_test_fails_on_the_stub(
    mode: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", STUB)
    exercise(tmp_path, "01", STUB)
    code, out = check(tmp_path, mode, monkeypatch, capsys)
    assert code == 0, out


def test_stub_mode_flags_a_test_that_passes_against_the_stub(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    idle = "\n\ndef test_idle() -> None:\n    pass\n"
    exercise(tmp_path, "00", STUB, CHECK.format(n="00") + idle)
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 1
    assert "00-demo" in out and "test_idle" in out
    assert "test_answer" not in out


@pytest.mark.parametrize(
    "test",
    [
        # a failure that is not the stub's
        "def test_x() -> None:\n    open('no-such-schema.json')\n",
        # a setup error: missing fixture
        "def test_x(no_such_fixture: int) -> None:\n    pass\n",
        # a setup error that even raises the stub's exception
        "import pytest\n\n\n@pytest.fixture\ndef bad() -> None:\n"
        "    raise NotImplementedError\n\n\n"
        "def test_x(bad: None) -> None:\n    pass\n",
        # a collection error
        "import no_such_module\n\n\ndef test_x() -> None:\n    pass\n",
        # a skip
        "import pytest\n\n\ndef test_x() -> None:\n    pytest.skip('later')\n",
    ],
    ids=["other-failure", "missing-fixture", "fixture-raises", "collection", "skip"],
)
def test_an_error_is_not_a_fail(
    test: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exercise(tmp_path, "00", STUB, test)
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 1
    assert "00-demo" in out


def test_a_folder_without_tests_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", STUB)
    exercise(tmp_path, "01", STUB, "X = 1\n")
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 1
    assert "01-demo" in out and "no tests" in out


def test_no_exercises_is_a_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "exercises").mkdir()
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 1
    assert "no exercises" in out


def test_solved_mode_is_ok_when_every_test_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", SOLVED)
    code, out = check(tmp_path, "solved", monkeypatch, capsys)
    assert code == 0, out


def test_solved_mode_flags_a_test_that_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", STUB)
    code, out = check(tmp_path, "solved", monkeypatch, capsys)
    assert code == 1
    assert "test_answer" in out


def test_turn_mode_prints_results_and_enforces_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", SOLVED)
    exercise(tmp_path, "01", STUB)
    code, out = check(tmp_path, "turn", monkeypatch, capsys)
    assert code == 0
    assert "00-demo::test_answer: passed" in out
    assert "01-demo::test_answer: failed" in out


def test_an_unknown_mode_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", STUB)
    code, _ = check(tmp_path, "sovled", monkeypatch, capsys)
    assert code == 2


def test_leaves_no_bytecode_or_cache_in_the_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = exercise(tmp_path, "00", STUB)
    before = sorted(tmp_path.rglob("*"))
    check(tmp_path, "stub", monkeypatch, capsys)
    assert sorted(tmp_path.rglob("*")) == before, folder


@pytest.mark.parametrize(
    ("body", "hinted"),
    [("pass", True), ("open('no-such-schema.json')", False)],
    ids=["passes", "other-failure"],
)
def test_stub_mode_hints_at_turn_mode_only_when_a_test_passes(
    body: str,
    hinted: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exercise(tmp_path, "00", STUB, f"def test_x() -> None:\n    {body}\n")
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 1
    assert ("AGUI_LAB_EXERCISES=turn" in out) is hinted, out


def test_stub_success_says_the_failures_are_expected_on_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exercise(tmp_path, "00", STUB)
    code, out = check(tmp_path, "stub", monkeypatch, capsys)
    assert code == 0, out
    assert "expected on main" in out
