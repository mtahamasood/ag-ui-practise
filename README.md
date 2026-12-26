# ag-ui-practise

A hands-on lab for learning the **AG-UI (Agent–User Interaction) protocol** at the wire
level. It is for people who can read Python, use a terminal and know JSON. It assumes nothing
about server-sent events, AG-UI or JSON Patch.

You learn by writing pieces of the protocol yourself. Each phase of the lab ends with a
*Your turn* exercise.

## Status

Phase 1, the wire. [Lesson 01](docs/lessons/01-the-wire.md) is ready, with a recorder, a
trace viewer and two exercises (00, a warm-up, and 01). Later phases are in the
[roadmap](specs/roadmap.md).

## Start here

1. Do the [set-up](#set-up).
2. Do the warm-up, [exercise 00](exercises/00-warmup/README.md) (about 15 minutes).
3. Read [lesson 01](docs/lessons/01-the-wire.md) and run its commands as you go.
4. Do [exercise 01](exercises/01-wire/README.md).

## Set-up

You need Linux or WSL, git, Python 3.12 to 3.14, and
[uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/mtahamasood/ag-ui-practise.git
cd ag-ui-practise
scripts/bootstrap.sh
scripts/gate.sh
```

- `scripts/bootstrap.sh` checks the tools above, fetches the pinned copy of AG-UI into
  `vendor/ag-ui`, installs the pinned dev tools into the project's own environment
  (`.venv`), installs AG-UI's starter server into a second one (`.venv-subject`) from the
  starter's own lock file, and installs the repo's pre-push hook. If `core.hooksPath` is
  set, it warns you.
- `scripts/gate.sh` runs every check: lint, type check, tests, lessons, citations, run
  output, exercises and spec claims. It stops at the first failure and prints
  `gate: all green` when everything passes.

## Record and read a trace

The lab records what travels between an application and an agent. From the repo root:

```bash
scripts/record.sh hello
```

It runs the starter server, sends the request in `tests/fixtures/runs/hello.json` through a
recording proxy, and prints two lines: the path of the trace and the command that reads it.
The command looks like this, with your own folder name:

```bash
python3 -m tap.show runs/<time>-hello/trace.jsonl
```

`scripts/record.sh <fixture> [name] [--cut-after N]` takes `hello`, `frontend-tool`,
`backend-tool`, `bad-input` or the path of a file of your own in the same shape. The viewer
also has `--full`, `--raw`, `--real-ids` and `--explain`;
`python3 -m tap.show --help` describes them. Traces stay in `runs/`, which git ignores.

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
| `docs/` | Lessons, their walkthroughs (notes on each event) and the lesson template |
| `tap/` | The recording proxy and the trace viewer |
| `scripts/` | Bootstrap, gate, recorder, pre-push hook installer, Your turn runner |
| `tools/` | The checks the gate runs |
| `tests/` | Tests of the lab's own code, and the run fixtures |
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
