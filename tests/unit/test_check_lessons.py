"""C5: G4 runs run blocks, matches expect blocks, and fails on a missing section or wrong output."""

import os
import select
from pathlib import Path

import pytest

from tools import check_lessons

ROOT = Path(__file__).resolve().parents[2]
NINE = (
    "Goal",
    "Predict",
    "Run",
    "Read the trace",
    "Read the source",
    "Experiments",
    "Your turn",
    "Check yourself",
    "Answers",
)


def sections(names: tuple[str, ...] = NINE) -> str:
    return "".join(f"## {name}\n\ntext\n\n" for name in names)


def block(cmd: str, expect: str | None = None) -> str:
    out = f"<!-- run -->\n```console\n{cmd}\n```\n"
    if expect is not None:
        out += f"<!-- expect -->\n```text\n{expect}\n```\n"
    return out


def run_on(root: Path, text: str) -> list[str]:
    (root / "docs" / "lessons").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "lessons" / "01-x.md").write_text(text, encoding="utf-8")
    return check_lessons.check(root, 0)[1]


def test_run_block_passes_when_the_expect_block_is_in_the_output(tmp_path: Path) -> None:
    body = block("$ echo 'a b c' >&2\n$ echo d", "b c")
    assert run_on(tmp_path, sections() + body) == []


def test_run_block_runs_in_the_repo_root(tmp_path: Path) -> None:
    (tmp_path / "marker").write_text("here\n", encoding="utf-8")
    assert run_on(tmp_path, sections() + block("cat marker", "here")) == []


def test_wrong_output_fails(tmp_path: Path) -> None:
    errors = run_on(tmp_path, sections() + block("echo hello", "goodbye"))
    assert len(errors) == 1 and "expected output not found" in errors[0]


@pytest.mark.parametrize("cmd", ["$ false\n$ echo ok", "cat no-such-file | wc -l"])
def test_failing_command_or_pipeline_stage_fails(tmp_path: Path, cmd: str) -> None:
    errors = run_on(tmp_path, sections() + block(cmd))
    assert len(errors) == 1 and "exited 1" in errors[0]


def test_unmarked_block_is_not_run(tmp_path: Path) -> None:
    assert run_on(tmp_path, sections() + "```console\nexit 1\n```\n") == []


@pytest.mark.parametrize("name", NINE)
def test_missing_section_fails(tmp_path: Path, name: str) -> None:
    errors = run_on(tmp_path, sections(tuple(n for n in NINE if n != name)))
    assert errors == [f"docs/lessons/01-x.md: missing section '{name}'"]


def test_sections_out_of_order_fail(tmp_path: Path) -> None:
    swapped = NINE[:6] + (NINE[7], NINE[6], NINE[8])
    errors = run_on(tmp_path, sections(swapped))
    assert len(errors) == 1 and "out of order" in errors[0]


def test_headings_inside_a_fence_do_not_count(tmp_path: Path) -> None:
    errors = run_on(tmp_path, "~~~markdown\n```\n" + sections() + "~~~\n")
    assert len(errors) == len(NINE)


def test_background_child_of_a_block_is_killed(tmp_path: Path) -> None:
    errors = run_on(tmp_path, sections() + block("tail -f /dev/null &\necho $! > child.pid"))
    assert errors == []
    try:
        fd = os.pidfd_open(int((tmp_path / "child.pid").read_text()))
    except ProcessLookupError:
        return  # already reaped
    try:
        assert select.select([fd], [], [], 10)[0], "the block's background child is still alive"
    finally:
        os.close(fd)


def test_block_that_never_ends_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(check_lessons, "TIMEOUT_S", 1)
    errors = run_on(tmp_path, sections() + block("tail -f /dev/null"))
    assert len(errors) == 1 and "timed out" in errors[0]


def test_zero_lessons_passes_by_default(tmp_path: Path) -> None:
    assert check_lessons.main([str(tmp_path)]) == 0
    assert check_lessons.main(["--min-lessons", "1", str(tmp_path)]) == 1


def test_findings_exit_1_and_usage_errors_exit_2(tmp_path: Path) -> None:
    run_on(tmp_path, "no sections\n")
    assert check_lessons.main([str(tmp_path)]) == 1
    for argv in (["--bogus"], [str(tmp_path / "nope")]):
        with pytest.raises(SystemExit) as exc:
            check_lessons.main(argv)
        assert exc.value.code == 2


def test_lesson_template_has_the_sections_and_its_block_runs(tmp_path: Path) -> None:
    template = (ROOT / "docs" / "lesson-template.md").read_text(encoding="utf-8")
    assert list(check_lessons.BLOCK.finditer(template))
    assert run_on(tmp_path, template) == []


FALSE = "```console\nfalse\n```\n"
ECHO = block("echo hello")


@pytest.mark.parametrize(
    "body",
    [
        "<!-- run -->\n\n" + FALSE,
        "<!--run-->\n" + FALSE,
        "<!-- Run -->\n" + FALSE,
        "<!-- run -->\n```bash\nfalse\n```\n",
        "- item\n\n  <!-- run -->\n  ```console\n  false\n  ```\n",
        "``` `not` a fence ```\n<!-- run -->\n\n" + FALSE,
        ECHO + "<!-- expect -->\n\n```text\nbye\n```\n",
        ECHO + "<!-- expect -->\n```\nbye\n```\n",
        ECHO + "It prints:\n\n<!-- expect -->\n```text\nbye\n```\n",
        ECHO + "<!-- expected -->\n```text\nbye\n```\n",
    ],
)
def test_malformed_block_is_a_finding_with_its_line(tmp_path: Path, body: str) -> None:
    text = sections() + body
    marker = max(i for i, line in enumerate(text.split("\n"), 1) if "<!--" in line)
    errors = run_on(tmp_path, text)
    assert len(errors) == 1
    assert errors[0].startswith(f"docs/lessons/01-x.md:{marker}: ")
    assert "not part of a runnable block" in errors[0]


def test_markers_shown_as_code_are_not_findings(tmp_path: Path) -> None:
    body = "Mark it `<!-- run -->`.\n\n~~~markdown\n<!-- run -->\n\n<!-- expect -->\n~~~\n"
    assert run_on(tmp_path, sections() + body) == []
