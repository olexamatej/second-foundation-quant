# AGENTS.md: hard rules

See `GLOSSARY.md` for terms (zones, gate, VERDICT, tried #N, lines, decisions). Zones: `dev` (free) · `select` (10 queries/problem) · `holdout` (2, locked; optional).

1. **Holdout is locked.** Read, slice, plot or run `--zone holdout` only with explicit user approval in the current turn.
2. **Single source of truth.** Every reported number comes from `sf-harness eval|ablate`. The causality probe and the budgets are automatic. The adapter's `feature_cols` must list every column known at gate closure, and `--no-causality-check` works on dev only. A number an agent reports is a claim until its run id's `runs/summary/<run_id>.json` shows the same value. Read runs through `leaderboard`, `ledger` and `diagnose`, never by listing or grepping `runs/`.
3. **One mechanic = one flag** in `strategy.DEFAULTS`; defaults reproduce the base, so all flags off prints `[IDENTICAL]`.
4. **The gate decides.** KEEP needs `GATE[dev]: PASS` with no `WORSE`/`NOISE` tag (`LIKELY WINNER'S CURSE` is a note on dev and blocks only a select candidate); PROMOTE needs select `GATE: PASS` against the current champion `*` (the free baseline only before the first PASS). `ablate`/`perturb` run on dev only.
5. **FINDINGS.md is an append-only log.** Write a `HYPOTHESIS` entry before a run and a decision entry (`KEEP` / `HOLD` / `KILL` / `PROMOTE`) after it, linked by slug. Append only with `cat >> FINDINGS.md <<'EOF'`, never by rewriting the file; parallel appends then merge without conflicts. The ledger already holds every run.
6. **Own path, no worktrees by default.** Parallel agents share the main checkout; each writes only its own new file (`sf_harness/strategies/<idea>.py`) or nothing, and only the lead commits. Use a worktree only when an agent must edit shared code, through `sf-swarm`, with ≤ 3 open. Worktrees share the main checkout's `runs/` and `data/`.
7. **Tests are temporary.** Verify a change with a throwaway check (a script in `/tmp`, a CLI run), then delete it; never commit a test. `selfcheck --problem <p>` is the only standing check.
8. **Conventional Commits.** Use `type(scope): imperative summary`, one logical change per commit. Types: `feat` `fix` `perf` `refactor` `docs` `chore`. Scope = the strategy, problem or module (`feat(ridge): add hour-of-day flag`). A kept experiment puts its evidence in the body: run id, `VERDICT:` line.
9. **Push directly to `master`.** Rebase on the latest `origin/master` and push with `git push origin HEAD:master`. Do not create pull requests for this repository.

## Phases (T = total time)
Lines are hats, not people (`GLOSSARY.md`): Eval · Data · Exploit · Explore.

| Phase | Work | Ends when |
|---|---|---|
| Setup | `sf-discover` ∥ `sf-setup` | every `SETUP_DECISIONS.md` item decided, cent parity, blind scorer and as-of checks agree, valid submit, ceiling, 3+ open hypotheses |
| Experiment | Exploit ∥ Explore, `sf-experiment` loop | the last ~25% of T starts (spend ≤ 3 select queries before then) |
| Robustness | `sf-robustness` | freeze parity, select PASS, holdout 1× (if there is one) |

Live market (a bid every tick): start with `sf-live`, which runs a fast subset of Setup until the bot bids, then these phases in full while it runs.

## Hackathon infrastructure

> **VM outage (since 2026-11-28 23:45 UTC).** The VM `sf-hackathon` (`10.77.42.1`, WireGuard via `hackathon-vpn.lufy.cz`) is down. So are everything at `http://10.77.42.1/...`, SSH / `ssh sf-vm`, the VM bot, indexer and PnL services, and note-mcp (`note-mcp.lufy.cz`). Don't try to reach them. Use the failover on padi's Hetzner host ([inventory](docs/INFRASTRUCTURE.md#service-inventory), [evals](docs/INFRASTRUCTURE.md#run-evals-during-the-vm-outage)):
> - Strategy Lab and agent API: `https://sf.krejzac.cz` (public, no VPN, same routes as `/dashboard/` on the VM). Read-only: it can't submit evals, and our own orders, fills and the per-strategy Oracle split are missing.
> - Dev evals: `export SF_EVAL_HUB_URL=https://sf-eval.krejzac.cz` plus `SF_EVAL_HUB_TOKEN` (ask padi, never write the value anywhere), then `git pull` and `python3 scripts/remote_eval.py status|eval|replay|pull` (MetaCentrum `meta-hildor4`, 16 slots; submit variants in parallel without `--wait`).
> - Live market index: `data/market_index/live.sqlite3` on that host, feeding the dashboard and the hub.
> - Live orders: the team bot runs on ramsay's machine. Nobody else starts `bot/run.py` or calls write endpoints.
> - Dashboard deploys: pushes to `master` that touch `dashboard/`, `sf_harness/`, `bot/` or `kit/` auto-deploy (`.github/workflows/failover-dashboard.yml`).
> - Suspended until the VM returns, unless the user decides otherwise: `--zone select` queries, VM-side checks and gating against the VM ledger. Dev evals still gate against a baseline run on the same hub.
>
> When the VM returns, delete this note and the "(outage: …)" remarks below.

**Services.** Read the [infrastructure runbook](docs/INFRASTRUCTURE.md) for VM access, deployments, dashboard hosting, or VPN troubleshooting. Use your own [private access bundle and pinned SSH host key](docs/INFRASTRUCTURE.md#connect-to-the-vm). If the bundle is missing, ask the operator where it was extracted. Keep credentials out of Git and tool output.

When adding, changing, moving, or retiring a deployed service, update the [service inventory](docs/INFRASTRUCTURE.md#service-inventory) and affected runbook steps in the same change. Follow the [verification steps](docs/INFRASTRUCTURE.md#keep-the-service-inventory-current) before calling the deployment complete.

- **No local evals or tests (hard rule).** NEVER run `sf-harness eval|ablate|perturb`, bot backtests, pytest, or heavy tests on the local laptop/workstation. Always run them either on **MetaCentrum** (preferred for dev evals via Eval Hub / Dashboard API / `scripts/remote_eval.py`) or over SSH on the **VM** (`sf-hackathon` at `10.77.42.1` in `/srv/hackathon/apps/second-foundation-quant`). (outage: MetaCentrum through `scripts/remote_eval.py` with `SF_EVAL_HUB_URL=https://sf-eval.krejzac.cz` is the only option.)
- **Main evaluator (VM).** Run select queries, VM-side checks, and fallback dev evals over SSH on `sf-hackathon` at `10.77.42.1` in `/srv/hackathon/apps/second-foundation-quant`, where canonical `data/` and `runs/` live. Use the VM ledger and baselines for comparisons. The Eval line runs `select` there one query at a time under the existing gate and budget rules. (outage: unavailable; select queries and VM-ledger comparisons wait for the VM unless the user decides otherwise.)
- **MetaCentrum remote dev evals (Dashboard & API).** Submit dev evaluations to MetaCentrum either from the dashboard UI (**Testy strategií → Spustit eval na MetaCentru**), via the Dashboard API (`http://10.77.42.1/dashboard/api/eval-jobs`), via the Eval Hub API (`http://10.77.42.1/eval-hub/api/jobs`), or via `python3 scripts/remote_eval.py`. (outage: only `remote_eval.py` against `https://sf-eval.krejzac.cz` with `SF_EVAL_HUB_TOKEN` works; the Dashboard API and `10.77.42.1` URLs below are down, and `https://sf.krejzac.cz/api/eval-jobs` is disabled.)
  - **Datasets:** Every market eval targets either `dataset="historical"` (`problem="market_historical"`, original history archive only) or `dataset="full"` (`problem="market_full"`, original archive + all captured settled live rounds from `live.sqlite3`).
  - **Submit via CLI (auto-bundles local `sf_harness/` + `bot/`):**
    `python3 scripts/remote_eval.py eval --dataset full --strategy sf_harness.strategies.live_bots:v2rs --baseline <run_id> --note "<slug>" --wait`
    (use `--dataset historical` for archive-only, `--start YYYY-MM-DD --stop YYYY-MM-DD` to slice, `--params '{...}'`, `--pull` to fetch summary/artifact locally).
  - **Submit via Dashboard API:**
    `curl -fsS -X POST http://10.77.42.1/dashboard/api/eval-jobs -H 'Content-Type: application/json' -d '{"dataset":"full","strategy":"v2rs","note":"<slug>"}'`
    Then poll `GET http://10.77.42.1/dashboard/api/eval-jobs/{job_id}` until `status` is `done` or `failed`, and read `result.run_id` + `GET http://10.77.42.1/dashboard/api/runs/{run_id}` (note: when submitting uncommitted local code changes, use `scripts/remote_eval.py` or pass `bundle_tar_gz_b64` so the worker receives your overlay).
  - **Check workers & queue:** `GET http://10.77.42.1/dashboard/api/eval-jobs` or `python3 scripts/remote_eval.py status`.
- **Strategy Lab.** Open [the VPN dashboard](http://10.77.42.1/dashboard/) for market history, MetaCentrum eval submission, **Latest tests**, and harness runs. (outage: use https://sf.krejzac.cz, read-only.)
- **Live orders.** Use offline backtests on MetaCentrum or the VM for experiments. Leave the VM order writer off while the team bot is running elsewhere. (outage: the team bot runs on ramsay's machine; nobody else starts `bot/run.py` or calls write endpoints.)

### Strategy Lab API for analysis

On WireGuard, start at the [agent API catalog](http://10.77.42.1/dashboard/api/agent/v1) with `curl -fsS`. Catalog paths are relative to `http://10.77.42.1/dashboard/`. (outage: use https://sf.krejzac.cz/api/agent/v1 with paths relative to `https://sf.krejzac.cz/`, no VPN. `links.execution` and other own-bot views are missing there.)

- To analyze a round, find its ID with `api/agent/v1/rounds?day=YYYY-MM-DD`, open `api/agent/v1/rounds/{round_id}`, then follow `links.execution` for our orders and fills. Check the release and execution status before joining records.
- For all teams and daily PnL, read `api/agent/v1/teams?days=all`. Join `daily[].published_pnl_eur` to `teams[].team_id`. For a specific day, read `api/teams/day?day=YYYY-MM-DD`.
- For our gap to Oracle, read `api/agent/v1/oracle-gap?days=7` and sort breakdowns by `gap_eur`. Check `paired_hours` and `position_hours` first. Use `api/oracle/parts` for live `lacks` and historical strategy scorecards, then `api/market/analysis?day=YYYY-MM-DD` or the catalog's market and weather routes for the underlying inputs.
- Pin `end=YYYY-MM-DD` for reproducible delivery windows. Cite endpoint, UTC window, coverage, Oracle model and run IDs where applicable. Published team PnL and hindsight diagnostics inform hypotheses. Report strategy performance and gate decisions from verified harness runs under rule 2.

See the [API fields, models and examples](docs/STRATEGY_LAB_API.md).

## Evaluation gate (anti-overfitting)
Applies to every change to the live auction strategy (`bot/`), in addition to rule 4.
- **Score = total EUR PnL.** ~75–80% of the remaining score comes from the 180 MW phase (04:00–08:00 CET); the rest is at 60 MW. Judge changes in €/day at 60 and 180 MW. 20 MW results are not decision evidence.
- **Ship only if all of these hold:**
  - Fresh live data gives t ≥ 2.5 on the paired daily Δ against the live strategy, re-cleared on the live curves with `bot/impact.clear_with_order`.
  - The history Δ (2023-07..2024-12) is not negative.
  - The change wins at all three self-impact K values (0.0087, 0.02 and 0.028 €/MWh per MW, combined). State which K each number uses.
  - It survives dropping the top-5 days.
  - The report gives the count of positive and negative months.
- **History is a sign check only.** ~80 variants were already tuned on it (Bonferroni req t ≈ 3.24, `research/decide_drift/part2_out.txt`), so do not search for new signals there. Overlapping 30/90/550-day windows are not independent evidence. Example: solar had hist t 1.04 (`research/solar180/summary.md`) but live t −1.72 (`research/solar_live_eval/README.md`).
- **Pre-register.** Write the decision rule (result → action) in the research README before you look at the result.
- **Two different Ks.** Self-impact K (above) is not the drift strength `K = 0.5` (`SF_V2RB_K`) in `bot/strategy_v2rb.py`.

## Exploit trap
- Explore is gated against Exploit's clean core (no overlays), in a fixed slot agreed up front (≈ 20% of T).
- **Stall trigger.** If 2–3 oracle-backed hypotheses in a row on Exploit come back `NOISE`, stop patching and move that hat to Explore.
- **Blend** (Eval). Once Explore has a dev best, before Robustness, gate a 50/50 blend against each; if it beats both at t ≥ req, it is the new best. Correlation doesn't predict it (at 0.945, a blend still won at t=2.29).
- ~80% of Experiment time goes to structural changes, not flags.

## Team (one machine per person)
- Each person runs agents only on their own machine.
- Sync through git. After every decision, and at least every ~30 minutes, commit your strategy file, `runs/summary/` and FINDINGS, then run `git pull --rebase --autostash && git push`. `data/` is not in git, so everyone uses the same files from the shared drive.
- The adapter is locked once Setup ends. Only Eval changes it and tells the others, who pull. Everyone then re-runs the baselines they gate against, because a change to the data, split or scorer makes old runs incomparable.
- The Eval line runs select on the VM one query at a time. Sync Git and update the VM checkout right before `eval --zone select`, then commit and push the new summary right after. The budget, `tried #N` and the Bonferroni count see only the evaluator's runs, and two parallel queries both pass the budget check.
- Gate against a baseline in the same VM ledger. If a baseline came from another machine and its artifacts are missing, re-run it on the VM with the same params before using `diagnose`.
