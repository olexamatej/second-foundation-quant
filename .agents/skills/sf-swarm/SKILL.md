---
name: sf-swarm
description: "Fan out up to 6 local subagents on open hypotheses or a debug probe, verify their claims and return one decision table. Use only when the user explicitly asks for a swarm or parallel agents."
disable-model-invocation: true
---

# sf-swarm

The lead frames, workers measure on dev, the lead verifies and decides. Workers run locally in the main checkout and share its `runs/`, so the ledger and budgets are global. Every worker's gated run also raises `tried #N` for the whole problem, but the shrink grows only with √(2·ln N), so it does not set the size. The size is set by three limits. Each worker needs its own independent hypothesis, the lead verifies every claim, and parallel evals share the machine's cores; if any eval takes over 60 s, run fewer workers. Partition gets one worker per independent open hypothesis, at most 6. Probe gets at most 5, one per `sf-debug` question.

Open a todo list with one entry per phase before spawning: Frame, Fan out, Verify, Decide.

## 1. Frame
1. **Done predicate** and the table the swarm returns.
2. **Shape**, one per swarm:

   | Shape | Workers get | Each writes | Use when |
   |---|---|---|---|
   | **Partition** | different open hypotheses | its own new `sf_harness/strategies/<idea>.py` | ≥ 2 independent hypotheses |
   | **Probe** | one `sf-debug` question each (measurement, regime, residuals, execution, premise) | nothing (read + dev evals) | a surprise with several possible causes |

3. **Isolation.** By default, each worker owns one new file in the main checkout; disjoint files need no worktree. Use a worktree only when a brief must edit shared code (adapter, `sf_harness/` core, an existing strategy): `git worktree add ../sf-wt/<idea> -b sf/<idea>`, with at most 3 open (check `git worktree list` first).
4. **Brief**, one per worker, standing alone:
   - hypothesis · expected Δ in MDEs · regime it wins in
   - problem, baseline run id, baseline strategy spec
   - the one path it may write (or "read only"), and its worktree if any
   - allowed: `eval --zone dev`, `ablate`, `diagnose`, `stress`; ≤ 5 gated runs
   - off limits: every other file (FINDINGS too), `git commit` in the main checkout, select / holdout, spawning subagents or worktrees
   - follow `sf-experiment` steps 2–4 (the brief is the hypothesis), then report one status:
     `PASS` (`GATE[dev]:` + `VERDICT:` lines verbatim + run id + path) · `ISSUES` (those lines + every problem they show) · `BLOCKED` (what stopped it)

Exit: every brief names one writable path or "read only", and no two briefs share a path.

## 2. Fan out
Spawn all workers in one message, in the background, on the parent model unless the user named one, with your harness's subagent tool (Claude Code `Agent`, Codex `spawn_agent`, OpenCode `task`). If no subagent tool is available, run the briefs yourself, one after another. If a worker drops out, continue with N−1 and note it.

Exit: every worker returned a status or is noted as a dropout.

## 3. Verify
A worker's number is a claim until the ledger backs it (AGENTS.md rule 2).
- Each run id's `runs/summary/<run_id>.json` (`gate` block) must hold the same numbers; `leaderboard` and `ledger` don't show them. A result without a run id, or with numbers that don't match, gets one respawn; a second miss is a **gap**, and a gap is not a pass.
- Re-run the best candidate's eval yourself from the main checkout; expect the same Δ.
- For a probe, each claimed cause needs the harness output line that shows it.

Exit: every row is verified or marked as a gap.

## 4. Decide and clean up
- One table: `worker | idea | run_id | Δ | t vs req | shrink_Δ (tried #N) | status | decision`, decided with the `sf-experiment` step 4 table.
- On KEEP, the lead commits that file (from a worktree, use `git cherry-pick <sha>`). The lead appends every decision entry to FINDINGS (workers write none), then deletes the files that were not kept.
- Remove every worktree with `git worktree remove ../sf-wt/<idea> && git branch -D sf/<idea>`, then run `git worktree prune`.

Exit: FINDINGS updated, `git status` shows only kept work, `git worktree list` shows only the main checkout.

**Reply:** shape · the table · gaps and dropouts · next open hypothesis.
