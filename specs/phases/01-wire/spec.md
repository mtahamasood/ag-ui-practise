# Phase 1: the wire

Status: closed 2026-12-27 (spec approved by the owner 2026-12-27; exercise 00 waived)

## Objective

Lesson 01 has the owner record one real AG-UI run, the request and every event that comes
back, and read it line by line. From that run they can explain:

- what the client sends (`RunAgentInput` in an HTTP POST)
- how events come back (an SSE stream, one JSON event per `data:` line)
- how a run is shaped (`RUN_STARTED` → message events → `RUN_FINISHED`)
- what a truncated run looks like.

They then write a checker for the run-lifecycle and text-message ordering rules, and test it
against upstream's conformance streams.

## Scope

**In:**

- The tap: a recording HTTP reverse proxy in front of the subject server.
- The viewer: `python3 -m tap.show`, with its options and the `--explain` check.
- `scripts/record.sh`.
- Run fixtures.
- The fault option `--cut-after N`, which ends the stream to the client after N events.
- Lesson 01 and walkthrough 01, and exercise 01 with its reference answer.
- The first walk of the README's set-up section.

**Out:**

- Schema validation and the full `check` command (phase 2).
- Our own producer (phase 2) and consumer (phase 3).
- Tool semantics beyond what the starter's tool fixture shows (phase 4).
- The protobuf binding (phase 7).
- Any client written against an SDK.

## Decisions

- **P1-D1 The subject runs on a private Unix socket.**
  - `record.sh` starts the starter with
    `uvicorn example_server:app --uds <run dir>/subject.sock`, in a directory that is mode
    0700, from `.venv-subject/`.
  - The tap listens on `127.0.0.1`, port 0, and prints the port it bound on its first
    stdout line.
  - Nothing listens on a network interface.

  Reason: this is the sister repo's phase 7 pattern. It avoids port races, and nothing is
  exposed.
- **P1-D2 The tap is stdlib Python, ported from the sister's HTTP mode.**
  - It is ported from `mcps-practise` `tap/http.py` at `01ed03a`.
  - It forwards the request and the response byte for byte.
  - It writes `runs/<timestamp>-<name>/trace.jsonl`, one record per line. Every record
    carries `seq`, `t_ns` and `dir`, where `dir` is `c2s`, `s2c` or `tap`:
    - `c2s request`: the method, path, headers and body text.
    - `s2c response`: the status and headers.
    - `s2c chunk`: the bytes exactly as read, as text, or as `b64` when they are not UTF-8.
    - `tap` events: `start` (with the pin), `upstream-closed`, `client-closed` and `cut`.
  - Credential headers (mission law 2) are dropped when they are captured, and the record
    lists only their names under `dropped`.
  - The tap records chunks, not events. Turning chunks into events is the viewer's job, and
    the lesson's.
- **P1-D3 The viewer teaches the framing.**
  - `python3 -m tap.show <trace>` prints the request on one line. It then prints one line per
    SSE event: the seq of the chunk that completed it, the time, the type, and the key ids.
    It marks a chunk that held several events or an event split across chunks.
  - After the last event it prints a run summary: either `complete` or
    `truncated (stream ended without RUN_FINISHED or RUN_ERROR)`.
  - IDs (`threadId`, `runId`, `messageId`, `toolCallId`) are normalised by order of first
    appearance, to `t1`, `r1`, `m1`, `tc1`. `--real-ids` turns that off.
  - `--full` prints each event's JSON, and `--raw` prints the chunks with `\n` made visible.
  - Ignored fields such as `event:`, `id:`, `retry:` and comment lines are shown, and the
    viewer says that they are ignored (spec, http-sse binding).
- **P1-D4 `--explain` uses event identity, not position.**
  - Each note in a walkthrough is keyed by the event type and its normalised id, plus an
    occurrence number (`TEXT_MESSAGE_CONTENT m1 #2`), or by `*` for every occurrence.
  - `tap.show --explain <file>#<section>` prints each event with its note. It fails on an
    event with no note, and on a note that matches no event.

  Reason: this is the sister's L5. Notes fit every fresh trace, whatever its timing or
  chunking.
- **P1-D5 Fixtures are inputs, never outputs.**
  - Each file in `tests/fixtures/runs/` holds
    `{"runs": [{"path", "headers", "body"}]}`. A list is used so that phase 4 can chain runs.
  - Phase 1 ships these:
    - `hello.json`: `/agentic_chat` with one user message.
    - `frontend-tool.json`: the starter's `"tool"` branch.
    - `backend-tool.json`: the `"backend_tool"` branch.
    - `bad-input.json`: `runId` missing, so the request is rejected before any stream starts.
  - `scripts/record.sh <fixture> [name] [--cut-after N]` prints the trace path and a
    `read it:` line, like the sister's.
