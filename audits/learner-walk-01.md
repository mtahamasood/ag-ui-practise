# Learner walk 01

Walked at `0b59a2c` in a clean clone. Every expect block matched and exercise 01 passed on
the first attempt. The walker's log stays local.

| # | Finding | What was done |
| --- | --- | --- |
| 1 | Exercise 01's tests leave some ordering rules uncovered. | Fixed in exercises/. |
| 2 | The exercise README is unclear about ignored event types at the start and after a run closes. | Fixed in exercises/. |
| 3 | The backend-tool text says the agent ran a tool; the trace shows only an unexplained snapshot. | Lesson says what the trace holds and that no tool runs, and defines "snapshot". |
| 4 | The lesson implies the `accept` header matters to the starter's encoder; it is ignored. | Lesson says so and cites the encoder. |
| 5 | The frontend-tool experiment mentions a message and a tool list that its command does not print. | Lesson says to add `--full`. |
| 6 | Terms undefined, and "event" used for both the SSE block and the AG-UI event. | Terms defined; "block" for SSE, "event" for AG-UI. |
| 7 | Exercise 00's reading answers a lesson prediction early. | Fixed in exercises/. |
| 8 | The exercise README does not warn about a reference implementation in the checkout. | Fixed in exercises/. |
| 9 | `--explain` repeats one note many times. | Changed in the viewer. |
| 10 | A plain clone gets `main`, which does not yet have lesson 01. | Resolves on merge. |
| 11 | Only one walkthrough section is mentioned. | Lesson names the other three. |
