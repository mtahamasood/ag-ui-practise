---
name: agui-handoff
description: ag-ui-practise only. Prepare a safe break before /clear, exiting, a long pause, or launching builder, reviewer or walker agents. It checks agents, worktrees, branches and the lab's laws, brings specs/progress.md up to date, and writes the session pointer to project memory agui-state.md. Use it instead of the global /handoff in this repo, whenever the user says handoff, wrap up, break, "safe to clear?", or "can I resume later?".
---

# agui-handoff: a safe break in ag-ui-practise

The saved state lives in two places, and nowhere else:

- **`specs/progress.md`** (tracked, public) holds the phase facts: each phase's status, its Your
  turn result or waiver, and its CI run id. Update it only when a fact changed, and commit it
  together with the work it describes.
- **Project memory `agui-state.md`** (local) holds the session pointer: where the work stopped
  and the exact next step. Overwrite it on every handoff, and keep one line for it in
  `MEMORY.md`. Never write a session pointer into a tracked file.

Do the steps in order. If a step says stop, report and stop.

1. **Agents and background work.**
   - List any running background agents and tasks: `global-builder` worktrees, a
     `global-adversarial-reviewer` round, a `global-newcomer-walker` clone, or a gate run.
     While one is still running, the break is **not safe**: name it and stop.
   - Kill only the background shells and watchers this session started, then confirm with
     `ps -o pid,etime,args`.
   - Check usage with the command in the global CLAUDE.md, and record it in the pointer.
2. **Git.** Run `git status -sb`, `git worktree list`, `git branch -vv` and
   `git log --oneline -5`.
   - Report uncommitted or unpushed work, and ask before you commit or push. Never commit on
     your own.
   - **`turn/NN` branches belong to the owner.** Never commit, rebase or push on them.
   - **`solutions` holds reference answers.** Nothing from it may reach `main`, a
     `phase-NN-*` branch or a `turn/NN` branch. Check with `git log main..solutions` and its
     reverse that no answer file was merged the wrong way.
   - Worktrees under `.claude/worktrees/` with unmerged work: name them. Do not remove them.
3. **The laws, before anything is committed.**
   - Nothing under `runs/`, no trace-shaped file, no `.env*` file and no model file
     (`*.gguf`, `models/`) is staged or tracked.
   - Once phase 0 is built, run `scripts/gate.sh`'s G6 check (`tools/check_no_run_output.py`).
     Before that, check by hand with `git status --short` and `git diff --cached --name-only`.
   - If anything that looks like a key turns up anywhere, stop and tell the owner. Do not
     try to scrub it yourself.
4. **Records.** Check that `specs/progress.md` and the current phase spec's *Result*
   (`Status:`, CI run id, *Accepted limits*) match what actually happened. Check that every
   tag `lesson-NN` the records claim exists (`git tag -l 'lesson-*'`). Fix only what is
   provably wrong, and say what you fixed.
5. **Session pointer.** Overwrite memory `agui-state.md` (type `project`) with exactly these
   lines:
   - **Phase:** NN and its name, and the stage. The stage is one of: `spec drafting`,
     `spec awaiting owner review`, `build`, `review`, `learner walk`, `close`,
     `owner's turn`.
   - **Your turn:** each open exercise, as pending, passed (with its commit) or waived (with
     its date). Also the open waiver count, which must be 0 or 1.
   - **Done:** what this session did, with commit SHAs.
   - **Next:** the exact next step, and who does it: the owner, you, or which global agent
     (`global-builder`, `global-adversarial-reviewer` or `global-newcomer-walker`). Give the
     model and effort, and whether a fresh session is better.
   - **Gated on:** whatever blocks *Next*, or "nothing". It can be any of these:
     - the owner's spec review
     - the owner's Your turn (mission D1)
     - an approval under law 3, for a model, a runtime or gitleaks on this machine
     - a CI run.
   - **Open:** the owner's decisions and questions, or "none".
   - **Branches:** the current branch and whether it is pushed, plus every other live branch
     (`phase-NN-*`, `specs-*`, `turn/NN`, `solutions`) and worktree with its state.
   - **Usage:** the 5-hour and 7-day percentages, and how old the snapshot is.
6. **Report in four lines:**
   - safe to break: yes or no, and why
   - what to commit or push first, if anything
   - whether a full restart is needed: yes when `.claude/skills/`, `.claude/agents/` or the
     settings changed this session ("exit and run `claude` again")
   - how to resume: `/agui-pickup` in a fresh session.
