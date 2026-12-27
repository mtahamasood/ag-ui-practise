# Phase 2: raw producer

Status: spec written 2026-12-27, awaiting owner review. The build waits for exercise 01.

This spec names no run-lifecycle or text-message rule, only the pages that hold them, because
the owner reads it while exercise 01 is pending.

## Objective

The lab gets its own agent, written with no AG-UI library, and `check`, which judges any
recorded run. From lesson 02 the owner can explain:

- what a producer must do before, during and at the end of a stream
- every ordering rule for messages, steps and errors, with its place in the spec
- the difference between a stream a consumer must reject and a producer's fault that a consumer
  puts up with.

They then write a producer route of their own, record it, and have `check` judge it.

## Scope

**In:**

- `agents/serve.py`, the HTTP and SSE half of a producer, and `agents/raw.py`, its scripted
  routes.
- `check`: the schema for every event type, and the ordering rules for runs, messages and steps.
- The recorder starts our agent as well as the starter.
- The viewer shows a step's name.
- Lesson 02, walkthrough 02, and exercise 02 with its reference answer.

**Out:**

- Chunk events, expansion and message assembly (phase 3).
- The order of tool calls, interrupts, the cancelled outcome, and more than one request per
  recording (phase 4).
- Applying state or patches (phase 5).
- The order of reasoning and subagent events (phase 6).
- The protobuf binding (phase 7), and any model (phase 8).

## Decisions

- **P2-D1 One small server, and routes that are plain functions.**
  - A route is `Callable[[dict], Iterator[dict]]`: it takes the run input and yields events.
    An agent file holds a `ROUTES` dictionary from path to route.
  - `python3 -m agents.serve <agent file> --uds <socket>` serves that file's routes. It prints
    one ready line once it is listening.
  - It is stdlib only, and it never opens a network port.

  Reason: the protocol's order lives in the routes, where it can be read and tested without HTTP,
  and the owner's exercise is served in the same way as the lab's own agent.
