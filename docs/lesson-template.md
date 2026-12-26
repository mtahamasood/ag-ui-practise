# Lesson NN: title

Copy this file to `docs/lessons/NN-name.md`. Keep the nine `##` sections in this order; the
lesson check (G4) requires them. Cite upstream as in the sample under *Read the source*.

## Goal

What the reader will be able to predict, read or write at the end, in one or two lines.

## Predict

Questions to answer before running anything, about what will appear on the wire.

## Run

The commands, from the repo root. A block marked `run` must exit 0, and the text in the
`expect` block after it must appear in its output.

<!-- run -->
```console
$ echo "hello, wire"
```

<!-- expect -->
```text
hello, wire
```

## Read the trace

Walk through what the run recorded, event by event, in the order it arrived.

## Read the source

Where the pinned spec, schema or SDK says why. Measure each line number against the checkout.
To show the format itself, write `<root>:<path>:<line>`: the citation check (G5) fails any other
span that starts with the real root and is not a full citation.
`vendor:spec/1.0/schema.json:1555` "RunAgentInput"

## Experiments

One change at a time: what to alter, and what to watch for.

## Your turn

The piece of the protocol to write, its folder under `exercises/`, and how to check it with
`scripts/your-turn.sh NN`.

## Check yourself

Questions that test the Goal. Put no answers here.

## Answers

Every answer, for both *Predict* and *Check yourself*.
