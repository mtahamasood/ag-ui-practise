# Exercise 00: open a run

About 15 minutes. No server and no network: you write one function.

## Words used here

- A **producer** is the agent side: it emits the event stream
  (`vendor:docs/spec/1.0/index.mdx:49` "A **producer** is whatever emits the event stream").
- A **consumer** is the application side: it reads it
  (`vendor:docs/spec/1.0/index.mdx:51` "A **consumer** is whatever reads it").
- A **thread** is a conversation; a **run** is one go of the agent within it
  (`vendor:docs/spec/1.0/basic/index.mdx:86` "identifies a conversation",
  `vendor:docs/spec/1.0/basic/index.mdx:88` "identifies one run").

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

Links inside those pages are paths on the spec's website. A link to `/spec/1.0/<page>` is the
file `vendor/ag-ui/docs/spec/1.0/<page>.mdx`, or `<page>/index.mdx` when the page is a folder.

If `vendor/ag-ui` is empty, run `scripts/bootstrap.sh`.

## Do it

Work on your own branch. If you are not already on it:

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

With `AGUI_LAB_EXERCISES=turn`, G7 prints each exercise test's result and enforces none of them;
every other check runs as before.

## Check yourself

After the tests pass. The tests do not answer these; the prose of `run-input.mdx` does.

1. A real client built for this version of the protocol has to send something that the smallest
   schema-valid input leaves out. What is it, why does the schema not require it, and when may a
   client still omit it?
2. Your function sends one message. What must `messages` hold on the third turn of a
   conversation, and why?
3. Pick two members you left out. What must the producer take the absence of each to mean?
4. The producer cannot parse your input. Which event tells the application about it?

The answers are in `ANSWERS.md` in this folder on the `solutions` branch.

## Record the pass

This step is for the lab's owner. Other readers skip it.

Commit your work on `turn/00` and note that commit (`git rev-parse --short HEAD`). Then switch to
`main` and, in `specs/progress.md`, add to the `00 scaffold` entry that exercise 00 was passed,
naming that `turn/00` commit. Make this edit on `main`, not on `turn/00`. You can ask your agent to
make it.

## The reference answer

It is on the `solutions` branch. Look only after your own run is green:

```console
git fetch origin solutions
git show origin/solutions:exercises/00-warmup/run_input.py
git show origin/solutions:exercises/00-warmup/ANSWERS.md
```
