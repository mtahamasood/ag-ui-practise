# Phase 0: scaffold

Status: closed 2026-12-27 (spec approved by the owner 2026-12-27)

## Objective

From a fresh clone, one command sets the lab up and one command checks it. This phase
proves the exercise mechanics end to end with a warm-up the owner can do in about
15 minutes. It does not touch the wire yet.

## Scope

**In:**

- The pin: a shallow `vendor/ag-ui` submodule at `release/2026-12-15`.
- `pyproject.toml` and `uv.lock`.
- The scripts:
  - `scripts/bootstrap.sh`
  - `scripts/gate.sh`, with G1, G2 and G4–G8 (G3 has no e2e tests until phase 1, so it runs
    empty)
  - `scripts/install-pre-push.sh`
  - `scripts/your-turn.sh`.
- The checks in `tools/`, the CI workflow, and `.gitignore` additions.
- `AGENTS.md` (with a `CLAUDE.md` that imports it), `THIRD_PARTY_NOTICES`,
  `specs/progress.md`, a lesson template, and a README rewrite.
- Exercise 00 (the warm-up) and its reference answer on the `solutions` branch.

**Out:**

- The tap, any recording, and lessons with content (phase 1).
- Node and TypeScript (phase 7).
- Installing gitleaks locally. That is the owner's call: the hook uses gitleaks when it is
  present and prints an install hint when it is not.

## Decisions

- **P0-D1 Port the checks, do not rewrite them.** G4, G5, G6 and G8 are ported from
  `mcps-practise` at `01ed03a`, from `tools/check_lessons.py`, `check_citations.py`,
  `check_no_run_output.py` and `check_claims.py`. They change only where this repo differs:
  - one `vendor:` citation root
  - the AG-UI trace shape
  - spec rows read from `spec.md`.

  Reason: those checks survived real incidents and reviews, and porting them costs far less
  than rewriting them.
- **P0-D2 Exercise mechanics.** Each exercise lives in its own folder:
  - `exercises/NN-<topic>/` holds `README.md` (the task, about one page), the stub module
    (each function body is `raise NotImplementedError`), and `test_*.py`.
  - `scripts/your-turn.sh NN` runs that folder's tests and prints a pass/fail summary.

  The owner works on the `turn/NN` branch. A pass is one line in `specs/progress.md`, with
  that branch's commit. G7 checks that every exercise test fails against the stub. CI on the
  `solutions` branch checks that every one passes.
- **P0-D3 Warm-up exercise: `make_run_input`.** The owner writes
  `exercises/00-warmup/run_input.py::make_run_input(thread_id, run_id, user_text) -> dict`,
  returning the smallest valid `RunAgentInput` that carries one user message.
  - The tests validate the result against the pinned `spec/1.0/schema.json`, through
    `jsonschema` (a test-only dependency in phase 0). They also check that no optional member
    is sent as `null`, and that the message has an `id`, the role `user` and its content.
  - Reason: it touches the protocol's front door, and it proves the whole Your-turn loop
    (stub, tests, G7, `solutions` CI) before phase 1 depends on it.
- **P0-D4 CI.**
  - A single workflow, `.github/workflows/ci.yml`, on `push` and `pull_request`.
  - The steps: check out with the submodule (shallow), set up uv (pinned), run
    `uv sync --frozen`, run `scripts/bootstrap.sh`, run `timeout 600 scripts/gate.sh`, then
    gitleaks on the pushed range.
  - Every action is pinned by commit SHA, with `permissions: contents: read` and no secrets.
  - On the `solutions` branch, the gate runs with `AGUI_LAB_EXERCISES=solved`.
- **P0-D5 Bootstrap refuses only what breaks the lab.**
  - It needs Python 3.12 or newer, `uv`, `git`, and the submodule at the pinned commit.
  - It does not pin a patch version of anything. Lockfiles do that.
  - It installs the pre-push hook into the repo's hooks directory, and warns, without
    failing, when `core.hooksPath` is set.
- **P0-D6 `.gitignore` additions:** `.venv*/`, `runs/`, `*.gguf`, `models/`,
  `.claude/review-pending/`, `.claude/worktrees/`, `.env`, `.env.*`.

## Build order

1. The submodule, `pyproject.toml`, `uv.lock` and `bootstrap.sh`. Check it from a clean clone.
2. `gate.sh` with G1 and G2 over an empty `tests/unit/`, then the ported G6 and its tests,
   then the pre-push hook.
3. The ported G4, G5 and G8 with their tests, the lesson template, and an empty
   `docs/lessons/`.
4. Exercise 00: the stub, the tests, G7, and `your-turn.sh`. Then the `solutions` branch with
   the reference answer.
5. CI. Push both `main` (through the phase branch) and `solutions`, and check both runs are
   green.
6. `AGENTS.md`, `CLAUDE.md`, the README, `THIRD_PARTY_NOTICES` and `specs/progress.md`.

## Checks

