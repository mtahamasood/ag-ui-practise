# Working rules for agents in ag-ui-practise

Read `specs/mission.md` first. It holds the purpose, the owner's asks, the decisions and the
laws. `specs/tech-stack.md` has the stack, the gate and the conventions, and
`specs/roadmap.md` has the phases.

- **Spec before code.** A phase is built only from its `specs/phases/NN-<name>/spec.md`,
  and only after the owner has reviewed it. Departures from a spec are recorded in the
  phase's Result. They are never made silently.
- **The owner's turn blocks.** Do not start building phase N+1 until `specs/progress.md`
  shows phase N's Your turn as passed or waived. Never write, hint at or commit the owner's
  answer on `main` or `turn/NN`. Reference answers go only on `solutions`.
- **Tests first, the gate green.** Run `scripts/gate.sh` before every push. Tests check
  content and order, never timing. Nothing waits with `sleep`.
- **Laws.** Never commit run output (`runs/`, traces, logs, model output). Never read,
  print, accept or store an API key. Download nothing outside the project's own
  environment (model weights, runtimes, global tools) without the owner's OK.
- **Citations.** Cite pinned upstream as `` `vendor:<path>:<line>` "fragment" ``, and
  measure the line against the checkout. Never write a line number from memory.
- **Lean.** One review round per phase, by a different model from the builder, capped at
  1/3 of the effort. Blockers and majors are fixed; everything else is one line under
  *Accepted limits*. No mutation testing, and no decision registers.
- **Learner walks** use `global-newcomer-walker` in a clean clone. The walker writes its
  predictions before running, and its log stays local.
