# SETUP_DECISIONS.md

The harness bakes in assumptions that the real problem may break. Decide each item in the first hour
of Setup, from the organisers' rules and `sf-discover`, and write the answer, who and when on its
`Decision:` line. Defaults are what the harness does today. Changing a decision after Setup makes
old runs incomparable: re-run the baselines (AGENTS.md *Team*).

## Data and metric

### D1. One period = `rows_per_period` consecutive rows on one calendar date
Probe, bootstrap blocks, period scores and level shifts all slice the test set by this stride.
- Default: 24 rows per day, one row per hour, sorted by time; `check_period_alignment` fails on DST days or gaps.
- Panel data (several products or zones per hour) works only sorted by time with `rows_per_period` = rows per day.
- 15-min data: 96. Irregular days: pad or drop to a fixed count, or index by UTC.
- Where: adapter `load_split(..., rows_per_period=...)`.

Decision: 24 rows/day for hourly day-ahead (`prices_hourly`, `outlook_hourly`); 96 for 15-min (`prices_15m`, `outlook_15m`, `base_truth_15m`). `market_tz = UTC`, so no DST (always 24 hourly products/day). Note: history ends at `visibility_cutoff_utc = 2024-12-31T12:00:00Z` (last 12 hours of `2024-12-31` have null realised outcomes). (from `kit/05_data-reference.md` + `manifest.json`, 2026-11-28)

### D2. The official metric is the mean of per-period scores
The gate compares mean per-period `score()`. A non-additive metric (Sharpe, RMSE over the whole set,
rank, a capped total) can rank two strategies differently from that mean.
- Check: compute the official metric for `naive` and one other run; it must order them like the mean does.
- If not: `score()` returns per-period contributions that sum to the official metric, or we accept the gap knowingly.

Decision: Yes — official score is total cumulative PnL in EUR (`sum` of daily PnL across rounds; plain EUR, no risk penalty). Note for live sizing: per-side caps escalate `20 → 60 → 180 MW` across the 12h schedule, so late rounds carry 9× the MW cap of early rounds. (from `kit/02_game-description.md` + `kit/03_competition-start.md`, 2026-11-28)

### D3. As-of: `feature_cols` known one period ahead, everything else only up to the current period
The probe noises the target and every non-`feature_cols` numeric column from the start of the cutoff
period and checks predictions in that period too.
- Day-ahead auction (bids for all of tomorrow at one gate closure): default is right.
- Intraday (decide hour h knowing hour h-1): the default flags the h-1 target as a leak. The harness has
  no sub-period as-of today; `rows_per_period=1` is the workaround (a period = one row, stats per row). Needs code if we want both.
- Features published later than gate closure must stay out of `feature_cols`, or a real leak hides.

Decision: Day-ahead auction, `gate_utc` = **12:00 UTC on D−1**.
- Known at gate (`feature_cols` for day D): `outlook_hourly`/`outlook_15m` (`solar_forecaster_1..4`, `wind_forecaster_1..4`, `load_forecaster_1..4`, `solar_installed_mw`, `wind_installed_mw`, `thermal_announced_mw`), `forecasts` runs with `create_date_utc <= gate_utc` (issued −17h/−9h/−1h before gate), `thermal_notices` with `published_utc <= gate_utc` (take max `version` per `event_id` BEFORE filtering intervals/summing), `commodity_quotes` with `trade_date <= gate_utc` (latest per commodity & maturity).
- NOT known at gate for day D: `day_ahead_price_eur_mwh`, `day_ahead_volume_mw`, `day_ahead_curves`, `realised_price_eur_mwh`, `spread_eur_mwh`, realised fundamentals (`solar_mw`, `wind_mw`, `demand_mw`, `thermal_available_mw`).
- **CRITICAL D−1 caveat:** Because gate is 12:00 UTC on D−1 and hourly settlement releases after each hour ends, at day D's gate only D−1 hours `00:00–11:00 UTC` have settled realised prices/fundamentals; D−1 hours `12:00–23:00 UTC` are NOT yet settled (full settled realised day = D−2, while D−1's DA prices/curves ARE already known). (from `kit/05_data-reference.md` + `manifest.json`, 2026-11-28)

## Gate

