# Roadmap

Phases run one at a time. Each phase goes through these steps, in this order:

1. The phase spec, `specs/phases/NN-<name>/spec.md`, is committed and reviewed by the owner.
2. Tests are written.
3. The code is written.
4. The lesson and walkthrough are written.
5. The phase closes, which takes all of these:
   - a green gate, locally and in CI
   - one review round
   - a learner walk
   - the tag `lesson-NN`
   - the owner's *Your turn*.

The next phase's spec may be drafted while the owner does their turn. Its build waits until
their turn has passed or has been waived (mission D1).

| # | Phase | The owner can explain or write, at the end |
| --- | --- | --- |
| 0 | **Scaffold**: pins, bootstrap, gate, CI, pre-push hook, exercise mechanics, warm-up | What RunAgentInput must carry (warm-up exercise) |
| 1 | **The wire**: a recording tap and viewer in front of the all-features starter | One run, request to last event: the HTTP and SSE framing and the run lifecycle. Writes a lifecycle checker. |
| 2 | **Raw producer**: a Python agent with no AG-UI library; `check` (the schema and the ordering rules as a state machine) | Every ordering rule for messages, steps and errors. Writes a producer route. |
| 3 | **Raw consumer**: a Python client with no AG-UI library; must pass the conformance streams | Chunk expansion, message assembly, truncation, tolerance against fatality. Writes part of the consumer. |
| 4 | **Tools and humans**: backend tools in the stream, frontend tools across two runs, interrupts and resume, cancellation | Who runs a tool, and how its result comes back. Writes a frontend-tool round trip. |
| 5 | **Shared state**: STATE_SNAPSHOT and STATE_DELTA (JSON Patch), MESSAGES_SNAPSHOT | How client and agent stay in sync. Writes the state applier. |
| 6 | **Rich events**: activity, reasoning, subagents, RAW and CUSTOM; the event atlas complete | Every event family. |
| 7 | **SDKs and bindings**: `ag-ui-protocol` producer, `@ag-ui/client` and its middleware, a diff of raw against SDK, the protobuf binding | What the SDKs add and hide. |
| 8 | **A real agent**: Pydantic AI behind the provider switch (scripted, local, anthropic); the tap also records the provider's stream | How a model's stream becomes AG-UI events. |
| 9 | **The user in the loop**: a minimal browser page on `@ag-ui/client` | Streaming text, tool UI, state panel, approve and resume. |

These phases have a precondition:

- **Phase 8:** a 30-minute local-model spike. It needs the owner's approval first, because it
  downloads `llama-server` and a model of about 2.5 GB outside the repo (mission law 3). The
  candidate is Qwen3-4B Q4_K_M, with Qwen3-8B as the fallback. If the owner declines, phase 8
  runs with `scripted` and `anthropic` only.

## Backlog (parked, not promised)

- LangGraph as a second producer, diffed against Pydantic AI.
- An AG-UI agent that calls the sister repo's MCP server (upstream `middlewares/mcp-middleware`).
- A2UI generative UI, together with `a2ui-practise`.
- A custom WebSocket transport, as allowed by the spec's binding contract.
- Subagent events from a real framework.

## Upstream watch

Upstream cuts dated `release/YYYY-MM-DD` tags several times a week, so the lab does not follow
each one. It re-pins only for one of these reasons:

- a new spec version (after 1.0)
- a change in a conformance stream that a lesson relies on
- a security advisory on a pinned package
- a phase that needs a newer SDK.

A re-pin is done as follows:

- It is a phase of its own: spec first, then the new pin, then re-anchored citations, the
  gate, and a walk of the affected lessons.
- The npm and PyPI lockfiles move to the versions released at the same tag.
- A check of upstream is recorded as `audits/upstream-check-<date>.md`.
