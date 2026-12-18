# Tech stack

These are locked choices. To change a row, edit this file first and give the reason in the
commit message.

| Area | Choice |
| --- | --- |
| Upstream | `vendor/ag-ui`: a shallow git submodule of `ag-ui-protocol/ag-ui` at tag `release/2026-12-15` (`2ec31c15583f81bf6186c7ba77084b4cf07b9d32`). It is never modified. It holds the spec (`spec/1.0/`), the schema, the conformance streams, the Python and TypeScript SDK sources, and the subject server. |
| Subject server | `vendor/ag-ui/integrations/server-starter-all-features/python/examples`. It is synced from its own `uv.lock` with `--frozen` into a lab-owned environment (`.venv-subject/`, git-ignored), and run with `uvicorn example_server:app --uds <private socket>`. It is never started through its `main()`, which binds 0.0.0.0 with reload. |
| Python | 3.12. The project is managed by `uv` with an exact `uv.lock`. The lab's own runtime code is stdlib only, plus `jsonschema` from phase 2, and later `ag-ui-protocol` from the submodule's `sdks/python` (phase 7) and `pydantic-ai-slim` (phase 8). |
| Python dev tools | ruff, mypy `--strict` and pytest, pinned exactly in `uv.lock` as dev dependencies. |
| Node / TypeScript | None until phase 7. The phase 7 spec then fixes Node 24 LTS through `.nvmrc`, and npm `@ag-ui/client` at the version released at the pinned tag, with an exact `package-lock.json`. |
| Secret scanning | gitleaks: a pinned version with its checksum verified, in CI. It also runs in the pre-push hook when it is installed locally. The owner decides whether to install it locally (law 3). |
| CI | GitHub Actions on the public repo, Ubuntu. Every action is pinned by commit SHA. `permissions: contents: read`, no secrets, never `pull_request_target`. The gate runs under `timeout`, and CI prints the versions it used. |

## Gate

`scripts/gate.sh` is the one entry point. CI runs exactly that script, and it targets under
two minutes on this machine. It fails on the first failing check.

| Gate | Check |
| --- | --- |
| G1 | ruff, and mypy `--strict`, over every Python file the lab owns. |
| G2 | Unit tests (pytest, `tests/unit/`). |
| G3 | End-to-end tests against the real, pinned subject (`tests/e2e/`). Sockets use port 0 and readiness is read from the child process. Nothing sleeps to wait. |
| G4 | Lessons: each lesson has its sections in order, every `<!-- run -->` block exits 0, and its `<!-- expect -->` block appears in the output. |
| G5 | Citations: every `` `vendor:<path>:<line>` "fragment" `` in `docs/`, the lab code and `exercises/` resolves in the checked-out pin, with a verbatim fragment of at least 6 characters on that line. |
| G6 | Nothing tracked looks like run output or a secret. This means no file under `runs/`, no file shaped like a trace outside `tests/fixtures/`, no home-directory paths, no environment dumps, and no key patterns. The pre-push hook runs the same check over the files a push would publish. |
| G7 | Exercises are honest: on a branch other than `solutions`, every exercise test **fails** against its stub. |
| G8 | Claims exist: every check row in a phase spec names a test, script or fixture that exists. |

On the `solutions` branch, CI runs the gate with `G7` reversed: every exercise test must
**pass**.

## Conventions

- Layout:
  - `tap/` holds the recorder and viewer.
  - `agents/` holds our producers, from phase 2.
  - `clients/` holds our consumers, from phase 3.
  - `exercises/NN-<topic>/` holds the stubs and tests for each Your turn.
  - `docs/lessons/` holds the lessons and `docs/walkthrough/` the walkthroughs.
  - `tests/unit/` and `tests/e2e/` hold the tests, and `tests/fixtures/` the run inputs and
    synthetic traces.
  - `scripts/` and `tools/` hold the scripts and the checks behind the gate.
  - `specs/` and `audits/` hold the specs and the review records.
- Citations: `` `vendor:spec/1.0/schema.json:<line>` "<fragment>" ``. The `vendor:` root is
  `vendor/ag-ui/`.
- Lesson sections, in order: *Goal → Predict → Run → Read the trace → Read the source →
  Experiments → Your turn → Check yourself → Answers*. All answers sit under *Answers* at the
  end.
- Runnable block: a ` ```console ` block preceded by `<!-- run -->`. Its expected text is a
  ` ```text ` block preceded by `<!-- expect -->`.
- Branches:
  - `phase-NN-<name>` holds each phase's build, merged to `main` once the gate is green in CI.
  - `turn/NN` holds the owner's exercise work.
  - `solutions` holds the reference answers.
- Ported code: where a check or the tap's HTTP code comes from `mcps-practise` (same owner,
  MIT), the commit message names the source file and commit it was ported from.
- `specs/progress.md` holds one line per phase: its status, the Your turn result (passed with
  a commit, or waived with a reason), and its CI run id.