### G1. Risk penalty `risk_penalty` (default 0.5, info only)
Check `risk_adj_not_worse` (not binding by default, see G3) requires `mean - k*sd` not worse than the baseline's. If the organisers
score plain PnL, this rejects higher-PnL strategies for being more volatile.
- Plain PnL or a forecast error: `risk_penalty = 0` (the check then equals "mean not worse").
- Risk-adjusted scoring or a drawdown rule: keep 0.5 or match their formula.
- Where: adapter class attribute; printed as `mean-<k>sd` on every run.

Decision: `risk_penalty = 0` (official ranking is plain total PnL in EUR; no risk-adjusted scoring or drawdown rule). (from `kit/03_competition-start.md`, 2026-11-28)

### G2. Significance level `gate_alpha` (default 0.05)
One-sided level of `t_clears_required`, Bonferroni-split over select queries spent, and the
bootstrap percentile (p5 at 0.05, p10 at 0.10; not split). On auction_sim
(72 periods) req is 1.70 / 2.05 / 2.46 / 2.76 at query 1 / 2 / 5 / 10. A modest real gain on short
data fails select and we submit an older champion.
- 0.10 lowers req (≈1.30 at query 1) at the cost of more false promotions.
- Spending fewer select queries keeps req low regardless.

Decision:

### G3. Binding checks `gate_checks` (default: bootstrap p5 + t)
`trimmed_gain_positive`, `block_bootstrap_p5_positive`, `risk_adj_not_worse`, `t_clears_required`.
PASS needs every binding one; the rest print as `not binding` info. The bootstrap p5 and the t check
test nearly the same thing twice.
- Default: `("block_bootstrap_p5_positive", "t_clears_required")`, the two significance tests; trimmed Δ and
  risk_adj print as info, because each assumes something about the metric.
- Bind `trimmed_gain_positive` when the edge must not live in a few periods (not a rare-event problem, G4).
- Bind `risk_adj_not_worse` when the organisers score risk-adjusted (G1).
- Applies on every zone, so dev KEEP and select PROMOTE stay consistent.

Decision:

### G4. Rare-event edges (open for Olexa)
A gain that lives in a few rare events (spikes, tail days) is underpowered under a block t-test and
reads as NOISE. Alternative: a per-event scorecard (hit rate, PnL per event, count) as its own rule.
Not implemented.

Decision:

### G5. Champion chain
Only a select PASS against the current champion takes over `*` (GLOSSARY.md). With G2 req rising,
a third PASS in a row is hard; the alternative is "best select mean among runs that PASS against the
free baseline", which re-opens winner's curse on select. Not implemented.

Decision:

### G6. Winner's curse on dev
`shrink_Δ` discounts by sqrt(2 ln N) with N = every gated dev config of the whole team, so the
effective dev bar rises to t ≈ 2.45 / 2.80 / 3.03 at N = 20 / 50 / 100.
- Default: `LIKELY WINNER'S CURSE` is a note on dev, not a KILL; a select candidate needs it gone
  (screen with a nominal test, pay for the search on select, where req is Bonferroni).
- Stricter: KILL on dev again (sf-experiment step 4).

Decision:

## Budget and holdout

### B1. Select budget (10 per problem) and spend schedule (≤ 3 before the last 25% of T)
Self-imposed overfitting control, not an organisers' limit. `SELECT_BUDGET` in `sf_harness/evaluator.py`.
Budget counts `runs/summary/` in the checkout; teammates share it only after `git pull`.

Decision:

### H1. Do we have a holdout? (optional)
A holdout costs the newest labelled rows for every dev and select decision. With little data
(roughly < 3 × the select length), skip it: `load_split("holdout")` raises `ValueError`, select is the last check.

Decision:

### H2. Final submission includes the holdout rows
With a holdout, `freeze` without `--unlock-holdout` refits without the newest rows and prints a NOTE.
Plan: after the holdout query (or the decision to skip it), re-freeze the champion with
`--unlock-holdout` (explicit user approval) so the submission trains on every labelled row.

Decision:

## Process

### P1. Eval timeout (600 s) and one flag per mechanic
`--timeout` raises the limit per eval. Structural changes (new model family) go in as a new strategy
file gated against the clean core, not as a flag.

Decision:
