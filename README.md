# ag-ui-practise

A hands-on lab for learning the **AG-UI (Agent–User Interaction) protocol** at the wire
level. It is for people who can read Python, use a terminal and know JSON. It assumes nothing
about server-sent events, AG-UI or JSON Patch.

You learn by writing pieces of the protocol yourself. Each phase of the lab ends with a
*Your turn* exercise.

## Status

Phase 0, the scaffold. There are no lessons yet. Lesson 01 comes with phase 1. What exists
now is the set-up, the checks and one warm-up exercise.

## Set-up

You need Linux or WSL, git, Python 3.12 or newer, and
[uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/mtahamasood/ag-ui-practise.git
cd ag-ui-practise
scripts/bootstrap.sh
scripts/gate.sh
```

- `scripts/bootstrap.sh` checks the tools above, fetches the pinned copy of AG-UI into
  `vendor/ag-ui`, installs the pinned dev tools into the project's own environment, and
  installs the repo's pre-push hook. If `core.hooksPath` is set, it warns you.
- `scripts/gate.sh` runs every check: lint, type check, tests, lessons, citations, run
  output, exercises and spec claims. It stops at the first failure and prints
  `gate: all green` when everything passes.

## Your turn

| Exercise | You write | Guide |
| --- | --- | --- |
| 00 | the input that starts an AG-UI run | [exercises/00-warmup/README.md](exercises/00-warmup/README.md) |
| 01 | a check that rejects a broken event stream | [exercises/01-wire/README.md](exercises/01-wire/README.md) |

Read the exercise's guide, then work on your own branch, one per exercise (`turn/00`, `turn/01`).
If you are not already on it:

```bash
git switch -c turn/00
scripts/your-turn.sh 00
```

`scripts/your-turn.sh NN` runs that exercise's tests and prints a pass/fail summary. On `main`
the exercises are stubs, so the tests fail until you write the code.

Reference answers live only on the `solutions` branch. Look there only after you have tried.

## Layout

| Folder | What is in it |
| --- | --- |
| `exercises/` | Your turn: a task, a stub and tests in each folder |
| `docs/` | The lesson template; lessons go in `docs/lessons/` |
| `scripts/` | Bootstrap, gate, pre-push hook installer, Your turn runner |
| `tools/` | The checks the gate runs |
| `tests/` | Tests of the lab's own checks and scripts |
| `specs/` | Purpose, decisions, stack, roadmap and phase specs |
| `vendor/ag-ui/` | Upstream AG-UI at a pinned release, never modified |
| `.github/` | The CI workflow, which runs the gate |

## Safety

- Run output (`runs/`, traces, logs, model output) is never committed.
- The lab never reads or stores API keys.
- The pre-push hook checks what a push would publish. CI also scans with gitleaks. Installing
  gitleaks locally is optional; the hook uses it if it is there.

## More

- [specs/mission.md](specs/mission.md): purpose, decisions and laws
- [specs/roadmap.md](specs/roadmap.md): the phases
- [specs/tech-stack.md](specs/tech-stack.md): the stack, the gate and conventions

## License

[MIT](LICENSE). Third-party material is listed in [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES).
