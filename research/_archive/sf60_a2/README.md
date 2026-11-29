# SF60 A2: a different model class (LightGBM on gate-known features). Read-only, nothing deployed.

**Verdict: FAIL, no change.** No arm reaches history t ≥ 2. Standalone LGBM is significantly *worse* than v2rb on history (t −2.85). Blends are flat, and ex-top-5 is negative everywhere except the live-only 60 MW slice.

Setup (`a2.py`): LightGBM (huber, 300 rounds, 15 leaves, min_leaf 200) predicts the hourly spread. Features are hour/month/dow, forecaster mean/dispersion/range per tech, CF, residual load, thermal margin, day-on-day outlook change, and lagged market data: D−2 same-hour spread, 7-day mean, D−2 DA and its deviation, D−1 00–10 mean spread/DA, and the D−2 daily mean. DA of D is not used because it is not known at the gate. There are no fuel or revision feeds, since the live cache (/tmp/sfrefit) lacks them.
Walk-forward is monthly: training data ends before month start − 12h. The history base is the walk-forward v2rb Ŝ (`research/spring_check/wf_v2rb_feeds.parquet`). The live base is the logged live Ŝ (/tmp/sflevel/v2rb_shat.jsonl, 195 days with realised data up to 2025-10-03).
PnL uses the sf60_level/refit proxy: q = sgn·min(60, |S|/0.039), pnl = q·y − 0.02q². This is not the engine.
`stack.py` (A2b) uses the same model with our Ŝ added as a feature.

| arm | hist Δ k€ | t | ex-top5 | live Δ k€ | t | ex-top5 | live 60MW (07-31+) Δ / t / ex5 |
|---|---|---|---|---|---|---|---|
| A2 raw (live expanding) | −2598 | −2.85 | −3400 | −40 | −0.07 | −690 | +3 / 0.01 / −315 |
| A2 sd-matched | −2637 | −2.87 | −3441 | −7 | −0.01 | −651 | +14 / 0.05 / −314 |
| 50/50 blend (sd-matched) | +157 | 0.30 | −301 | +149 | 0.43 | −211 | +55 / 0.37 / −91 |
| 50/50 blend raw | +306 | 0.70 | −60 | +59 | 0.20 | −220 | +4 / 0.03 / −98 |
| A2b stack (Ŝ as feature) | −1618 | −2.19 | −2112 | +416 | 0.98 | −81 | +266 / 1.71 / +35 |
| A2b 50/50 blend | +151 | 0.37 | −173 | +165 | 0.71 | −86 | +141 / 1.81 / +36 |

Facts: on history, hourly sign hit is 0.601 for base vs 0.567 for A2. On live it is 0.546 vs 0.552, so the two are tied. Corr(base, A2) is 0.47–0.59. The top gains are lagged-spread features (s_d1_morn 0.19, s_d2_day 0.15), D−1 DA, and thermal/month. Both lag-1 and level ideas already failed on their own (sf60_leaders, sf60_level).
A2b's live 60 MW edge (t 1.7–1.8) is **live-only evidence** and contradicts history (−1.6M). It fits the regime-chasing pattern from sf60_level/refit. Do not ship it.
Run: `uv run --no-project --with lightgbm --with pandas --with pyarrow python -I research/sf60_a2/a2.py` (and stack.py).