| Id | Claim | Named check |
| --- | --- | --- |
| C1 | Bootstrap from a fresh clone succeeds, and refuses a submodule at the wrong commit with a one-line reason. | `tests/unit/test_bootstrap.py` |
| C2 | The gate runs G1, G2 and G4–G8 in order, and fails on the first failure. | `tests/unit/test_gate.py` |
| C3 | G6 flags a tracked trace-shaped file, a home path, an environment dump and each key pattern, and passes a clean tree. | `tests/unit/test_check_no_run_output.py` |
| C4 | The pre-push hook refuses a push that adds a trace-shaped file. | `tests/unit/test_pre_push.py` |
| C5 | G4 runs a `<!-- run -->` block and matches its `<!-- expect -->` block, and fails on a missing section or a wrong output. | `tests/unit/test_check_lessons.py` |
| C6 | G5 resolves a good `vendor:` citation, and fails on a wrong line, a short fragment or a path that escapes `vendor/ag-ui/`. | `tests/unit/test_check_citations.py` |
| C7 | G7 fails when an exercise test passes against its stub, and passes when every one fails. In solved mode it is the reverse. | `tests/unit/test_check_exercises.py` |
| C8 | G8 fails on a check row that names a missing test. | `tests/unit/test_check_claims.py` |
| C9 | Exercise 00's tests fail on the stub and pass on the reference answer. | `exercises/00-warmup/test_run_input.py`, and CI on `solutions` |
| C10 | The gate takes under 2 minutes on the owner's machine. The time is recorded in the Result. | `scripts/gate.sh` |

## Your turn (exercise 00)

Write `make_run_input` (P0-D3). Read `vendor/ag-ui/docs/spec/1.0/basic/run-input.mdx` and the
`RunAgentInput` definition in `vendor/ag-ui/spec/1.0/schema.json`, then run
`scripts/your-turn.sh 00` until it is green. The phase 1 build waits for this (mission D1).

## Close

- Build: `global-builder` on Sonnet, effort medium, in a worktree on `phase-00-scaffold`.
- Review: one round by `global-adversarial-reviewer` on Opus, effort high, over the phase's
  diff. It reproduces findings before rating them. Blockers and majors are fixed; anything
  else goes to *Accepted limits* as one line.
- Review budget: at most 1/3 of the build's commits.
- No learner walk this phase, because it has no lesson. The README's set-up section is walked
  in phase 1.
- Close: CI green on `main` and on `solutions` (run ids recorded below), tag `lesson-00`, and
  a line in `specs/progress.md`.

## Result

Status: closed 2026-12-27, tag `lesson-00`. CI runs: `main` 52023298088, `solutions` 52023236208
(both green)

- **Build:** five `global-builder` agents on Sonnet in parallel worktrees, over a shared base
  commit (`b8e73bc`). The owner asked for a controller session with parallel agents.
- **Review:** one round, `global-adversarial-reviewer` on Opus, effort high: 0 blockers,
  4 majors, 13 minors. All four majors are fixed, with tests for the three in `tools/`:
  - G6 missed events saved as JSONL, JSON arrays and UTF-16 files.
  - G4 skipped malformed run and expect blocks in silence.
  - G5 skipped malformed citations in silence.
  - A pull request from `turn/NN` or `solutions` into `main` passed with the answer in it.
- **Gate time (C10):** 38 s on the owner's machine, with other work running.

Departures from this spec, decided by the controller under the owner's 2026-12-27 instruction
to decide high-confidence, low-risk points and log them:

- **G7 has a third mode.** `AGUI_LAB_EXERCISES=turn` prints the results and enforces nothing,
  and CI sets it on `turn/*`. Reason: otherwise solving an exercise turns the owner's own
  branch red. A pull request is judged by its target branch, so `main` stays strict.
- **CI checks out without the submodule**, and `bootstrap.sh` fetches it. Reason: every CI run
  then tests the fresh-clone path.
- **G8 takes `--phases` and lists built phases only.** Reason: the phase 1 spec names tests
  that do not exist until it is built. Phase 1 adds itself to the list in `gate.sh`.
- **uv uses the `python3` on `PATH` and never downloads one** (`pyproject.toml`). Reason: uv
  had picked a managed 3.15 while bootstrap checked 3.12, and law 3 forbids fetching a
  runtime.
- **`.gitignore` has `/runs/`, not `runs/`.** Reason: the bare form would also hide
  `tests/fixtures/runs/`, which phase 1 commits.
- **Placeholders for the citation format are written `<root>:<path>:<line>`** in scanned
  files, because G5 now fails every malformed `vendor:` span.

Accepted limits:

- In CI, G6 checks the tip only, so a trace added and removed within one push is caught by the
  pre-push hook but not by CI.
- G6 does not scan commit or tag messages, tags on blobs or trees, or UTF-16 without a BOM.
- gitleaks probably misses a secret added in a merge resolution. G6's own patterns cover merges.
- A trace in `tests/fixtures/` must open with a synthetic marker record, but a raw SSE capture
  there is not checked for one.
- An exported `CDPATH` can mislead the scripts' `cd`.
- Bootstrap stops when a pre-push hook that is not ours is already installed.
- One exercise 00 test accepts a weak choice of message id.
