"""C12: `first_fatal` against upstream's conformance streams at the pin, plus three of the lab's.

Each upstream test replays one stream file. Whether it must be rejected is upstream's own
`expect.outcome`. The tests named `test_lab_*` replay streams written by this lab, not upstream,
each under the spec line that says it must be rejected. Only rejected or not is compared, never the
wording of the reason.
"""

import json
from pathlib import Path

from lifecycle import first_fatal

STREAMS = "vendor/ag-ui/spec/1.0/conformance/streams"


def judge(name: str, where: str, events: list[dict[str, object]], rejected: bool) -> None:
    __tracebackhide__ = True
    reason = first_fatal(events)
    if not rejected:
        assert reason is None, (
            f"{name}: this stream is accepted, but first_fatal returned {reason!r}. Open {where}"
        )
        return
    assert reason is not None, (
        f"{name}: this stream must be rejected, but first_fatal returned None. Open {where}"
    )
    assert isinstance(reason, str) and reason.strip() and reason.splitlines() == [reason], (
        f"{name}: the reason must be one non-empty line, not {reason!r}. Open {where}"
    )


def check(name: str) -> None:
    __tracebackhide__ = True
    where = f"{STREAMS}/{name}.json"
    fixture = json.loads((Path(__file__).parents[2] / where).read_text(encoding="utf-8"))
    outcome = fixture["expect"]["outcome"]
    assert outcome in ("completed", "failed"), f"{name}: unknown outcome {outcome!r} in {where}"
    judge(name, where, fixture["stream"], outcome == "failed")


def lab_rejects(name: str, *events: dict[str, object]) -> None:
    __tracebackhide__ = True
    where = "exercises/01-wire/test_lifecycle.py (a stream of this lab's, not upstream's)"
    judge(name, where, list(events), rejected=True)


def run_started() -> dict[str, object]:
    return {"type": "RUN_STARTED", "threadId": "t-lab", "runId": "r-lab"}


def text(kind: str) -> dict[str, object]:
    event: dict[str, object] = {"type": f"TEXT_MESSAGE_{kind}", "messageId": "m-lab"}
    if kind == "CONTENT":
        event["delta"] = "lab"
    return event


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


def test_raw_and_custom_pass_through() -> None:
    check("raw-and-custom-pass-through")


def test_reopen_closed_message_appends() -> None:
    check("reopen-closed-message-appends")


def test_run_error_first_run_continues() -> None:
    check("run-error-first-run-continues")


def test_run_error_then_new_run_continues() -> None:
    check("run-error-then-new-run-continues")


def test_two_sequential_runs_accumulate() -> None:
    check("two-sequential-runs-accumulate")


# Lab streams from here on.


# `vendor:docs/spec/1.0/events/text-messages.mdx:113` "is a malformed sequence"
def test_lab_start_of_an_open_message_fatal() -> None:
    lab_rejects("lab-start-of-an-open-message", run_started(), text("START"), text("START"))


# `vendor:docs/spec/1.0/events/text-messages.mdx:113` "is a malformed sequence"
def test_lab_end_of_an_unopened_message_fatal() -> None:
    finished: dict[str, object] = {"type": "RUN_FINISHED", "threadId": "t-lab", "runId": "r-lab"}
    lab_rejects("lab-end-of-an-unopened-message", run_started(), text("END"), finished)


# `vendor:docs/spec/1.0/events/lifecycle.mdx:188` "arrives after a run has closed"
def test_lab_second_run_error_fatal() -> None:
    error: dict[str, object] = {"type": "RUN_ERROR", "message": "lab"}
    lab_rejects("lab-second-run-error", run_started(), error, dict(error))
