# hybrid_r3: recipe vs live book on settled Round 3 (180 MW) days

Pre-registration, written BEFORE any number was computed. Analysis research, not a harness gate claim.

Data: VM merged capture (read-only) 2025-07-31..2027-06-18 (R2 + R3); R3 evaluation days 2026-11-23..2027-06-18 (as many as settled in the capture).
Recipe: production v2rs ridge predictions e_solar/e_wind/e_load/e_thermal (production replay, bot/ as in the working tree);
S = sum c.e, no intercept, no final ridge, no drift shift; c = expanding OLS (intercept fitted, then dropped) of realised spread on
(rS,rW,rD,rT) over all days <= D-2, refit every 30 simulated days; q = min(cap,|S|/2K), K = 0.085/beta, beta = no-intercept slope of
realised spread on walk-forward S over days <= D-2, clipped [0.2,1.0] (1.0 if < 30 days); production split ladder (strategy_v2rs.ladder) run with v2.K_REAL = K.
Limit centre = production D-hat incl. production's bias shift (as the production book uses).
Baselines: (a) the team's actual R3 book re-cleared on the real curve with its own orders removed; (b) faithful replay of production v2rs, same re-clear.
Re-clear: research/grid_model/execution.reclear_hour (wraps bot.impact.clear; removes the team's own submitted orders from the published curve first).
PnL(hour) = filled x (realised - newDA) - K_real x filled^2, K_real in {0.0087, 0.02, 0.028} (standard) and 0.066. Same formula for every book.
Secondary (harness convention): realised shifted by -K x (filled - actual filled).
Stats: daily sums, paired daily difference recipe - baseline, Newey-West (lag 7) t, +/- days and months, mean after dropping top-5 days (by paired difference), hour blocks (UTC).
Decision rule: SHIP the candidate iff paired t >= 2.5 vs the live book at ALL THREE standard K, and the mean paired difference after dropping the top-5 days is > 0 at all three.
Otherwise DO NOT SHIP. Production replay and K=0.066 are informational. No tuning after seeing results.

---
# Results (analyze.py on out/hourly.parquet; VM scripts prod_capture.py, score.py; raw csv out/results.csv)
208 settled R3 days 2026-11-23..2027-06-18, all 208 pass receipt parity (re-clearing the team's own book reproduces published DA and fills in every hour); the team's own orders are removed from each curve before inserting any book.
Formula "spec" (filled x (realised - newDA) - K filled^2, same for all books). Recipe mean |net| 17.5 MW/h vs live 20.5, production replay 120.3.
| K | recipe EUR/day | live EUR/day | diff vs live (NW t) | +/- days | ex-top5 | months +/- | prod replay EUR/day | diff vs prod (t) |
|---|---|---|---|---|---|---|---|---|
| 0.0087 | 612 | 64 | +548 (0.31) | 107/101 | -1094 | 4/4 | -2017 | +2629 (0.33) |
| 0.02 | 434 | -238 | +672 (0.38) | 107/101 | -976 | 4/4 | -7387 | +7821 (1.00) |
| 0.028 | 307 | -453 | +760 (0.43) | 107/101 | -893 | 4/4 | -11188 | +11496 (1.47) |
| 0.066 | -292 | -1470 | +1178 (0.67) | 106/102 | -497 | 4/4 | -29245 | +28953 (3.74) |
Actual team receipts 297 EUR/day. Harness-convention (realised shifted by -K(filled-actual)) gives the same verdict (t 0.19-0.23 vs live at standard K).
VERDICT per pre-registered rule: DO NOT SHIP (t < 2.5 at all three K; ex-top-5 negative at all three).
