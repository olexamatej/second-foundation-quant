---
name: sf-swarm
description: "Run 2–3 hypotheses in parallel with local subagents, one git worktree each, aggregated into one table by the lead. Use only when the user explicitly asks for a swarm or parallel worktrees."
disable-model-invocation: true
---

# sf-swarm

Opt-in only: the user asked for it in the current turn. The lead fans out, workers search, the lead decides. Every checkout of the repo shares one `runs/` and `data/` (`harness_home()` resolves to the main checkout), so the ledger, `tried #N` and the budgets are global across worktrees.

## 1. Frame (lead, main checkout)
`git worktree list`: with 3 worktrees already open, clean up (step 4) before adding one. Pick ≤ 3 Queue rows, minus the worktrees already open, that touch different files. For each, write a brief: hypothesis with expected Δ and regime, base run id, the one file the worker owns (`src/strategies/<idea>.py`), and the completion criterion "`SIGNAL:` line for the flag".
Exit: one brief per worker, no two workers owning the same file, ≤ 3 worktrees in total.

## 2. Fan out
For each brief, create a worktree on its own branch, then start a local subagent with your harness's subagent tool, working directory set to that worktree:

```bash
git worktree add ../sf-wt/<idea> -b sf/<idea>   # from the main checkout
cd ../sf-wt/<idea> && uv run sf-harness selfcheck --problem <p>   # builds its own .venv
```

Each worker runs `sf-experiment` steps 1–4 on **search only**, commits its strategy file on `sf/<idea>`, and ends with exactly one status:
- `PASS`: `SIGNAL:` line verbatim + run id + commit sha
- `ISSUES`: the `SIGNAL:` line + what looked wrong
- `BLOCKED`: what stopped it

Exit: every worker returned one status.

## 3. Aggregate (lead)
`leaderboard` lists every worker's run. Build one table: `idea | run_id | Δ | t vs req | shrink_Δ (tried #N) | status`. Decide each row with the `sf-experiment` step 4 table. `tried #N` already counts every worker's search runs, so read shrink_Δ, not raw Δ.
Exit: one decision per row.

## 4. Merge and clean up (lead)
- KEEP: `git cherry-pick <sha>` (or `git merge sf/<idea>`) into main, re-run the eval from the main checkout, expect the same Δ.
- Everything else: record it in FINDINGS and drop it.
- `git worktree remove ../sf-wt/<idea> && git branch -D sf/<idea>`, then `git worktree prune`.

Exit: `git worktree list` shows only the worktrees still running.

Guardrails: one agent per checkout; workers never create worktrees or subagents themselves; workers never run `--zone select` or `--zone holdout` (two at once race the budget count).

**Reply:** the aggregated table · decisions · merged shas · worktrees still open.
