# lead180_runaway shared dataset (Data stage)

Source: the Lufy VM read-only API `http://10.77.42.1/dashboard/` only, via sequential GET requests. Nothing came from krejzac, and no fallback was needed.
Pulled 2026-11-29 ~04:40 UTC. Rebuild: `.venv/bin/python -I research/lead180_runaway/fetch_vm.py [refetch_from=2027-06-01]`,
then `build_vm.py`. Cache dir: `data/lead180_runaway/` (git-ignored).

Range: 180 MW window, delivery days **2026-11-23 .. 2027-09-18** (300 complete days, 21 teams per day, 24 h per day).
All times are UTC. Units: EUR, EUR/MWh, MW, and MWh (1 h products, so MWh = MW).

## Files

| file | grain | source endpoint |
|---|---|---|
| `teams_day.parquet` | day x team (6300 rows) | `api/teams/day?day=D` |
| `hours.parquet` | day x hour (7200) | `api/teams/day?day=D` → `hours` |
| `forecasts.parquet` | day x hour x variable x provider (93600) | `api/agent/v1/rounds/r3/analysis?format=csv` by month |
| `r3_analysis_raw.parquet` | hour (7200), all ~110 VM columns, including oracle, nowcast, team.*, thermal | same |
| `shat.parquet` | day x hour, 2026-06-29..2027-04-04 only | local `runs/live/shat_final.jsonl` |
| `vm_days/*.json`, `vm_r3_*.csv` | raw VM responses | |

### teams_day
`day, team, team_id, pnl` (EUR, published leaderboard day PnL), `rank` (day rank 1..21), `overall_rank` (overall rank at pull time, not as of that day),
`is_us` (bahnaci.cz), `style`, `cluster_size`, `cap`, `regime` (VM day regime label),
`implied_mw` (VM `implied_avg_mw`; **60 % null**, set only when the team matches a flat benchmark),
`sum_spread` (sum over 24 h of spread), `implied_mw_calc = pnl / sum_spread` (flat-equivalent MW, as in lead180_reverse).
This value is unstable when sum_spread ≈ 0 and can exceed the 180 cap (Aug EQF mean 174). For position reconstruction, regress pnl on the hourly spreads (PnL_d = Σ_h q_h·s_h) and do not use this column directly.
Team names: `Els Quantre Fantàstics`, `Meow`, us = `bahnaci.cz`.

### hours
`day, hour, da` (DA price), `realised, spread = realised − da`, components `c_wind, c_solar, c_load, c_thermal, c_residual` (EUR/MWh, VM ex-post
decomposition of the spread, which sums to the spread), `our_net` (MWh, our settled net position: the live hourly book), `our_pnl`, `dominant_driver`.
Check: Σ_h our_net·spread equals our published day PnL to within 3e-11.

### forecasts
`day, hour, variable ∈ {wind, solar, load, thermal}, provider` (1..4; thermal = 0), `forecast` (MW, the provider forecast as at gate),
`da_weight` (weight of that provider in the market's DA view), `da_view` (MW, the DA-implied view), `actual` (MW realised; thermal = available),
`spread_per_mw` (EUR/MWh per MW of error, so the wind component ≈ spread_per_mw·(actual − da_view)), `mae_mw` (VM trailing forecaster MAE; check its window before you use it in a gate-legal way).
There is one vintage per hour (the gate brief). **No revision or vintage history.** The midnight wind revision that the live jump overlay uses is not in the VM API (gap).

### shat
`s_hat_post_tilt` and `d_hat` per hour, with `strategy` and `cap`. **Post-tilt**, so subtract the shape14x2 tilt and the jump overlay per the lead180_* notes before research.
It ends on 2027-04-04 because live moved to the Lufy VM on 11-29 03:44 and the newer S_hat exists only on the VM bot (no SSH) (gap). The r2 rows (cap 60) are included.

## Gate legality
- At the D gate (D-1 12:00): `forecast`, `da_weight`, `da_view` and `spread_per_mw` for D are known. DA prices of D-1 are known. DA of D itself is the clearing outcome (not known when bidding).
- Ex post (lag ≥ 2 days for anything realised, since the D-1 realisation is not settled at the gate): `realised, spread, c_*, actual, our_pnl`, team `pnl/rank`, oracle.*.
- Team PnL is published after settlement, so rival-based features need lag ≥ 2.

## Known gaps / failures
- `rounds/r3/competitors` returned `disk I/O error` even for a 3-day range. It was not needed, because `api/teams/day` has the same per-team data. `fetch_failures.json` is empty.
- No rival hourly positions are published. Only day PnL is available, plus VM implied MW (mostly null).
- No forecast revisions or vintages (see above). No pre-180 (r2/hist) data in these files. For that, use `data/live180_incr/r2_*.csv` and `data/lead180_fund/hist_hourly.parquet`.
- The S_hat gap after 2027-04-04 is described above. The live `our_net` is complete for all 300 days.
- Legacy files in the same cache dir (`hourly.parquet, hourly_w.parquet, day_w.parquet, teams.parquet, khours.parquet`, built by `build.py` from an earlier thread) use **krejzac** team data and end at 2027-06-30. Do not use them.

## Sanity: monthly mean day PnL (EUR)
| month | EQF | Meow | us |
|---|---:|---:|---:|
| 2026-11 (8 d) | -40011 | -18204 | -42016 |
| 2026-12 | 18278 | 12236 | 9851 |
| 2027-01 | -9944 | 4440 | 1163 |
| 2027-02 | 5447 | 1775 | -4682 |
| 2027-03 | 8600 | 12759 | 3597 |
| 2027-04 | 13109 | 14218 | 2087 |
| 2027-05 | -11393 | -6355 | 5983 |
| 2027-06 | 38777 | 25693 | 2330 |
| 2027-07 | 14965 | 14832 | 9574 |
| 2027-08 | 33491 | 22229 | 8256 |
| 2027-09 (18 d) | -31941 | -5667 | -75 |
