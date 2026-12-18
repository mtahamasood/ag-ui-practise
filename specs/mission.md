# Mission

**ag-ui-practise** is a public, hands-on lab for learning the AG-UI (Agent–User Interaction)
protocol at the wire level. A tap sits between an AG-UI client and a real agent, records the
HTTP request and every event the agent streams back, and a viewer replays the recording with
the spec and the source behind each event. Every lesson ends with the owner writing a piece
of the protocol themselves.

The lab succeeds when the owner, and any reader who follows it, can predict, read and explain
every event on the wire, and has **written** a producer, a consumer and a tool round-trip of
their own. The lessons assume JSON, a terminal and reading Python. They assume nothing about
SSE, AG-UI or JSON Patch.

## Owner asks (verbatim, typos kept)

| Id | Date | Ask |
| --- | --- | --- |
| A1 | 2026-12-18 | "I want you to see the way the sister repo mcps-practise is organized , how it started , what is its purpose , how it progressed , with respect to the mcp protocol , and plan doing the same for agui protocol (https://docs.ag-ui.com/introduction) in this repo. Use any learnings in the mentioned sister repos history for doing better here if possible. you do not have to use the same programming language as is used in the sister repo. use whateveer best serves the objectives of learning agui hands-on , mentioning this explicitly just in case if it is not clear to you as a meta lesson." |
| A2 | 2026-12-18 | "yes it needs to be a public repo. for using actual API keys , use a secure way for it like getting key through local environment variable in case a real LLM is to be used. Also evaluate other options like having local model a smsall one." |
| A3 | 2026-12-18 | "for local modoel , have it in plan but do not download till i approve , fo the reso go ahead" |

On 2026-12-18 the owner also delegated the remaining open choices to an Opus review combined
with A2. Those choices are the *Decisions* below.

## What the sister repo taught (and how it shaped this one)

`mcps-practise` built phases 1–7 in four days, and then spent five weeks on a final pass of
mutation runs, timing flakes, a heavy-run lock and review records. The owner's own learning
check is still unanswered. It had 7.1k lines of lab code, 15.5k lines of tests and tools, and
10.7k lines of specs and audits. So, here:

- **The pace follows the owner.** Agents can show that a lesson is clear. Only the owner's
  own code shows that the owner learned. That is why each phase's *Your turn* blocks the
  next phase's build.
- **A lean process from day one.** There is no decision register, provenance lint, mutation
  testing or deferred final pass. A phase closes complete, or it does not close.
- **Kept, because each one paid for itself there:**
  - a pinned upstream, with citations checked against it
  - runnable lessons, checked by the gate
  - run output never committed
  - a vertical slice first
  - raw implementations before SDKs, then a diff of the two
  - a learner walk by a fresh agent, which writes its predictions before running
  - answers at the end of a lesson, not under their questions
  - tests that check content and order, never timing.

## Decisions (2026-12-18)

- **D1 Your turn blocks.** The owner's exercise for phase N blocks the build of phase N+1,
  but not the drafting of its spec. A waiver is one line in `specs/progress.md`, with a date
  and a reason. Only one waiver may be open at a time: a second one means stop and ask.
- **D2 Languages.** Python 3.12 is used for the tap, viewer, checker, raw producer, raw
  consumer and agents. TypeScript is used only where AG-UI offers nothing else:
  `@ag-ui/client`, its middleware, and the browser page (phases 7 and 9).
  - Reason: the Python SDK has no client, and the owner reads Python well, so exercise time
    goes into the protocol rather than the language.
  - If wrong: flip the raw consumer (phase 3) to TypeScript.
- **D3 Subject.** The subject is upstream's scripted, LLM-free
  `integrations/server-starter-all-features/python` server, at the pin, unmodified. It is
  AG-UI's counterpart to MCP's "everything" server. Our own agents come from phase 2 on.
- **D4 Oracle.** Upstream's conformance streams (`spec/1.0/conformance/streams`) are the test
  oracle for every consumer the lab or the owner writes.
- **D5 Pins.** `vendor/ag-ui` is a shallow submodule at a `release/…` tag. The Python SDK is
  installed from that same checkout, so the spec, the schema, the subject and the SDK move
  together. A new pin is a phase of its own, never a pointer bump on its own
  (`roadmap.md`, *Upstream watch*).
- **D6 Providers.** Agents that need a model take it from `AGUI_LAB_PROVIDER`:
  - `scripted` is the default, and the only provider in lessons, the gate and CI.
  - `local` is a llama.cpp `llama-server` with a small model. Nothing is downloaded until
    the owner approves (A3).
  - `anthropic` is a Claude model, with the key read from `ANTHROPIC_API_KEY` by the SDK and
    nothing else (A2).
- **D7 Framework.** Pydantic AI is the agent framework. LangGraph is in the backlog.
- **D8 Agents for the work.** The work reuses the global agents `global-builder`,
  `global-adversarial-reviewer` and `global-newcomer-walker`, with this repo's rules given in
  their prompts. It has no repo-specific agents unless a phase needs one.

## Non-goals

- Shipping a client, a server, a package or a release.
- Modifying anything under `vendor/`.
- Teaching JSON, the terminal, Python or TypeScript themselves.
- A devcontainer. Learners install natively on Linux or WSL.
- Committing anything a run produces: traces, logs, model output or walker logs.
- Holding, printing or passing on an API key, and putting model weights in the repo.

## Standing laws

Laws are added only in response to named incidents or owner asks.

1. **Run output is never committed.** Source: the sister repo's `get-env` incident, and A2.
   It is enforced by the gate, the pre-push hook and CI.
2. **Secrets live only in the owner's environment.** Source: A2.
   - The lab never reads an API key itself, never accepts one as an argument, and loads no
     `.env` file.
   - The tap drops `authorization`, `x-api-key`, `cookie`, `set-cookie` and
     `proxy-authorization` headers when it captures them.
   - It is enforced by tests, by gitleaks in CI, and by gitleaks in the pre-push hook when it
     is installed.
3. **Nothing is downloaded outside the project's own environment without the owner's OK.**
   That covers model weights, runtimes and global tools. Source: A3.