- **P2-D2 The server owns the binding and never invents an event.**
  - It sends each event when the route yields it, as one `data:` line and a blank line, with LF.
    `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:26` "A producer MUST frame the stream with LF"
  - The body uses chunked transfer encoding, so a crash does not look like a clean end.
  - It takes the first event from the route before it sends the status. A route that raises
    before that gets a 500. One that raises later breaks the connection, and only the
    exception's type goes to stderr.

  Reason: a failure that the server turned into `RUN_ERROR` would hide the route's own duty.
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:45` "A failure after the stream opens travels in-stream"
- **P2-D3 Bad input is refused before the stream.**
  - The statuses are 400 (not JSON), 404 (no such route), 405 (not a POST) and 422 (malformed
    input). The binding asks only for an HTTP error status.
  - `agents/run_input.py` checks by hand that the required members are there, that all ten
    members and the items of its lists have the right JSON type, and that each message has an
    `id` and a `role`. Deeper content is not checked, which is an accepted limit.
    `vendor:docs/spec/1.0/basic/run-input.mdx:136` "is rejected before `RUN_STARTED`"
  - A member it does not know is not an error. It is named on stderr, and the run goes on.
    `vendor:docs/spec/1.0/basic/run-input.mdx:141` "Unrecognised members of the input are not malformed"

  Reason: this keeps the producer stdlib only. Its oracle is upstream's `RunAgentInput` fixtures.
- **P2-D4 The scripted routes use three event families: runs, text messages and steps.**
  - `/hello`: one message in several pieces, for the same request body as lesson 01.
  - `/steps`: overlapping steps, and two messages that interleave.
  - `/fails`: the work fails while a message is streaming, and the route reports it.
  - `/broken/step`, `/broken/value` and `/broken/extra`: one deliberate fault each, in a step's
    order, in a value's type and in a property the schema does not describe.
  - No route pauses.

  Reason: the starter shows no steps, failures or overlaps. The broken routes give `check`
  something to find, and leave exercise 01's rules alone.
- **P2-D5 `check` has two kinds of finding.**
  - `fatal`: a consumer must reject the stream. These are malformed known values and broken
    ordering rules.
    `vendor:docs/spec/1.0/basic/processing.mdx:20` "the consumer MUST fail the run"
  - `producer`: a consumer carries on, but a producer must not do it. These are:
    - an event type, property or union member that the schema does not describe
      `vendor:docs/spec/1.0/basic/processing.mdx:186` "A producer MUST NOT emit an event type"
    - ids that disagree with the request or with each other
      `vendor:docs/spec/1.0/basic/run-input.mdx:22` "each run's two boundary events MUST agree"
    - a missing version declaration
      `vendor:docs/spec/1.0/basic/versioning.mdx:122` "Declare the protocol version it speaks"
    - line endings other than LF.

  Reason: the schema is exact, so a plain valid-or-not answer would call a newer producer broken.
  The protocol does not.
- **P2-D6 How `check` works.**
  - `tap/rules.py` is the state machine: stdlib, pure, one event at a time. No event type is
    exempt from the run rules. A step is tracked by owner and name.
    `vendor:docs/spec/1.0/events/subagents.mdx:76` "Steps are per-owner"
  - `tap/check.py` is the schema half and the command line. It picks an event's definition by
    `type`, and a union's branch by its tag or its JSON type, so that a finding names one place
    and not 31 failed alternatives. `jsonschema` moves from the dev group to the project's
    dependencies (`tech-stack.md`).
  - `judge(events, request=None)` returns the findings and the families whose order was not
    checked. The tests and exercise 02 call it.
  - Every finding has the event's `seq` or index, its type, its kind, one line of reason, and a
    `vendor:` citation that G5 checks.
- **P2-D7 The command is `scripts/check.sh <file>`.**
  - A `.jsonl` file is a trace. A `.json` file is a list of events, or an object with a `stream`
    list, which is the shape of upstream's conformance files.
  - It exits 0 when there are no findings and the run ended, 1 on a finding or a truncated
    stream, and 2 when there is nothing to judge (usage, an unreadable file, or a rejected
    request).
  - It always says what it did not check, for example `order not checked: TOOL_CALL (phase 4)`.
- **P2-D8 The viewer describes and `check` judges.**
  - `check` reads traces through the viewer's `load` and `read_stream`, so both see the same
    events. The viewer never imports `check`, and stays stdlib.
  - `record.sh` prints a `check it:` line after `read it:`.
- **P2-D9 The conformance streams are the oracle for `fatal` only.** They test consumers, not
  producers.
  `vendor:spec/1.0/conformance/README.md:241` "These fixtures test consumers"
  All 68 files are replayed, and only fatal against not fatal is compared. A test fails when a
  file is in no group, or when a `later` stream starts to be judged fatal:

  | Group | Streams | What the test expects |
  | --- | --- | --- |
  | Accepted by upstream | all 48 with outcome `completed` | no `fatal` finding |
  | Fatal by the schema | 4: `malformed-known-field-fatal`, `reasoning-message-wrong-role-fatal`, `subagent-started-missing-name-fatal`, `unknown-outcome-array-fatal` | `fatal` |
  | Fatal by order | 6: the five that exercise 01 rejects, and `step-finished-without-start-fatal` | `fatal` |
  | `later`, phase 3 | 5: `chunk-conflicting-role-fatal`, `chunk-conflicting-tool-name-fatal`, `custom-closes-chunk-stream-fatal`, `first-chunk-missing-id-fatal`, `first-tool-chunk-missing-name-fatal` | not `fatal`, and the family is named as not checked |
  | `later`, phase 6 | 4: `reasoning-discipline-verified`, `run-finished-with-active-subagent-fatal`, `subagent-attribution-mismatch-fatal`, `subagent-finished-unstarted-fatal` | the same |
  | Upstream's own gap | 1: `unknown-enum-value-role-fatal` | a `producer` finding |

  - For the last one the lab follows the spec, which says that upstream's client is wrong there.
    `vendor:docs/spec/1.0/basic/processing.mdx:95` "One case is not yet met by the reference"
  - Upstream has one fatal stream about steps. The rules without a stream get short lab streams,
    each under its citation, as in exercise 01.
  - The schema half has a second oracle: the 98 valid and 55 invalid event fixtures in
    `vendor/ag-ui/spec/1.0/fixtures/`.
- **P2-D10 `check` must not answer exercise 01.**
  - `tap/rules.py` contains that answer. So neither it nor its tests are written, on any branch,
    until `specs/progress.md` shows exercise 01 as passed or waived (mission D1).
  - Exercise 00's waiver is still open, and only one may be open at a time. So today exercise 01
    has to be passed, or exercise 00 done first.
  - From then on, exercise 01's README says not to open `tap/rules.py` or `tests/unit/test_check.py`
    before passing, next to its warning about upstream's client. This is for later readers, and
    for the owner if exercise 01 was waived.
- **P2-D11 A fixture names its agent.**
  - A run fixture gets an optional top-level member, `"agent": "agents/raw.py"`. Without it the
    recorder starts the starter, so phase 1's fixtures do not change.
  - The file must be inside `agents/` or `exercises/`. Anything else is refused before anything
    starts.
  - In `tools/record.py`, `subject()` takes a command and a ready line instead of assuming
    uvicorn. `.venv-subject` is required only for the starter. The private socket, the allowed
    environment, the tap and the clean-up are shared.

  - New fixtures: `raw-hello`, `steps`, `fails`, `broken-step`, `broken-value`, `broken-extra`,
    `raw-bad-input` and `report` (exercise 02).

  Reason: a path makes sense for one server only, so the fixture is where that belongs, and
  `record.sh` needs no new option.

## Build order (a vertical slice first)

1. The slice: `/hello` in `raw.py`, `serve.py`, and the `agent` member in the recorder.
   `scripts/record.sh raw-hello` gives a trace that the viewer calls `complete`. An e2e test
   covers it.
2. `check`, the schema half: `judge`, the command, and the two oracles for it.
3. `check`, the ordering half, against the streams of P2-D9 and the lab's own.
4. The server's refusals and failures, then the other routes. Each one passes `check`, or has
   exactly its one finding.
5. The viewer's step names, walkthrough 02 (`raw-hello`, `steps`, `fails`), then lesson 02.
6. Exercise 02: the stub, tests that fail on the stub, and the reference answer on `solutions`.

## Checks

| Id | Claim | Named check |
| --- | --- | --- |
| C1 | `record.sh raw-hello` records our agent from its private socket, with no `.venv-subject`, and the run is `complete`. | `tests/e2e/test_record_raw.py::test_raw_hello_is_complete` |
| C2 | An agent file outside `agents/` and `exercises/` is refused before anything starts. | `tests/e2e/test_record_raw.py::test_agent_outside_the_lab_is_refused` |
| C3 | Each event is one `data:` line and a blank line, with LF, and the body ends cleanly. | `tests/unit/test_serve.py::test_framing` |
| C4 | An event leaves when it is yielded. The route waits until the client has read the event before. | `tests/unit/test_serve.py::test_events_leave_one_by_one` |
| C5 | Bad requests get 400, 404, 405 or 422 and no stream. | `tests/unit/test_serve.py::test_refused_before_the_stream` |
| C6 | A route that raises gives a 500 before its first event, and a broken connection after it. No event is invented. | `tests/unit/test_serve.py::test_route_failure_invents_nothing` |
| C7 | The input check agrees with upstream's `RunAgentInput` fixtures, and lets unknown members pass. | `tests/unit/test_run_input.py::test_upstream_fixtures`, `tests/unit/test_run_input.py::test_unknown_members_pass` |
| C8 | `/hello`, `/steps` and `/fails` have no findings. Each broken route has exactly its own one. | `tests/unit/test_raw.py::test_routes_pass_check`, `tests/unit/test_raw.py::test_broken_routes_have_one_finding` |
| C9 | `check` agrees with every conformance stream as P2-D9 says, and every file is in one group. | `tests/unit/test_check.py::test_conformance_streams`, `tests/unit/test_check.py::test_every_stream_has_a_group` |
| C10 | The ordering rules that have no upstream stream are checked on lab streams. | `tests/unit/test_check.py::test_lab_streams` |
| C11 | `check` agrees with upstream's 153 event fixtures. | `tests/unit/test_check.py::test_event_fixtures` |
| C12 | `producer` faults are found and are not `fatal`. | `tests/unit/test_check.py::test_producer_faults` |
| C13 | The exit status and the `order not checked` line are as P2-D7 says. | `tests/unit/test_check.py::test_command_line` |
| C14 | The starter's own runs from phase 1 have no findings. The recordings are reused. | `tests/e2e/test_record.py::test_starter_passes_check` |
| C15 | The viewer shows `stepName`. | `tests/unit/test_show.py::test_step_names_shown` |
| C16 | `--explain` passes on walkthrough 02 for fresh traces. | `tests/e2e/test_record_raw.py::test_walkthrough_02_explains` |
| C17 | Lesson 02 passes G4, and its citations pass G5. | `tools/check_lessons.py`, `tools/check_citations.py` |
| C18 | Exercise 02's tests fail on the stub and pass on the reference answer. | `exercises/02-producer/test_report.py`, and CI on `solutions` |
| C19 | The gate takes at most 90 s on the owner's machine. The time is recorded in the Result. | `scripts/gate.sh` |

## Gate budget

The gate takes about 75 s of its 120 s. Phase 2 may add 15 s, so that later phases have room.
One starter recording takes about 2.2 s, and `hello` 8.5 s, of which 3 s is the starter's own
countdown. So:

- Phase 2 adds no starter recording. C14 reads the traces that `test_record.py` already makes.
- Routes, `judge` and the exercise are tested in process. HTTP is used only for C1–C6 and C16.
- Lesson 02 records each fixture once, and its later blocks read that trace.
- If the total still passes 90 s, G3 and G4 run side by side, since each makes its own
  recordings. That is the only speed-up allowed in this phase.

## Lesson 02 outline

- **Goal:** what a producer owes, and how to tell whether it paid.
- **Predict:**
  - Two steps are open at once. May they close in either order?
  - The agent fails after the status `200` was sent. How does the consumer find out?
  - An event has a property the spec does not describe. Must the consumer stop?
  - An event's `delta` is a number. Must it stop now?
- **Run:** record `raw-hello`, and compare it with lesson 01's `hello`: another server, the same
  shape.
- **Read the trace:** `steps`, then `fails`, with step names in the viewer. Then `check` on each.
- **Read the source:** `serve.py` and one route of `raw.py`, beside the pages they obey.
- **Experiments:**
  - The three broken routes: predict the kind of finding, then run `check`.
  - `check` on one of upstream's conformance files, and on lesson 01's `frontend-tool` trace, to
    see what it says it did not check.
  - A request without `runId`, sent to our agent: refused before the stream.
- **Your turn:** exercise 02.
- **Check yourself**, then *Answers* at the end.

## Your turn (exercise 02)

Write `report(run_input, desk)` in `exercises/02-producer/report.py`. It is the route `/report`
of an agent that writes a report section by section. About 25 lines, under an hour.

- The lab gives `desk.py`. `desk.sections()` yields sections. Each has a name and hands out its
  text piece by piece, and the work can fail part-way.
- The task says what the user should see: progress by section, text as it is written, and an
  honest ending. It does not say which events that takes or which rules apply. It names the pages:
  `events/lifecycle.mdx` (*Steps* too), `events/text-messages.mdx`, `basic/run-input.mdx` and
  `basic/versioning.mdx`.
- The tests cover no section, one, several, a repeated name, and work that fails at the start of
  a section or inside one. They compare the text of each section, the order of the sections and
  the request's ids, and `judge` must have no findings.
- One test counts the pieces taken from the desk when each event comes out, so collecting the
  text first fails. No test looks at the clock.
- Where the spec permits more than one order of events, the tests accept each of them.
- Then the owner serves it: `scripts/record.sh report`, the viewer, and `scripts/check.sh`.

The exercise's README says that `agents/raw.py` is worth reading, and is not the answer. Run `scripts/your-turn.sh 02` until it is green. The phase 3 build waits for this.

## Close

- Build: `global-builder` on Sonnet, effort medium, on `phase-02-raw-producer`, with tests first.
- Review: one round by `global-adversarial-reviewer` on Opus, effort high, over `check`, the server
  and the recorder's change. Budget: at most 1/3 of the build's effort.
- Learner walk: `global-newcomer-walker` on Sonnet, effort medium, in a clean clone. It covers
  lesson 02 and exercise 02, as a persona who has finished lesson 01. It writes its predictions
  before running. Its findings go in `audits/learner-walk-02.md`, and its log stays local.
- Close: CI green on `main` and `solutions` with the run ids recorded, `02` added to G8's list in
  `gate.sh`, `agents` added to mypy's files, tag `lesson-02`, a `CHANGELOG.md` entry, and a line in
  `specs/progress.md`.

## Questions for the owner

1. **Will you do exercise 01 before this build?** Recommended: yes. It takes under an hour, and
   `check` contains its answer. If you would rather not wait, the build can stop after step 2 and
   leave the ordering half out. That needs a change to mission D1, which blocks the whole build.
2. **Is it right that exercise 02 is the route only, with the HTTP and SSE server given?**
   Recommended: yes. The ordering rules are this phase's subject, and lesson 01 has covered the
   framing. Writing the server too would take the exercise past an hour.
