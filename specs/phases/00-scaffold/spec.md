# Phase 0: scaffold

Status: spec, approved by the owner 2026-12-27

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

Status: open

Accepted limits: none yet.
