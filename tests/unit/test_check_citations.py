"""C6: G5 resolves a good vendor: citation and fails on each way one can be wrong."""

from pathlib import Path

import pytest

from tools import check_citations

ROOT = Path(__file__).resolve().parents[2]
UPSTREAM = 'alpha\n  "RUN_STARTED": {\nbeta\n'


def cite(path: str, line: int, fragment: str, root: str = "vendor") -> str:
    # Built by concatenation so that no scanner reads this file's samples as real citations.
    return "`" + f"{root}:{path}:{line}" + f'` "{fragment}"'


def make_repo(tmp: Path, doc: str) -> Path:
    (tmp / "vendor" / "ag-ui" / "spec").mkdir(parents=True)
    (tmp / "vendor" / "ag-ui" / "spec" / "s.json").write_text(UPSTREAM, encoding="utf-8")
    (tmp / "docs").mkdir()
    (tmp / "docs" / "x.md").write_text(doc, encoding="utf-8")
    return tmp


def errors_for(tmp: Path, doc: str) -> list[str]:
    return check_citations.check(make_repo(tmp, doc))[1]


def test_good_citation_resolves_and_is_counted(tmp_path: Path) -> None:
    root = make_repo(tmp_path, cite("spec/s.json", 2, '\\"RUN_STARTED\\": {'))
    assert check_citations.check(root) == (1, [])


@pytest.mark.parametrize(
    ("line", "word"), [(1, "not on line"), (3, "not on line"), (4, "past the end")]
)
def test_wrong_line_fails(tmp_path: Path, line: int, word: str) -> None:
    errors = errors_for(tmp_path, cite("spec/s.json", line, "RUN_STARTED"))
    assert len(errors) == 1 and word in errors[0]


def test_short_fragment_fails(tmp_path: Path) -> None:
    errors = errors_for(tmp_path, cite("spec/s.json", 1, "alpha"))
    assert len(errors) == 1 and "at least 6" in errors[0]


def test_missing_file_fails(tmp_path: Path) -> None:
    errors = errors_for(tmp_path, cite("spec/nope.json", 1, "RUN_STARTED"))
    assert len(errors) == 1 and "does not exist" in errors[0]


@pytest.mark.parametrize("path", ["../../docs/x.md", "{abs}", "link/x.md"])
def test_path_escaping_the_pin_fails(tmp_path: Path, path: str) -> None:
    root = make_repo(tmp_path, "")
    (root / "vendor" / "ag-ui" / "link").symlink_to(root / "docs")
    # An absolute path is refused even when it points inside the pin.
    path = path.replace("{abs}", str(root / "vendor" / "ag-ui" / "spec" / "s.json"))
    (root / "docs" / "x.md").write_text(cite(path, 1, "nowhere-at-all"), encoding="utf-8")
    errors = check_citations.check(root)[1]
    assert len(errors) == 1 and "outside vendor/ag-ui" in errors[0]


def test_unknown_root_fails(tmp_path: Path) -> None:
    errors = errors_for(tmp_path, cite("spec/s.json", 2, "RUN_STARTED", root="spec"))
    assert len(errors) == 1 and "unknown root" in errors[0]


@pytest.mark.parametrize(
    "name",
    ["README.md", "docs/a/b.md", "tap/t.py", "agents/a.py", "clients/c.ts", "exercises/00/R.md"],
)
def test_scanned_places(tmp_path: Path, name: str) -> None:
    root = make_repo(tmp_path, "")
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(cite("spec/s.json", 1, "RUN_STARTED"), encoding="utf-8")
    errors = check_citations.check(root)[1]
    assert len(errors) == 1 and errors[0].startswith(f"{name}: ")


def test_binary_file_is_skipped_and_undecodable_text_is_a_finding(tmp_path: Path) -> None:
    root = make_repo(tmp_path, "")
    (root / "docs" / "img.png").write_bytes(b"\x89PNG\x00\xff")
    (root / "docs" / "latin.md").write_bytes(b"caf\xe9\n")
    errors = check_citations.check(root)[1]
    assert len(errors) == 1 and errors[0].startswith("docs/latin.md: not valid UTF-8")


