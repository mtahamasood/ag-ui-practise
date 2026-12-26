# Walkthrough 01: the wire, event by event

One section for each run fixture in `tests/fixtures/runs/`. Each note says why an event is
there and where the spec says so. Read them next to your own trace, from the repo root:

```console
python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)" --explain docs/walkthrough/01-the-wire.md#hello
```

`vendor:` in a citation means the folder `vendor/ag-ui/`.

## hello

- `RUN_STARTED r1`: The agent accepted the input and opened the run. It repeats your `threadId` and `runId`, and adds the protocol version it speaks.
  `vendor:docs/spec/1.0/events/lifecycle.mdx:33` "Opens the run."
- `TEXT_MESSAGE_START m1`: A new message begins. It gets an id of its own, so later events can say which message they belong to.
  `vendor:docs/spec/1.0/events/text-messages.mdx:25` "Opens a message."
- `TEXT_MESSAGE_CONTENT m1 *`: One more piece of the text. You add each `delta` to the end of what you already have.
  `vendor:docs/spec/1.0/events/text-messages.mdx:42` "Extends the open message."
- `TEXT_MESSAGE_END m1`: This message has all its text for now.
  `vendor:docs/spec/1.0/events/text-messages.mdx:55` "Closes the message."
- `RUN_FINISHED r1`: The run is over and did not fail. It has no `outcome`, and that means success.
  `vendor:docs/spec/1.0/events/lifecycle.mdx:48` "outcome means success"

## frontend-tool

- `RUN_STARTED r1`: Opens the run, as in `hello`. The message text `tool` made the starter take another branch.
  `vendor:docs/spec/1.0/events/lifecycle.mdx:33` "Opens the run."
- `TOOL_CALL_START tc1`: The agent asks for a tool that your input listed in `tools`. The application must run it, not the agent.
  `vendor:docs/spec/1.0/events/tool-calls.mdx:25` "Opens a call."
- `TOOL_CALL_ARGS tc1 *`: The arguments, as a piece of text. Here the starter sends them in one piece; a model would often send several.
  `vendor:docs/spec/1.0/events/tool-calls.mdx:44` "Extends the open call."
- `TOOL_CALL_END tc1`: The argument text is complete. Only now may the application act on it.
  `vendor:docs/spec/1.0/events/tool-calls.mdx:50` "MUST NOT act on the arguments"
- `RUN_FINISHED r1`: The run ends with the call unanswered, and that is normal. The agent cannot answer a frontend tool itself.
  `vendor:docs/spec/1.0/events/tool-calls.mdx:162` "MUST NOT answer it"

## backend-tool

- `RUN_STARTED r1`: Opens the run. The message text `backend_tool` picks this branch.
  `vendor:docs/spec/1.0/events/lifecycle.mdx:33` "Opens the run."
- `MESSAGES_SNAPSHOT`: The whole conversation in one event: your message, the agent's tool call and the tool's result. The starter did not stream any of them.
  `vendor:docs/spec/1.0/events/state.mdx:30` "The complete set of messages"
- `RUN_FINISHED r1`: The run is over. The tool already has its result, so nothing is left for the application to answer.
  `vendor:docs/spec/1.0/events/lifecycle.mdx:44` "Closes a run that did not fail"

## bad-input

- `HTTP 422`: The input has no `runId`, so the server refused it before any run started. You get an ordinary HTTP error with a JSON body, and no events.
  `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:43` "is an HTTP error status"
