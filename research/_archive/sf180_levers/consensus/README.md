# sf180_levers/consensus: shrink Ŝ only when it disagrees with a cheap consensus prior

Lever for the 180 MW phase. Diagnosis (research/leaders60/REPORT.md, research/sf60_diag/*): the gap to the leaders
comes from ~6 trend days on which Ŝ bet heavily against the day's trend. Size cuts, night cuts, drift/bias overlays
and lag-1 overlays are already KILLED on history; this tests only a *conditional* shrink. `bot/` is not touched.

## Pre-registration (written 2026-11-29 before any result was computed)
Base = A = live v2rs book (`v2rs0.0195_20_0.5`, q = min(cap, |Ŝ|/2·0.0195), +20 € on half). Variant `<P>_<m>`:
q_h → m·q_h if prior_h ≠ 0 and sign(Ŝ_h) ≠ sign(prior_h); otherwise q_h unchanged. Prices are unchanged
(the ladder is rebuilt for the smaller q, same as R/N in rollback). m ∈ {0, 0.5}.
Priors (gate = D−1 12:00 UTC; spread s = realised − DA):
- `hb` dashboard hourly bias: +1 for UTC 06–16, −1 for UTC 20–23, 0 otherwise (no shrink at 0).
- `dr` long-run drift: sign of the mean hourly spread over the 90 days of hours delivered before the gate.
- `l1` lag-1: sign of Σ s over D−1 00–11 UTC (dashboard lag-1 definition; the 11:00 hour ends at the gate).
Six variants: hb_0, hb_0.5, dr_0, dr_0.5, l1_0, l1_0.5.

Evidence: history 550 d (2023-07..2024-12) at 180 MW/10 on `research/sizing/evaluate.py` (same as
`sf60_diag/rollback/hist180.py`), K = 0.0087/0.02/0.028; live replay on `research/shadow_eval` (via the
`sf60_diag/rollback/live.py` tap), p180 projection, K = 0.0087/0.0195/0.028, plus the actual 60 MW days.

Decision rule (SHIP needs all of these for one variant, else KILL):
1. history Δ > 0 at all three K, and drop-top-5 Δ > 0 at all three K;
2. combined t = (t_hist(K 0.02) + t_live_p180(K 0.0195))/√2 ≥ 2.5;
3. live p180 Δ ≥ 0 at all three K;
4. months +/− reported (no threshold).
AGENTS.md's stricter gate wants live t ≥ 2.5 on its own; report it, and flag SHIP as "brief-gate only" if live t < 2.5.
Six variants are tested: also report whether combined t clears the Bonferroni level for 6 tests (≈ 2.64, one-sided
α 0.025/6). If several pass, take the one with the largest minimum history Δ over K.

## Run
```
.venv/bin/python -I research/sf180_levers/consensus/hist.py --procs 7                     # ~25 s
SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf180_levers/consensus/live.py     # live snapshot from sf60_diag/rollback/run.sh
```
`priors.py` holds the three priors and the multiplier (pure). `hist.py` reuses `research/sizing/evaluate.py` with a
delivery-hour cursor so the sizer knows (day, hour); `live.py` reuses `research/shadow_eval/evaluate.py` with the
rollback `dhat_store` tap. Base A reproduces the rollback numbers exactly (history 39.1k/33.5k/29.4k €/d; live p180
25.5k/20.9k/17.2k €/d; actual 60 MW 3,444 €/d). Outputs: `out/hist_summary.csv`, `out/live_summary.csv`,
`out/trend_days.txt`.

## Results (run 2026-11-29 ~00:50 UTC)
Paired Δ(X − A) €/day (t). History 550 d @180 MW/10, K 0.0087 / 0.02 / 0.028. Live p180 = 158 live days re-cleared at
180 MW/10, K 0.0087 / 0.0195 / 0.028. Combined t uses hist K 0.02 and live K 0.0195.
| variant | hist Δ (t) | hist drop-top-5 | hist months +/− | live p180 Δ (t) | actual 60 MW, 35 d, K 0.0195 | combined t |
|---|---|---|---|---|---|---|
| hb_0   | −8,631 (−4.1) / −7,176 (−3.4) / −6,145 (−2.9) | all < 0 | 3/15, 5/13, 5/13 | −8,365 (−1.7) / −6,797 (−1.4) / −5,563 (−1.2) | +481 (0.15) | −3.4 |
| hb_0.5 | −3,746 (−3.6) / −2,663 (−2.6) / −1,895 (−1.8) | all < 0 | 4/14, 5/13, 6/12 | −3,434 (−1.5) / −2,193 (−0.9) / −1,215 (−0.5) | +307 (0.19) | −2.5 |
| dr_0   | −15,714 (−5.4) / −13,245 (−4.6) / −11,497 (−4.0) | all < 0 | 2/16, 3/15, 5/13 | −11,860 (−1.9) / −10,175 (−1.6) / −8,848 (−1.4) | −10,743 (−1.8) | −4.4 |
| dr_0.5 | −6,902 (−4.9) / −5,062 (−3.6) / −3,760 (−2.7) | all < 0 | 4/14, 6/12, 6/12 | −5,114 (−1.7) / −3,764 (−1.2) / −2,702 (−0.9) | −5,135 (−1.8) | −3.4 |
| l1_0   | −7,474 (−3.2) / −5,571 (−2.4) / −4,223 (−1.8) | all < 0 | 3/15, 3/15, 3/15 | −7,117 (−1.6) / −5,760 (−1.3) / −4,691 (−1.1) | +685 (0.14) | −2.6 |
| l1_0.5 | −3,050 (−2.6) / −1,633 (−1.4) / −630 (−0.6) | all < 0 | 3/15, 4/14, 6/12 | −2,858 (−1.3) / −1,772 (−0.8) / −917 (−0.4) | +542 (0.22) | −1.6 |

## Verdict (pre-registered rule): **KILL all six. No change to bot/.**
Every variant is negative on history at every K, negative after drop-top-5, and negative on the live 180 MW
projection at every K. No variant has a positive combined t.

Why the idea fails (`out/trend_days.txt`, actual 60 MW, K 0.0195): the prior does rescue the six trend days. On
07-31/08-10/08-16/08-19/08-24/08-26 (A −308k) the gain is +152k for hb_0, +142k for dr_0 and +209k for l1_0. But on the
other 29 days (A +429k) the same rule loses −135k, −518k and −185k. When Ŝ disagrees with a cheap prior, Ŝ is usually
right; it is the valuable part of the signal. The trend days cannot be told apart ex ante with these priors, and on
history (no summer regime) the disagreement trades are clearly profitable. Consistent with the earlier KILLs of
overlays and lag-1/drift: the lever is Ŝ quality on summer wind/solar error days, not a gate on agreement.
