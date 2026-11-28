---
name: sf-swarm
description: "Fan out 2–4 local subagents on open hypotheses, a race, or a debug probe, verify their claims and return one decision table. Use only when the user explicitly asks for a swarm or parallel agents."
disable-model-invocation: true
---

# sf-swarm

The lead frames, workers measure on search, the lead verifies and decides. Workers run locally in the main checkout and share its `runs/`, so the ledger and budgets are global. Every worker's gated run also raises `tried #N` for the whole problem: a wide swarm buys coverage with shrink_Δ, so stay at 2–4 workers.

Open a todo list with one entry per phase before spawning: Frame, Fan out, Verify, Decide.

## 1. Frame
1. **Done predicate** and the table the swarm returns.
2. **Shape**, one per swarm:

   | Shape | Workers get | Each writes | Use when |
   |---|---|---|---|
   | **Partition** | different open hypotheses | its own new `sf_harness/strategies/<idea>.py` | ≥ 2 independent hypotheses |
   | **Race** | the same hypothesis, different implementations | its own new file | one idea, several plausible model families |
   | **Probe** | one `sf-debug` question each (measurement, regime, residuals, execution, premise) | nothing (read + search evals) | a surprise with several possible causes |

   For a Race, declare the selection rule before spawning: best shrink_Δ among `GATE(info): PASS`, ties to the simpler file.
3. **Isolation.** Default: each worker owns one new file in the main checkout; disjoint files need no worktree. A worktree only when a brief must edit shared code (adapter, `sf_harness/` core, an existing strategy): `git worktree add ../sf-wt/<idea> -b sf/<idea>`, at most 3 open (check `git worktree list` first).
4. **Brief**, one per worker, standing alone:
   - hypothesis · expected Δ in MDEs · regime it wins in
   - problem, base run id, base strategy spec
   - the one path it may write (or "read only"), and its worktree if any
   - allowed: `eval --zone search`, `ablate`, `diagnose`, `doctor`; ≤ 5 gated runs
   - off limits: every other file (FINDINGS too), `git commit` in the main checkout, select / holdout, spawning subagents or worktrees
   - follow `sf-experiment` steps 2–4 (the brief is the hypothesis), then report one status:
     `PASS` (`GATE(info):` + `SIGNAL:` lines verbatim + run id + path) · `ISSUES` (those lines + every problem they show) · `BLOCKED` (what stopped it)

Exit: every brief names one writable path or "read only", and no two briefs share a path.

## 2. Fan out
Spawn all workers in one message, in the background, on the parent model unless the user named one, with your harness's subagent tool (Claude Code `Agent`, Codex `spawn_agent`, OpenCode `task`). No subagent tool → run the briefs yourself, one after another. A worker that drops out: continue with N−1 and note it.

Exit: every worker returned a status or is noted as a dropout.

## 3. Verify
A worker's number is a claim until the ledger backs it.
- Each run id's `runs/summary/<run_id>.json` (`gate` block) must hold the same numbers; `leaderboard` and `ledger` don't show them. A result without a run id, or with numbers that don't match, gets one respawn; a second miss is a **gap**, and a gap is not a pass.
- Re-run the best candidate's eval yourself from the main checkout; expect the same Δ.
- Probe: each claimed cause needs the harness output line that shows it.

Exit: every row is verified or marked as a gap.

## 4. Decide and clean up
- One table: `worker | idea | run_id | Δ | t vs req | shrink_Δ (tried #N) | status | decision`, decided with the `sf-experiment` step 4 table (Race: the declared rule).
- KEEP: the lead commits that file (worktree: `git cherry-pick <sha>`). The lead appends every decision entry to FINDINGS (workers write none), then deletes the files that were not kept.
- Every worktree: `git worktree remove ../sf-wt/<idea> && git branch -D sf/<idea>`, then `git worktree prune`.

Exit: FINDINGS updated, `git status` shows only kept work, `git worktree list` shows only the main checkout.

**Reply:** shape · the table · gaps and dropouts · the Race rule if used · next open hypothesis.
