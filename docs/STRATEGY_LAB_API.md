# Strategy Lab API for agents

> **VM outage (since 2026-11-28 23:45 UTC).** `10.77.42.1` is down. Use `lab=https://sf.krejzac.cz` (public, no VPN, same paths as `/dashboard/` below). Our own orders and fills (`.../execution`) and the per-strategy Oracle split are missing there, because the bot logs are not on that host. Submit evals with `scripts/remote_eval.py` ([outage evals](INFRASTRUCTURE.md#run-evals-during-the-vm-outage)).

Use the read-only [JSON catalog](http://10.77.42.1/dashboard/api/agent/v1) over WireGuard. Resolve its `path` values against `http://10.77.42.1/dashboard/`. A local dashboard started with `python -m dashboard.server` uses `http://127.0.0.1:8766/` by default. Requests use GET and require WireGuard access to the deployed service. Dates are UTC delivery dates and `end` is inclusive.

```sh
lab=http://10.77.42.1/dashboard
curl -fsS "$lab/api/agent/v1" | jq '.endpoints'
curl -fsS "$lab/api/agent/v1/teams?days=all" | jq '{window, our_team, summary, teams}'
curl -fsS "$lab/api/agent/v1/oracle-gap?days=7" \
  | jq '{window, summary, drivers: (.breakdowns.dominant_driver | sort_by(.gap_eur // 0) | reverse)}'
curl -fsS "$lab/api/oracle/parts?strategy=current" \
  | jq '{live_meta: .live.meta, execution: .live.execution, live_lacks: .live.lacks, historical: [.historical_reports[] | {id, strategies: (.strategies | keys), comparison}]}'
```

## Round context and execution

Start with `api/agent/v1/rounds?day=YYYY-MM-DD` to find captured round IDs in the active game. One day may have multiple IDs after a replacement or recovery. `api/agent/v1/rounds/{round_id}` returns the exact round, its captured gate brief and outlook when available, release and history revisions, our logged submission, and related data links. Check `brief.first_seen_utc` when reasoning about availability. The `links` object includes the current indexed market and Oracle views for the round when available. `related_by_delivery_day` links may cover another round on that date. A replay window link returns 404 if no replay has been saved.

Use `api/agent/v1/rounds/{round_id}/execution` for the observed submission revision and the settlement log's per-order limit prices, submitted and filled MW, clearing and realised prices, and PnL. Join by `round_id` and `delivery_utc`. A receipt can have several orders per hour. Submission metadata comes from the bot log, so pre-settlement per-order prices and sizes are unavailable through this API.

- `reconciled` means the logged submission and settlement revisions agree and the receipt PnL matches the complete indexed release within half a cent.
- `logged_settlement` means a receipt exists with partial verification or a PnL difference. Inspect `matches_submission_revision` and `pnl_matches_index`. Null means the check could not be performed.
- `revision_mismatch` and `voided` identify records that should be excluded from comparisons with the current round. `submitted` and `unavailable` mean no receipt is available.

## Team comparison

`api/agent/v1/teams` returns all teams with overall and window ranks, published PnL, differences from our team and style estimates. `daily[].published_pnl_eur` maps each published team ID to its PnL for the round. An absent key means the feed omitted that result. The dashboard's ranking and window aggregates treat omitted values as zero. `days=1|7|14|30|r2|all` counts leaderboard rounds; `days=r2` anchors the window start at Round 2's first 60 MW delivery day (2025-07-31, leaderboard round 212) so the window covers the whole Round 2 to `end`. Pick a known `end` from `available_days`. Check the returned window, `fetched_at_utc`, `stale` and `our_team.detected_by` before drawing conclusions.

`summary.leader_gap_by_regime` sums daily PnL gaps to the daily winner where the gap exceeds €1. The driver total covers those days with indexed fundamentals. Per-day rows include execution costs under the frictionless benchmark when positions are available. Use `api/teams/day?day=YYYY-MM-DD` for every team's daily rank and PnL, full-buy/full-sell/hourly-bias benchmarks and our hourly gaps. Rival styles, positions implied from PnL and the winner proxy are estimates from the public leaderboard. Treat leaderboard-versus-Oracle ratios as approximate if indexed settlement coverage is incomplete.

## Where we trail Oracle

`api/agent/v1/oracle-gap` accepts `days=1..30` calendar days (default 7). With no `end`, it anchors to the latest complete indexed day and returns 404 if none exists. An explicit date window can return empty coverage. It reports `expected_hours`, `indexed_hours`, `settled_hours`, `paired_hours` with published team PnL and `position_hours` with published net energy. Each comparison uses only paired hours. The ceiling for all settled hours is available in `oracle_pnl_all_settled_eur`.

- `gap_eur` is impact-aware Oracle PnL minus published team PnL. `capture_pct` is published team PnL divided by the paired impact-aware total, times 100, or null when that total is zero. Gaps may be negative because this is a model of the benchmark.
- `frictionless_gap_eur` uses full position limits on the realised spread. The impact-aware Oracle uses the Strategy Lab market model with a quadratic self-impact charge and per-side limits where indexed.
- `daily`, `breakdowns` and `hours` give per-day, grouped and hourly evidence. Group by UTC hour, preferred spread side, absolute spread bands (below 20, 20 to below 60, or at least 60 EUR/MWh), largest absolute modelled fundamental contribution, and fill status compared with the Oracle's signed position and size. Each dimension describes the same window, so keep totals within one dimension. Missing team results have `fill_status=unpaired` and null paired metrics.
- `api/oracle/parts` accepts `strategy=current` (the latest reconciled strategy), an exact strategy label, `end=YYYY-MM-DD`, `days=1..3650`, and `round=r2` (pins the window start at Round 2's first 60 MW delivery day, 2025-07-31, keeping the end at the latest complete day). Without a strategy filter it explicitly returns mixed-strategy diagnostics. `current` with an explicit `end` resolves the strategy used on that day. `meta` includes `paired_hours`, `position_hours`, coverage and the exact strategy filter; all summaries and slices use paired hours only.
- `execution` partitions paired hours into wrong-side, flat, below-Oracle-size and at/above-Oracle-size. These are the primary execution diagnostics. Fundamental, volatility and calendar slices are ex-post overlapping views, not additive or causal ablations. Historical reports appear only when saved on the dashboard host and may cover different limits, dates, strategies and order constraints; do not mix them with live metrics.

Use the catalog's market and weather routes for raw hourly prices, fills, weather and forecasts. `api/market/analysis` adds gate time, published order constraints and hourly spread components. When a saved single-day `live_market` dev Oracle eval matches the selected release, `oracle_eval_run_id` identifies the harness run. Each hour has `oracle_eval` (`pnl_eur`, `net_energy_mwh`) and `oracle_eval_gap_eur` (Oracle minus published team PnL). Missing or stale evals stay null, as do gaps without published team PnL. This Oracle knows settlement prices and uses recorded auction prices without market impact. Join live market and gap rows by `delivery_utc` and `round_id`. Check `history_revision` and `data_version` for revised releases.

## Harness and replay evidence

`api/runs` exposes saved dev and select summaries with scores, parameters, fingerprints, baselines, gates and run IDs. `api/runs/{run_id}` includes dev per-period results when available. The API serves select summaries only and excludes holdout. Use the VM ledger and harness run IDs to verify any evidence for a strategy decision.

Read `api/market/replay/settings` for the latest saved job ID, then use `api/market/replay/{job}`. Use `window_YYYY-MM-DD_N` in place of the job ID to look up an evaluated window of N calendar days. Replays contain simulated results with fixed historical prices and recorded briefs, including their own Oracle under that fill model. Compare the same scored dates and inspect paired actual totals where offered.
