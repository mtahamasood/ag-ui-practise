# Exercise 00: open a run

About 15 minutes. No server and no network: you write one function.

## The task

Events flow from the agent to the application. One message goes the other way, and it opens
the exchange: `RunAgentInput`. Implement

```python
make_run_input(thread_id: str, run_id: str, user_text: str) -> dict[str, object]
```

in `exercises/00-warmup/run_input.py`. It returns the **smallest valid** `RunAgentInput` that
carries **one user message** holding `user_text`, ready to be serialised as JSON.

"Valid" means valid against the pinned protocol schema. "Smallest" means that nothing is
there which the schema would let you leave out. Where the spec prose and the schema differ on
what is required, the tests go by the schema.

## Read first

1. `vendor/ag-ui/docs/spec/1.0/basic/run-input.mdx`: what the message is for and what each
   field obliges.
2. `vendor/ag-ui/spec/1.0/schema.json`: find the `RunAgentInput` definition under `$defs`,
   and follow its `$ref`s as far as you need to.

If `vendor/ag-ui` is empty, run `scripts/bootstrap.sh`.

## Do it

Work on your own branch:

```console
git switch -c turn/00
```

Before you write any code, note down what you expect the function to return for some input of
your own. Then write it, and run the tests until they are green:

```console
scripts/your-turn.sh 00
```

The tests are in `test_run_input.py` next to this file. Every one of them fails on the
untouched stub.

Once your answer passes, a plain `scripts/gate.sh` on `turn/00` fails at G7, which expects
every exercise test to fail. Run the gate there like this (CI does it by itself):

```console
AGUI_LAB_EXERCISES=turn scripts/gate.sh
```

## Record the pass

Commit your work on `turn/00` and note that commit (`git rev-parse --short HEAD`). Then, on
`main`, add to the phase's line in `specs/progress.md` that you passed, naming the `turn/00`
commit. You can ask your agent to add the line.

The reference answer is on the `solutions` branch. Look only after your own run is green.
