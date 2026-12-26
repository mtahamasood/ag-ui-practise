# Exercise 01: reject a broken stream

Under an hour. No server and no network: you write one function.

## The task

A consumer (the application side) does not take a producer's stream on trust. Some sequences of
events break the protocol, and the consumer must reject the stream: that is *fatal*. Implement

```python
first_fatal(events: list[dict[str, object]]) -> str | None
```

in `exercises/01-wire/lifecycle.py`. Each event is one decoded JSON object with a `type`. Return a
one-line reason, in your own words, for the first event that breaks a rule, or `None` when the
stream is legal.

## Scope

Only the run-lifecycle and text-message rules: the `RUN_*` events and `TEXT_MESSAGE_START`,
`TEXT_MESSAGE_CONTENT` and `TEXT_MESSAGE_END`. Treat an event of any other type as if it were not
in the stream: here it never makes a stream fatal, wherever it sits, even where a consumer of the
full protocol might reject it. You are not validating fields against the schema; that comes in
phase 2.

## Read first

The rules are in the spec's prose, under `vendor/ag-ui/docs/spec/1.0/`:

1. `events/lifecycle.mdx`
2. `events/text-messages.mdx`
3. `basic/patterns/streaming.mdx`

The pages also cover things that are out of scope here. A link to `/spec/1.0/<page>` inside them is
the file `vendor/ag-ui/docs/spec/1.0/<page>.mdx`.

## The judge

Most tests replay event streams from upstream's own conformance corpus, the files its client SDKs
are tested with, so those expected outcomes are upstream's and not this lab's. Each such test is
named for its stream file in `vendor/ag-ui/spec/1.0/conformance/streams/`; in a file, `stream` is
the input and `expect.outcome` says whether a client must reject it. The folder above has a
`README.md` on the format.

The tests named `test_lab_*` use short streams written by this lab, because upstream's do not
exercise everything in scope. They are in `test_lifecycle.py`, each under the spec line it rests on.
Only fatal against not fatal is compared.

The pinned checkout also holds upstream's client code, including its own checker for these rules.
Do not open upstream client sources until you have passed.

## Do it

```console
git switch -c turn/01
scripts/your-turn.sh 01
```

(Skip the first line if you are already on `turn/01`.)

One way in: read the three pages before opening any stream, and write down each thing a producer
MUST or MUST NOT do that touches the events in scope. For each, ask what a reader who sees one
event at a time has to remember to notice it being broken. Then predict the outcome of a stream
from its name before you run it.

Once your answer passes, run the gate on your branch with
`AGUI_LAB_EXERCISES=turn scripts/gate.sh`.

## Check yourself

After the tests pass.

1. A run ends with `RUN_ERROR`. Has the stream broken a rule? What must a consumer do about it, and
   what must it not do?
2. Why does the protocol let a stream begin with something other than the start of a run?
3. The connection drops in the middle of a message. What should your function say about the events
   received so far, and what must a consumer not invent?
4. After a message has ended, what can still happen to it, and what cannot?

The answers are in `ANSWERS.md` in this folder on the `solutions` branch.

## The reference answer

Look only after your own run is green:

```console
git fetch origin solutions
git show origin/solutions:exercises/01-wire/lifecycle.py
git show origin/solutions:exercises/01-wire/ANSWERS.md
```
