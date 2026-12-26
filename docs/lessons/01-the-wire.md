# Lesson 01: the wire

One run of an agent, from the request to its last event, as it travels over HTTP. You need
JSON, a terminal and some Python. You need nothing about AG-UI or server-sent events.

Do the set-up in the [README](../../README.md#set-up) first. Run every command from the repo
root.

## Goal

After this lesson you can record a run, read it line by line, and tell a whole run from a
broken one.

Five words come first.

- **Producer**: the agent side. It sends events.
- **Consumer**: the application side. It asks the agent for work and reads the events. A chat
  page is one example.
- **Run**: one piece of work the agent does when the consumer asks, such as answering one
  message.
- **Thread**: a conversation. It can hold many runs.
- **SSE** (server-sent events): a plain-text format in which a server sends a series of
  messages, called events. Each event is one or more lines of text, and a blank line ends it.

AG-UI is the protocol that says which events a producer sends, and what they mean.

In this lesson the producer is AG-UI's own starter server, a small Python program with no
language model in it. It gives scripted answers, so you can predict them.

## Predict

Write your answers down before you run anything. The consumer sends one message, `hello`.

1. How many HTTP requests and responses does one run take?
2. How does the consumer know the run is over?
3. Is one SSE event always one network read?
4. What happens when the request has no `runId`?

## Run

Record one run:

<!-- run -->
```console
$ scripts/record.sh hello
```

<!-- expect -->
```text
trace: runs/
```

This did four things.

- It started the starter server on a private Unix socket. Nothing listens on your network.
- It started the **tap**, a small proxy that sits between consumer and producer. The tap
  writes down everything that passes.
- It sent the request in `tests/fixtures/runs/hello.json` through the tap.
- It stopped both and printed where the recording is. The recording is called a **trace**.

The reply takes a few seconds to arrive, because the starter counts down slowly.

## Read the trace

The viewer turns a trace into readable lines. `record.sh` printed the exact command. The
command below picks your newest `hello` trace, so you can copy it as it is. Folder names
start with the date and time, so the last one in the list is the newest.

<!-- run -->
```console
$ python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)"
```

<!-- expect -->
```text
request:  POST /agentic_chat  threadId=t1 runId=r1 messages=1
response: HTTP 200 text/event-stream; charset=utf-8
```

Read your own output next to the rest of this section.

### The request

The consumer sends an HTTP `POST`. Its body is one JSON object called `RunAgentInput`. Look
at it with `--full`, which prints the headers and the JSON. `--real-ids` keeps the ids as
they were sent.

<!-- run -->
```console
$ python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)" --full --real-ids | sed -n '1,/^response:/p'
```

<!-- expect -->
```text
"threadId": "thread-hello",
  "runId": "run-hello",
```

| Member | What it says |
| --- | --- |
| `threadId` | which conversation this is |
| `runId` | which run the consumer is asking for |
| `protocolVersion` | the AG-UI version the consumer speaks |
| `messages` | the conversation so far; here, your one `hello` |
| `tools` | things the application can do for the agent; none here |
| `context` | extra information for the agent; none here |
| `state` | data the two sides share; empty here |
| `forwardedProps` | anything else the application wants to pass on |

The `accept: text/event-stream` header says the consumer wants the answer as SSE.

### The response

The second line of the trace is the start of the answer: status `200`, and the content type
`text/event-stream`. The body is not there yet. It arrives a piece at a time.

### The events

Without `--real-ids`, the viewer renames long ids to short ones: `t1` for the thread, `r1`
for the run, `m1` for a message. Ids are opaque strings, so only "same or different" matters.

You should see this shape:

| Events | What happens |
| --- | --- |
| `RUN_STARTED` | the run `r1` on thread `t1` begins |
| `TEXT_MESSAGE_START` | a new message `m1` begins |
| `TEXT_MESSAGE_CONTENT`, many times | the text of `m1`, one piece each |
| `TEXT_MESSAGE_END` | the message `m1` is finished |
| `RUN_FINISHED` | the run `r1` is over |

The pieces of text are called **deltas**. Join them in order and you get the whole message.
Look at the `ms` column too. It counts milliseconds since the tap started. Some lines arrive
together, and others arrive one by one with a gap. The consumer could show each piece as
soon as it came.

The last line says `complete`.

Each event is one JSON object. `--full` shows them:

<!-- run -->
```console
$ python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)" --full | grep -A3 '"type": "TEXT_MESSAGE_START"'
```

<!-- expect -->
```text
"type": "TEXT_MESSAGE_START",
  "messageId": "m1",
  "role": "assistant"
```

For a note on each event, and the rule in the spec behind it, ask the viewer to explain the
trace:

<!-- run -->
```console
$ python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)" --explain docs/walkthrough/01-the-wire.md#hello
```

<!-- expect -->
```text
complete
```

### Framing marks

The network delivers the body in **chunks**. One chunk is what one read returned. The `seq`
column is the number of the trace record that holds the chunk which completed the event.

The viewer adds a mark when chunks and events do not line up:

- `[split: chunks 3-4]`: the event began in one chunk and ended in a later one.
- `[2 events in this chunk]`: one read brought two events.

On your own machine you will probably see neither mark. Nothing promises that, and the last
experiment shows what the reader must do.

## Read the source

Now find where those bytes came from. Paths after `vendor:` are inside `vendor/ag-ui/`.

The starter's chat handler receives the input already parsed. The type on the argument makes
the web framework check the JSON before the handler runs:
`vendor:integrations/server-starter-all-features/python/examples/example_server/agentic_chat.py:31` "input_data: RunAgentInput"

It makes an encoder from the consumer's `accept` header:
`vendor:integrations/server-starter-all-features/python/examples/example_server/agentic_chat.py:37` "encoder = EventEncoder(accept=accept_header)"

Every event is built as a Python object, encoded and `yield`ed. A `yield` hands one piece to
the web server, which can send it at once. The first one declares the producer's version:
`vendor:integrations/server-starter-all-features/python/examples/example_server/agentic_chat.py:57` "protocol_version=PROTOCOL_VERSION,"

`hello` is not one of the starter's special words, so it takes the last branch:
`vendor:integrations/server-starter-all-features/python/examples/example_server/agentic_chat.py:73` "yield encoder.encode(event)"

The pauses you saw in the `ms` column are written into the script:
`vendor:integrations/server-starter-all-features/python/examples/example_server/agentic_chat.py:116` "await asyncio.sleep(0.3)"

The encoder sets the content type of the response:
`vendor:sdks/python/ag_ui/encoder/encoder.py:20` "return \"text/event-stream\""

This one line is the whole of SSE as a producer writes it. It is `data: `, the event as
JSON, and a blank line:
`vendor:sdks/python/ag_ui/encoder/encoder.py:36` "return f\"data: {event.model_dump_json(by_alias=True)}\\n\\n\""

`by_alias=True` is why Python's `run_id` travels as `runId`:
`vendor:sdks/python/ag_ui/_generated/models.py:46` "alias_generator=to_camel,"

The spec says the same from the protocol's side:
`vendor:docs/spec/1.0/basic/transports/http-sse.mdx:23` "Each SSE event's `data` payload is exactly one protocol event"

The spec pages link to each other with site addresses. A link to `/spec/1.0/<page>` is the
file `vendor/ag-ui/docs/spec/1.0/<page>.mdx`.

## Experiments

Change one thing at a time. Guess what you will see, then look.

### A tool the application must run

Here the message is `tool`, and the request lists a tool that changes the page background.

<!-- run -->
```console
$ scripts/record.sh frontend-tool
$ python3 -m tap.show "$(ls runs/*-frontend-tool/trace.jsonl | tail -n 1)"
```

<!-- expect -->
```text
TOOL_CALL_START
```

The agent asks for the tool and the run ends. It never says whether the background changed.
That is the application's job. Phase 4 of this lab follows the call further.

### A tool the agent ran itself

<!-- run -->
```console
$ scripts/record.sh backend-tool
$ python3 -m tap.show "$(ls runs/*-backend-tool/trace.jsonl | tail -n 1)" --full --real-ids
```

<!-- expect -->
```text
"type": "MESSAGES_SNAPSHOT",
```

One event carries a list of whole messages, including the call and its result. `--real-ids`
is used here so that you can match the call's `id` with the result's `toolCallId`.

### A request the server refuses

The request in `tests/fixtures/runs/bad-input.json` has no `runId`.

<!-- run -->
```console
$ scripts/record.sh bad-input
$ python3 -m tap.show "$(ls runs/*-bad-input/trace.jsonl | tail -n 1)"
```

<!-- expect -->
```text
rejected (HTTP 422, no event stream)
```

Read the body. It names the member that is missing.

### A connection that breaks

`--cut-after 3` tells the tap to drop the connection after the third event. The second word,
`cut`, names the trace.

<!-- run -->
```console
$ scripts/record.sh hello cut --cut-after 3
$ python3 -m tap.show "$(ls runs/*-cut/trace.jsonl | tail -n 1)"
```

<!-- expect -->
```text
truncated (stream ended without RUN_FINISHED or RUN_ERROR)
```

The status was still `200`. Every event that arrived is good. But nothing says the run
ended, so the consumer can see that the run is **truncated**: cut short.

### Chunks and events

`--raw` prints each chunk as it was read, with every line break shown as `\n`.

<!-- run -->
```console
$ python3 -m tap.show "$(ls runs/*-hello/trace.jsonl | tail -n 1)" --raw
```

<!-- expect -->
```text
RUN_STARTED           t1 r1
```

Find the `\n\n` at the end of an event. That is the blank line.

You cannot make your network split an event on demand. You can hand one to the lab's SSE
reader in two halves:

<!-- run -->
```console
$ python3 -c 'from tap.sse import Splitter
s = Splitter()
print(s.feed(b"data: {\"type\":", 1))
print(s.feed(b"\"RUN_FINISHED\"}\n\n", 2))'
```

<!-- expect -->
```text
[]
[Block(data='{"type":"RUN_FINISHED"}', ignored=(), first_chunk=1, last_chunk=2)]
```

The first half gives nothing back. The reader keeps it and waits for the blank line. The
reader is in [`tap/sse.py`](../../tap/sse.py), and it is short.

## Your turn

The viewer shows a run. It does not judge whether the producer behaved. A consumer has to,
because it cannot take a stream on trust.

In exercise 01 you write `first_fatal`. It takes a list of events and names the first one
that breaks the protocol, or returns `None` when the stream is legal. The rules are in the
spec's pages, not in this lesson. Start with
[exercises/01-wire/README.md](../../exercises/01-wire/README.md).

```console
$ scripts/your-turn.sh 01
```

## Check yourself

1. A response has status `200` and several events, and then the connection closes. What do
   you look for before you call the run a success?
2. You join the `delta` values of one message. Which events do they come from, and in what
   order?
3. Your program reads the network and gets half a line of a `data:` field. What should it do?
4. Why can a refused request not report its problem as an event?
5. In the `frontend-tool` run, who is expected to change the background?

## Answers

### Predict

1. One request and one response. The response stays open, and all the run's events travel in
   it, one after another.
2. An event says so: `RUN_FINISHED`, or `RUN_ERROR` when the run failed. A `200` status or a
   closed connection does not say it.
   `vendor:docs/spec/1.0/basic/transports/index.mdx:51` "A consumer whose stream ends without a terminal event"
3. No. A read can bring part of an event, one event or several. Only the blank line ends an
   event. Your trace may have shown one event per chunk, but nothing promises it.
4. The server answers with an HTTP error, here `422`, and a JSON body. No run starts and no
   events are sent.
   `vendor:docs/spec/1.0/basic/transports/http-sse.mdx:43` "is an HTTP error status"

### Check yourself

1. A `RUN_FINISHED` for your run. Without it, and without `RUN_ERROR`, the run is truncated.
2. From the `TEXT_MESSAGE_CONTENT` events with that `messageId`, in the order they arrived.
3. Keep it, read again, and act only when the blank line has arrived.
4. Events travel in the stream, and there is no stream: the run never started.
5. The application. The agent only asks for the call.