def test_pin_not_checked_out_is_one_clear_finding(tmp_path: Path) -> None:
    (tmp_path / "vendor" / "ag-ui").mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    assert check_citations.check(tmp_path) == (0, [])
    two = cite("spec/s.json", 2, "RUN_STARTED") * 2
    (tmp_path / "docs" / "x.md").write_text(two, encoding="utf-8")
    errors = check_citations.check(tmp_path)[1]
    assert len(errors) == 1 and "not checked out" in errors[0]


def test_main_exit_codes(tmp_path: Path) -> None:
    root = make_repo(tmp_path, "")
    assert check_citations.main([str(root)]) == 0
    (root / "docs" / "x.md").write_text(cite("spec/s.json", 1, "RUN_STARTED"), encoding="utf-8")
    assert check_citations.main([str(root)]) == 1
    with pytest.raises(SystemExit) as exc:
        check_citations.main([str(root / "nope")])
    assert exc.value.code == 2


def test_lesson_template_cites_a_real_line() -> None:
    template = ROOT / "docs" / "lesson-template.md"
    count, errors = check_citations.check_text(ROOT, template.name, template.read_text("utf-8"))
    assert count >= 1 and errors == []


def span(body: str) -> str:
    return "`" + body + "`"


GOOD = span("vendor:" + "spec/s.json:2")


@pytest.mark.parametrize(
    "bad",
    [
        span("vendor:" + "spec/s.json:999999"),
        span("vendor:" + "spec/s.json:1-3") + ' "RUN_STARTED"',
        span("vendor:" + "spec/nope.json") + ' "RUN_STARTED"',
        span("vendor:" + "spec/a b.json:2") + ' "RUN_STARTED"',
        GOOD + " \u201cRUN_STARTED\u201d",
        GOOD + " " + span("RUN_STARTED"),
        GOOD + ', "RUN_STARTED"',
        "**" + GOOD + '** "RUN_STARTED"',
        GOOD + '\n\n"RUN_STARTED"',
        "`" + GOOD + '` "RUN_STARTED"',
        "`vendor:" + 'spec/s.json:2 "RUN_STARTED"',
    ],
)
@pytest.mark.parametrize("pinned", [True, False])
def test_malformed_citation_is_a_finding_with_its_line(
    tmp_path: Path, bad: str, pinned: bool
) -> None:
    root = make_repo(tmp_path, "intro\n" + bad + "\n")
    if not pinned:
        (root / "vendor" / "ag-ui" / "spec" / "s.json").unlink()
        (root / "vendor" / "ag-ui" / "spec").rmdir()
    total, errors = check_citations.check(root)
    assert total == 0 and len(errors) == 1
    assert errors[0].startswith("docs/x.md:2: ") and "malformed citation" in errors[0]


@pytest.mark.parametrize("lead", ["\n", "\n> ", "\n    # ", "\r\n// ", "\n * "])
def test_citation_wrapped_in_a_comment_or_quote_is_checked(tmp_path: Path, lead: str) -> None:
    root = make_repo(tmp_path, f'# {GOOD}{lead}"RUN_STARTED"\n')
    assert check_citations.check(root) == (1, [])
    (root / "docs" / "x.md").write_text(f'# {GOOD}{lead}"NOT_THERE"\n', encoding="utf-8")
    errors = check_citations.check(root)[1]
    assert len(errors) == 1 and "not on line" in errors[0]


def test_bare_root_name_and_placeholder_spelling_are_not_citations(tmp_path: Path) -> None:
    doc = f"The {span('vendor:')} root: {span('<root>:<path>:<line>')} \"fragment\"\n"
    assert check_citations.check(make_repo(tmp_path, doc)) == (0, [])
