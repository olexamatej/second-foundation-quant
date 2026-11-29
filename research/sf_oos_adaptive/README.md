# sf_oos_adaptive: out-of-sample check of the online adaptive refit (635a0dd / 692b335)

**Verdict: DON'T DEPLOY any arm.** On Aug–Sep I reproduce the teammate's numbers: pure_fast +615k vs their +614k, fast +608k vs +611k. All three candidates pass in-sample with t ≈ 2.4. Out-of-sample on 2025-10-01..11-21 (52 days), every candidate fails the gate: paired t ≈ 0.56–0.59 and ex-top-5 −172k to −259k. The Oct+ gain over active comes from 5 days. pure_fast and fast win only 29 of 52 days. The hourly sign hit rate improves only from 0.494 to 0.512–0.523.

## Causality audit (no leak)
- Training pairs: `_OBS[ts]` holds features written at D's own gate, after the prediction (`strategy_v2_adaptive.py`, the record step runs after the fit). Those features are joined to `spreads` rows with `t + 1h <= gate`, so they come only from earlier gates.
- Live, and in this replay, `spreads` holds only released rows: history plus live days ≤ D−2 (`bot/run.merge_live`). The `t+1h<=gate` filter is a second safeguard.
- Features: provider forecasts, the DA blend, announced thermal, returning outages, installed capacity, hour and weekend dummies (`recent_*` and `s_v2` frozen v2 prediction in non-pure arms). All of them come from the brief or gate feeds, or from lags over released spreads. No settlement-time field is used.

## Method (`replay.py`, `eval.py` → `out.txt`)
- For each delivery day D, the gate brief is rebuilt by `research/sf60_refit2/livedata.py` from the existing GET caches (/tmp/sfrefit, /tmp/sfrefit2). No new API calls were made.
- The brief gets Round 2 constraints: 60/60 MW, 10 orders per side, −500/1200.
- State starts fresh at 2025-07-31, and `dhat_file`, `_seed` and `live_file` are patched exactly as in `sf_harness/strategies/wrong_side_fix.py`. One continuous pass runs to 11-21, so the 30-day `_OBS` warm-up happens in Aug, and Oct+ runs with a fully warmed online model.
- Fill rule is the fixed-price rule from `sf_harness/problems/live_market.orders_at_market`: a buy fills if limit ≥ DA, a sell fills if limit ≤ DA, and PnL = q·(settlement − DA). Our impact is not re-cleared.
- active = `bot.strategy.decide` (v2rs-kguard-nosolar-thermal-nuc, lag1 on, wind-level off).
- My active baseline is +55k on Aug–Sep, against their −8k. The arm totals still match, so their Δ claim (~+620k) is overstated by ~60k. This does not change any verdict.

## Results (Δ = arm − active, daily paired)
| window | arm | arm k€ | Δ k€ | t | ex-top5 Δ | weekday Δ (t) | weekend Δ (t) | hit arm/active | gate |
|---|---|---|---|---|---|---|---|---|---|
| Aug–Sep (60 d) | v2a_pure_fast | +615 | +560 | +2.41 | +143 | +357 (+1.99) | +203 (+1.34) | 0.548/0.505 | pass (in-sample) |
| Aug–Sep | v2a_fast | +608 | +552 | +2.40 | +144 | +361 (+2.03) | +192 (+1.29) | 0.548/0.505 | pass (in-sample) |
| Aug–Sep | v2a_resid | +596 | +541 | +2.39 | +140 | +379 (+2.16) | +162 (+1.10) | 0.543/0.505 | pass (in-sample) |
| Aug–Sep | v2a_nowind | +231 | +176 | +1.26 | −1 | +171 (+1.48) | +5 (+0.06) | 0.500/0.505 | fail |
| **Oct+ OOS (52 d)** | v2a_pure_fast | +162 | +173 | +0.56 | **−259** | +22 (+0.08) | +151 (+0.92) | 0.516/0.494 | **FAIL** |
| Oct+ OOS | v2a_fast | +178 | +189 | +0.59 | **−242** | +41 (+0.15) | +148 (+0.89) | 0.523/0.494 | **FAIL** |
| Oct+ OOS | v2a_resid | +118 | +129 | +0.56 | **−172** | +21 (+0.10) | +108 (+0.99) | 0.512/0.494 | **FAIL** |
| Oct+ OOS | v2a_nowind | −129 | −118 | −1.43 | −208 | −110 (−1.52) | −8 (−0.20) | 0.474/0.494 | FAIL |

Oct+ active = −11k. Monthly Δ for pure_fast: Oct +18k, Nov +155k. For fast: Oct +66k, Nov +123k. Most of the Aug–Sep edge is September, at +433k. Out-of-sample, the daily Δ swings ±100k at 60 MW. The point estimate is positive, but it is indistinguishable from noise and ex-top-5 is strongly negative.

The 2023–24 archive sign check was not run. Rebuilding archive briefs for `_OBS` was not cheap within the time box, and the OOS failure already decides the verdict.

## If it is revisited (not now)
- The fast arms have a positive but noisy point estimate. Recheck after about 30 more settled days. Deployment would still need the `_OBS` backfill described below.
- Deploy mechanics for reference: a one-line `bot/strategy.py` selector delegating to `strategy_v2a_fast.decide`. That changes an imported module, so it needs a `sf-bot` restart.
- `_OBS` is in-memory only. After a restart it is empty, and the online fit stays off for 30 days (`min_obs_days`), with a ramp to full weight at 60. Before any swap it would need a disk backfill: replay the briefs from the game start, as `replay.py` does.

Rerun: `for a in active v2a_pure_fast v2a_fast v2a_resid v2a_nowind; do .venv/bin/python research/sf_oos_adaptive/replay.py $a 2025-07-31 2025-11-21 & done; wait; .venv/bin/python research/sf_oos_adaptive/eval.py`. About 40 s per arm.