- **P1-D6 Exercise 01 is `first_fatal(events) -> str | None`.**
  - `exercises/01-wire/lifecycle.py` returns a one-line reason for the first event that
    breaks a run-lifecycle or text-message rule, or `None` when the stream is legal. The
    rules come from `docs/spec/1.0/events/lifecycle.mdx`, `events/text-messages.mdx` and
    `basic/patterns/streaming.mdx`, all under `vendor/ag-ui/`.
  - Only `RUN_*` and `TEXT_MESSAGE_START/CONTENT/END` are in scope. Every other type is
    ignored.
  - The tests load every conformance stream whose rules fall in that scope, about 10 to 15
    of them, from the pin, and assert only fatal against not-fatal, never the error text.
    Examples are `nested-run-started-fatal`, `event-after-run-finished-fatal`,
    `content-without-start-fatal`, `run-error-first-run-continues` and
    `conformant-run-is-quiet`.
  - The builder picks the list, and each test names the stream it reads.
  - Target: under an hour.

## Build order (a vertical slice first)

1. The slice: `record.sh tests/fixtures/runs/hello.json` against the real starter produces a
   trace, and `tap.show` prints its events and `complete`. An e2e test covers it.
2. Widen the tap: byte faithfulness, dropped credentials, the `tap` events and
   `--cut-after`.
3. Widen the viewer: `--full`, `--raw`, framing marks, normalised ids and `--explain`.
4. The other three fixtures, and their e2e tests.
5. Walkthrough 01, with notes for every event of all four fixtures, then lesson 01, then the
   README's *Start here* and *Record and read a trace* sections.
6. Exercise 01: the stub, tests that fail on the stub, and the reference answer on
   `solutions`.

## Checks

| Id | Claim | Named check |
| --- | --- | --- |
| C1 | Bootstrap syncs `.venv-subject/` from the starter's own lock with `--frozen`, and the subject starts on a Unix socket in a directory with mode 0700. | `tests/e2e/test_record.py::test_subject_on_private_socket` |
| C2 | The tap forwards request and response bytes unchanged. The test sends through the tap and directly, then compares. | `tests/unit/test_tap.py::test_bytes_unchanged` |
| C3 | Every record has `seq` (increasing from 0), `t_ns` and `dir`, and the chunks joined together equal the response body. | `tests/unit/test_tap.py::test_record_shape` |
| C4 | Credential headers are absent from the trace bytes, and their names appear under `dropped`. | `tests/unit/test_tap.py::test_credentials_dropped` |
| C5 | The tap binds only `127.0.0.1` and reports its port on its first line. | `tests/unit/test_tap.py::test_loopback_only` |
| C6 | The viewer splits SSE correctly: one event split across chunks, several events in one chunk, comments, `event:` and `id:` lines ignored, LF framing. | `tests/unit/test_show.py::test_sse_framing` |
| C7 | The run summary reports `complete` or `truncated`. `--cut-after 2` produces `truncated`. | `tests/e2e/test_record.py::test_cut_is_truncated` |
| C8 | IDs are normalised in order of first appearance, and `--real-ids` shows them unchanged. | `tests/unit/test_show.py::test_id_normalisation` |
| C9 | `--explain` fails on an event with no note and on a note with no event, and passes on walkthrough 01 for fresh traces of all four fixtures. | `tests/unit/test_show.py::test_explain_strict`, `tests/e2e/test_record.py::test_walkthrough_01_explains` |
| C10 | `bad-input.json` gets an HTTP 4xx, and no SSE stream. | `tests/e2e/test_record.py::test_bad_input_rejected` |
| C11 | Lesson 01 has every section, and its runnable blocks pass G4. Its citations pass G5. | `tools/check_lessons.py`, `tools/check_citations.py` |
| C12 | Exercise 01's tests fail on the stub and pass on the reference answer. | `exercises/01-wire/test_lifecycle.py`, and CI on `solutions` |
| C13 | No e2e test waits with `sleep`. Readiness is read from the process's output. | `tests/unit/test_no_sleep.py` |

## Lesson 01 outline

- **Goal:** one run, from the request to its last event.
- **Predict:**
  - How many HTTP requests and responses does one run take?
  - How does the client know the run is over?
  - Is one SSE event always one network read?
  - What happens when `runId` is missing?
- **Run:** record `hello.json`.
- **Read the trace:** the request line, `RunAgentInput`'s members, the `text/event-stream`
  response, the `RUN_STARTED` → `TEXT_MESSAGE_START/CONTENT×n/END` → `RUN_FINISHED` timeline,
  and the framing marks.
- **Read the source:** one tour through the starter's `agentic_chat.py` and the Python SDK's
  `EventEncoder`, with checked citations.
- **Experiments:**
  - `frontend-tool.json` and `backend-tool.json`, which preview phase 4.
  - `bad-input.json`: rejected before any stream starts.
  - `--cut-after 3`: a truncated run.
  - `--raw` on the chunk boundaries.
- **Your turn:** exercise 01.
- **Check yourself**, then *Answers* at the end.

## Your turn (exercise 01)

Write `first_fatal` (P1-D6). Then run `scripts/your-turn.sh 01` until it is green. The
phase 2 build waits for this.

## Close

- Build: `global-builder` on Sonnet, effort medium, on `phase-01-wire`, with tests first.
- Review: one round by `global-adversarial-reviewer` on Opus, effort high, over the tap and
  the viewer. Budget: at most 1/3 of the build's effort.
- Learner walk: `global-newcomer-walker` on Sonnet, effort medium, in a clean clone.
  - It covers the README set-up and lesson 01, as a persona who knows JSON, a terminal and
    Python, and nothing about SSE or AG-UI.
  - It writes its predictions to a file before running.
  - Its findings list goes in `audits/learner-walk-01.md`, and its log stays local.
- Close: CI green with its run id recorded, tag `lesson-01`, a `CHANGELOG.md` entry, and a
  line in `specs/progress.md`.

## Result

Status: closed 2026-12-27, tag `lesson-01`. CI runs: `main` 52029279163, `solutions` 52029279110
(both green)

- **Build:** four `global-builder` agents on Sonnet in parallel worktrees, then a fifth for the
  lesson, from one interface sheet.
- **Review:** one round, `global-adversarial-reviewer` on Opus, effort high, over the tap, viewer
  and recorder: 0 blockers, 3 majors, 14 minors. The majors are fixed, with tests:
  - A malformed credential header in a fixture reached stderr in a traceback.
  - A crashed subject was shown as rejected input.
  - A trace with two runs got a wrong verdict.
- **Found at the close:** the gate failed once on an intermittent test. The cause was real: the
  tap discarded an answer that the subject sent before reading the whole request. Fixed, with a
  test that does not depend on timing.
- **Learner walk:** `audits/learner-walk-01.md`. The walker could explain all four points of the
  objective, and passed exercise 01.
- **Gate time:** 72 s on the owner's machine, with other work running.

Exercise 00 was waived, not passed: on 2026-12-27 the owner asked for two agents to walk it as
stand-ins, for their feedback to be used, and for the work to proceed without waiting. Both
agents passed. That tested the exercise, not the owner, so it stays theirs to do.

Departures from this spec, decided by the controller under the owner's instruction to decide
high-confidence, low-risk points and log them:

- **The subject's socket is in a private temporary directory (mode 0700)**, not the run
  directory. Reason: a socket path is limited to about 107 bytes, and clone paths can be longer.
- **Bootstrap refuses Python 3.15 and newer**, and installs third-party packages for the subject
  from wheels only. Reason: the starter's lock has no 3.15 wheels, and the source build that
  followed fetched a Rust toolchain into the user's cache (law 3).
- **Exercise 01 has lab-written streams beside upstream's.** Reason: the walk showed that
  upstream has no stream for some of the rules in scope.
- **The trace has a `no-response` record**, and `upstream-closed` says whether the end was clean.
  Reason: a failure of the subject must not look like its answer.
- **The recorder and viewer refuse more than one run** for now. Phase 4 lifts that.

Accepted limits:

- A chunked request body gets a 411 and leaves no record. No client in this lab sends one.
- The tap's own read buffer can split a large block, so a `[split]` mark is not always the
  network's doing. The lesson says so.
- JSON nested about 1,000 levels deep gives a traceback in the viewer.
- An HTTP 200 with a content type other than `text/event-stream` is shown as rejected.
- Under `--full`, the request's message in `hello` is numbered `m2` and the reply `m1`.
- The names of upstream's streams give away whether they are fatal.
