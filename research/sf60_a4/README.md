# SF60 A4: midday (08–14 UTC) solar overlay (read-only, nothing deployed)

**Verdict: FAIL, no change.** History passes, live does not.

Features (`feat.py`, gate-legal, per day D, midday mean, / installed):
lvl (forecaster mean), disp (std across solar_forecaster_1..4), short7/14 (trailing per-forecaster midday bias fc−actual, D−2 back),
best7/14 (mean minus lowest-MAE forecaster), morn_err1 (D−1 08–10 UTC fc mean − actual, known by 11:00 D−1), res_lag.
Correlation with the midday residual (spread − Ŝ): hist morn_err1 +0.14, short7 +0.09, others ≤ 0.06. Live: morn_err1 +0.07, short7 +0.04.
By quarter, the live morn_err1 corr flips sign (Q1 −0.27, Q2 +0.17, Q3 −0.15).

Overlay: Ŝ' = Ŝ + κ·x in 08–14 UTC only.
- History: `bt_a4.py`, the leaders60 gate engine at 60 MW; base = 7.89M.
- Live: `live_proxy.py`, the sf60_refit proxy on the VM's logged Ŝ (2025-01-01..10-03, 205 d).

| arm | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 | live Jul+ Δ |
|---|---|---|---|---|---|---|---|
| morn_err1 κ15 | +181 | 2.89 | +88 | +0 | 0.00 | −59 | −28 |
| morn_err1 κ30 | +305 | 2.71 | +159 | −12 | −0.15 | −109 | −15 |
| morn_err1 κ60 | +488 | 2.56 | +239 | +50 | 0.31 | −159 | +12 |
| short7 κ30 | +86 | 1.42 | +13 | +15 | 0.26 | −62 | −9 |
| short7 κ60 | +191 | 1.83 | +65 | +18 | 0.17 | −113 | +22 |

Why it fails: the morn_err1 effect is real on history (t 2.6–2.9, and both years are positive), but live shows no edge and every ex-top-5 is negative.
Caveat: history Ŝ is in-sample for the v2 core, while the feature is new.
Not tested: the existing SOLAR physical overlay (strategy_v2rb.SOLAR). Re-running it needs v2r predictions with physical_solar=True, which did not fit in the deadline.
Outputs: hist_stats.txt, live_stats.txt, bt.log. Panels and out/ CSVs are not committed (regenerable).
