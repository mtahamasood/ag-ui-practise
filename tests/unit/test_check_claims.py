"""C8: G8 fails on a check row that names a missing test."""

from pathlib import Path

import pytest

from tools import check_claims

TEST_FILE = (
    "def test_fn() -> None:\n    pass\n\n\n"
    "class TestFoo:\n    def test_bar(self) -> None:\n        pass\n"
)


def make_repo(root: Path, *cells: str, phase: str = "00-demo") -> Path:
    rows = "".join(f"| C{n} | a claim | {cell} |\n" for n, cell in enumerate(cells, 1))
    spec = f"# Phase\n\n## Checks\n\n| Id | Claim | Named check |\n| --- | --- | --- |\n{rows}"
    (root / "specs" / "phases" / phase).mkdir(parents=True, exist_ok=True)
    (root / "specs" / "phases" / phase / "spec.md").write_text(
        spec + "\n## Close\n\n| not | a | row |\n", encoding="utf-8"
    )
    (root / "tests").mkdir(exist_ok=True)
    (root / "tests" / "test_foo.py").write_text(TEST_FILE, encoding="utf-8")
    return root


def test_row_naming_a_missing_test_fails(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        "`tests/test_foo.py`",
        "`tests/test_nope.py`",
        "`tests/test_foo.py::test_nope`",
        "`tests/test_foo.py::TestFoo::test_nope`",
        "`tests/test_foo.py::TestNope::test_bar`",
        "`tests/test_foo.py::test_bar`",
    )
    errors = check_claims.check(root)
    assert [e.split(":")[1].split()[-1] for e in errors] == ["C2", "C3", "C4", "C5", "C6"]


def test_existing_checks_pass(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        "`tests/test_foo.py::test_fn`, `tests/test_foo.py::TestFoo::test_bar`",
        "`tests/test_foo.py`, and CI on `solutions`",
    )
    assert check_claims.check(root) == []


@pytest.mark.parametrize("cell", ["see the walkthrough", "CI on `solutions`"])
def test_row_naming_no_check_fails(tmp_path: Path, cell: str) -> None:
    errors = check_claims.check(make_repo(tmp_path, cell))
    assert len(errors) == 1 and "names no check" in errors[0]


def test_path_outside_the_repo_fails(tmp_path: Path) -> None:
    (tmp_path / "outside.py").write_text("", encoding="utf-8")
    errors = check_claims.check(make_repo(tmp_path / "repo", "`../outside.py`"))
    assert len(errors) == 1 and "does not exist" in errors[0]


def test_phases_limits_and_unknown_phase_is_a_finding(tmp_path: Path) -> None:
    root = make_repo(tmp_path, "`tests/test_foo.py`")
    make_repo(root, "`tests/test_nope.py`", phase="01-later")
    assert check_claims.check(root, ["00"]) == []
    assert len(check_claims.check(root)) == 1
    errors = check_claims.check(root, ["00", "07"])
    assert errors == ["claims: phase 07: no such phase under specs/phases"]


def test_phase_without_a_checks_table_fails(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    errors = check_claims.check(root)
    assert len(errors) == 1 and "no Checks table" in errors[0]


def test_main_exit_codes(tmp_path: Path) -> None:
    root = make_repo(tmp_path / "repo", "`tests/test_foo.py`")
    assert check_claims.main(["--phases", "00", str(root)]) == 0
    assert check_claims.main(["--phases", "09", str(root)]) == 1
    with pytest.raises(SystemExit) as exc:
        check_claims.main([str(tmp_path)])
    assert exc.value.code == 2
