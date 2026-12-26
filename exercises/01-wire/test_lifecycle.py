"""C12: `first_fatal` against upstream's conformance streams at the pin.

Each test replays one stream file. Whether it must be rejected is upstream's own `expect.outcome`;
only that is compared, never the wording of the reason.
"""

import json
from pathlib import Path

from lifecycle import first_fatal

STREAMS = "vendor/ag-ui/spec/1.0/conformance/streams"


def check(name: str) -> None:
    __tracebackhide__ = True
    where = f"{STREAMS}/{name}.json"
    fixture = json.loads((Path(__file__).parents[2] / where).read_text(encoding="utf-8"))
    outcome = fixture["expect"]["outcome"]
    assert outcome in ("completed", "failed"), f"{name}: unknown outcome {outcome!r} in {where}"
    reason = first_fatal(fixture["stream"])
    if outcome == "completed":
        assert reason is None, (
            f"{name}: upstream accepts this stream, but first_fatal returned {reason!r}. "
            f"Open {where}"
        )
        return
    assert reason is not None, (
        f"{name}: upstream rejects this stream, but first_fatal returned None. Open {where}"
    )
    assert isinstance(reason, str) and reason.strip() and reason.splitlines() == [reason], (
        f"{name}: the reason must be one non-empty line, not {reason!r}. Open {where}"
    )


def test_conformant_run_is_quiet() -> None:
    check("conformant-run-is-quiet")


def test_content_without_start_fatal() -> None:
    check("content-without-start-fatal")


def test_event_after_run_finished_fatal() -> None:
    check("event-after-run-finished-fatal")


def test_first_event_not_run_started_fatal() -> None:
    check("first-event-not-run-started-fatal")


def test_late_run_error_after_finished_run_continues() -> None:
    check("late-run-error-after-finished-run-continues")


def test_nested_run_started_fatal() -> None:
    check("nested-run-started-fatal")


def test_open_message_at_run_finished_fatal() -> None:
    check("open-message-at-run-finished-fatal")


def test_reopen_closed_message_appends() -> None:
    check("reopen-closed-message-appends")


def test_run_error_first_run_continues() -> None:
    check("run-error-first-run-continues")


def test_run_error_then_new_run_continues() -> None:
    check("run-error-then-new-run-continues")


def test_two_sequential_runs_accumulate() -> None:
    check("two-sequential-runs-accumulate")
