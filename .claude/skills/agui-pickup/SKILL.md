---
name: agui-pickup
description: ag-ui-practise only. Resume the lab in a fresh session. It reads the session pointer (project memory agui-state.md), specs/progress.md and the current phase spec, checks git, branches, worktrees and CI, runs the gate once it exists, gives a 5-line status, then continues unless a project stop point applies. Use it instead of the global /pickup in this repo, whenever the user says pick up, continue, where are we, or what's next.
---

# agui-pickup: resume ag-ui-practise

1. **Read, in this order:**
   1. project memory `agui-state.md`, the session pointer
   2. `specs/progress.md`, the phase facts
   3. the current phase's `specs/phases/NN-<name>/spec.md`.

   `AGENTS.md` is already loaded through `CLAUDE.md`. Its rules are binding.

   - If the pointer and `progress.md` disagree, `progress.md` and git win. Put the
     difference under **Open**.
   - If there is no pointer, rebuild the state from `progress.md`, the phase spec's
     *Result* and `git log`, and say that the pointer was missing.
2. **Check reality:**
   - `timeout 20 git fetch --quiet`, `git status -sb`, `git worktree list`, `git branch -vv`
     and `git log --oneline -5`. Compare them with the pointer's **Branches** line.
   - `gh run list -L 3`, which shows the latest CI runs. A red run on `main` or `solutions`
     goes under **Open**.
   - The gate:
     - Once `scripts/gate.sh` exists, run `timeout 300 scripts/gate.sh` on the current branch,
       unless the pointer says a background agent is still running one.
     - Before phase 0 is built, say "gate: not built yet".
3. **Reply with five lines:**
   - **Where:** the phase and its stage, and whose turn it is.
   - **Last done:** with SHAs.
   - **Tree:** the branch, clean or dirty, unpushed commits, live worktrees, and the gate and
     CI results.
   - **Open:** blockers and the owner's decisions, or "none".
   - **Next:** the step, who does it, and the model and effort it needs.
4. **Stop after the five lines if any of these hold, and say which one:**
   - The phase spec's status is `awaiting owner review`. Ask for the review; do not build.
   - *Next* builds phase N+1, and `progress.md` does not show phase N's Your turn as passed
     or waived (mission D1). Say the owner's turn is pending, and offer only help that does
     not give the answer away: pointers to the spec pages, or a dry run of the tests.
   - A second waiver would open while one is already open. Ask the owner.
   - *Next* downloads anything outside the project's environment: a model, `llama-server`,
     gitleaks or any other global tool (law 3). Ask first.
   - *Next* needs a real model with a key. The owner exports `ANTHROPIC_API_KEY` in their own
     shell. Never ask them to paste it.
   - *Next* needs a different model or effort from the session's.
   - The gate or CI is red on the branch *Next* builds on.
   - Usage is past the stop line in the global CLAUDE.md, and *Next* launches agents.

   Otherwise, start *Next*.

Never, on any path:

- write or hint at the owner's exercise answer outside `solutions`
- commit on a `turn/NN` branch
- read an API key's value.
