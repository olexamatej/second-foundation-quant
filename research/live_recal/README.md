# Live recalibration of the structural constants and Ŝ (hypothesis F)

Hypothesis F: in the live world (17 GW of solar, noisier wind forecasts, F3 the best load provider, other teams' impact in realised) the fixed DA provider blend or the per-tech spread slopes have shifted, so Ŝ is mis-scaled or biased.

**Verdict:**
- Refitting the constants: **KILL**. The constants have not moved.
- A live-calibrated Ŝ scale or bias: **KILL**. No variant reaches t ≥ 2 live, and the hold-out signs are inconsistent.
- A fixed history scale of 0.57·Ŝ: **HOLD**. It is cheap and positive on history, but live shows t 0.7 at 180 MW and −0.9 at 60 MW.

No env flag diff is proposed.

Data used (read-only):
- Live cache `research/scripts/live_impact/cache`: 43 days with fundamentals (2025-01-01..02-12) and DA curves through 02-17.
- Frozen snapshot `/tmp/sfx/snap`: `pnl.jsonl` and `v2rb_shat.jsonl`, 58 days (2025-03-15..05-11).
- History: `data/history` `prices_hourly` and `research/spring_check/wf_v2rb_feeds.parquet`, the walk-forward v2rb Ŝ for 2023–24.

No API calls were made.

Scripts: `common.py` (loaders), `p1_da_blend.py`, `p2_slopes.py`, `p3_calibration.py`, `p4_recal_eval.py`. Each `pN_out.txt` holds the raw output. Run them from this directory with `../../.venv/bin/python pN_….py`.

## 1. Does the DA still clear on the fixed blend? Yes

Compared over 1,032 live hours: supply offered at ≤ 0 €/MWh vs `DA_WEIGHTS` applied to the live outlook.

| | Value |
|---|---|
| R² | 0.99987 |
| rmse | 52 MW |
| mean residual | +33 MW (early 31 MW rmse, late 71 MW) |
| refit weights, solar | 0.346 / 0.074 / 0.373 / 0.209 (history 0.366 / 0.069 / 0.377 / 0.188) |
| refit weights, wind | 0.655 / 0.213 / 0.061 / 0.076 (history 0.664 / 0.212 / 0.054 / 0.070) |
| refit rmse | 33 MW |

The +33 MW residual, which grows late, is most likely other teams' sell bids placed at ≤ 0. Through the slope it is worth 0.6 €/MWh at most.

Load still fits as an equal blend. Min demand vs the mean of the four providers has rmse 80 MW, and the refit weights are 0.24 / 0.26 / 0.27 / 0.24. F3 alone has rmse 509 MW, so F3 being the most accurate provider live is irrelevant to the DA view.

## 2. Spread slopes on live hours: unchanged

Model: `spread = a + Σ b·(actual − DA view)`. CIs are 95 % and clustered by day.

| Fit | Solar | Wind | Load | Thermal | Intercept | R² |
|---|---|---|---|---|---|---|
| History 2023–24 | −0.0195 | −0.0191 | +0.0212 | −0.0108 | −1.4 | 0.931 |
| History Jan–Feb | −0.0184 | −0.0188 | +0.0211 | −0.0095 | −0.3 | 0.941 |
| **Live, all 43 d** | −0.0186 ± 0.0019 | −0.0185 ± 0.0008 | +0.0213 ± 0.0014 | −0.0099 ± 0.0021 | −0.6 ± 1.6 | 0.934 |
| Live early (21 d) | −0.0200 | −0.0192 | +0.0227 | −0.0082 | −0.6 | 0.916 |
| Live late (22 d) | −0.0167 (CI excludes history) | −0.0180 (CI excludes history) | +0.0203 | −0.0110 | −1.6 | 0.947 |

- With the fixed constants, live R² is 0.933 and the mean residual is −0.8, the same as history.
- Every live-all CI covers the history constant.
- The late-sample wind slope is about 6 % flatter (−0.0180). That changes Ŝ by about 6 %, which is negligible at our sizes (see §3).
- The late solar change appears in January and February, when the solar Δ is small. History Jan–Feb also gives −0.0184, so it looks seasonal rather than live-specific.
- Our own net MW does not register (b = −0.004 ± 0.12; the position was small in Jan–Feb). Other teams' impact does not show up as a slope change.

## 3. Calibration of live Ŝ (v2rb_shat), 2025-03-15..05-11

Regression: `spread = a + b·Ŝ`, CIs clustered by day.

| Sample | a | b | corr | hit |
|---|---|---|---|---|
| Live, all 58 d | −10.1 ± 11.5 | 0.36 ± 0.48 | 0.12 | 0.60 |
| 2 wk from 03-15 | −33.0 | −0.91 | −0.27 | 0.51 |
| 2 wk from 03-29 | −24.5 | +0.46 | +0.17 | 0.71 |
| 2 wk from 04-12 | −5.6 | −0.21 | −0.06 | 0.56 |
| 2 wk from 04-26 | +4.6 | +0.98 | +0.25 | 0.61 |
| Live, first 70 % | −19.4 | 0.10 | | |
| Live, last 30 % | +2.9 | 0.60 | | |
| History 2023–24 (WF Ŝ) | −0.3 | 0.57 ± 0.11 | 0.24 | 0.59 |
| History Mar–May | −8.7 | 0.39 ± 0.19 | 0.17 | 0.59 |

Calibration by hour block, live (history in brackets):

| Hours | b live (history) |
|---|---|
| 00–06 | 0.65 (0.68) |
| 07–08 | 0.47 (0.53) |
| 09–15 | 0.03 (0.49) |
| 16–19 | 0.37 (0.56) |
| 20–23 | 0.77 (0.58) |

The 09–15 live intercept is −20.8: the midday level was missed in March, which matches `sf-march-flip` and `sf-weather-drift`.

**Reading the calibration:**
- Ŝ is over-scaled, but by design. In history too b ≈ 0.57, because Ŝ is a ridge expectation used for side and q, not a calibrated mean.
- The live slope (0.36 ± 0.48) is statistically indistinguishable from history.
- What failed live is level and sign: in late March the mean spread was −25..−35 while Ŝ was −9..−23. This is a regime level shift that flips sign every two weeks. It is not a scale error of the constants.
- Midday 09–15 has no live skill (b ≈ 0).

## 4. Walk-forward fixes vs baseline live Ŝ

Rules shared by every variant:
- Each delivery day D is fitted on hours with day in [D−57, D−2]. A variant needs at least 10 days of data, otherwise Ŝ is left unchanged.
- PnL is `sgn·q·spread − 0.028·q²`, with `q = min(cap, |Ŝ|/(2·0.0195))` (the v2 sizing) and full fill.
- The PnL model does not replay passive fills, because the snapshot has no D̂. Deltas therefore show only sizing and side effects.
- The hold-out is the last 30 % of days (18 live, 219 history).

In each cell: Δ EUR/day, daily t, % of days positive, then hold-out Δ with its t.

| Variant | Live 60 MW | Live 180 MW | History 60 MW | History 180 MW |
|---|---|---|---|---|
| affine a+b·Ŝ (b∈[0,1.5]) | −1,204 t −0.25, 36 %; HO −12,489 t −0.96 | −4,853 t −0.35, 34 %; HO −35,788 t −0.94 | −1,525 t −1.88; HO −2,421 t −2.53 | −3,387 t −1.60; HO −6,541 t −2.56 |
| scale b·Ŝ (b∈[0.2,1.5]) | +4 t 0.01, 31 %; HO −826 t −1.36 | −2,768 t −0.70, 33 %; HO +267 t 0.11 | +167 t 1.84; HO −44 | +1,677 t 2.58; HO −77 t −0.11 |
| scale by hour block | −31 t −0.07; HO −1,176 t −1.54 | −2,329 t −0.68; HO +2,087 t 0.46 | +198 t 2.03; HO +62 | +1,344 t 1.95; HO +449 t 0.52 |
| bias Ŝ + mean resid | +1,532 t 0.55, 38 %; HO −3,622 t −0.71 | +5,450 t 0.77, 36 %; HO −5,189 t −0.46 | −553 t −1.42 | −1,526 t −1.49 |
| fixed 0.566·Ŝ (history) | −271 t −0.90, 38 %; HO −970 t −1.37 | +884 t 0.70, 52 %; HO +309 t 0.11 | +64 t 1.10 (in-sample b) | +1,689 t 4.36 (in-sample b); HO +1,020 t 1.33 |

For scale: baseline PnL in the same model is 11.0k / 20.1k EUR/day live and 11.8k / 24.2k EUR/day on history, at 60 / 180 MW.

Five variants were tried, each at two caps, with the window, minimum and clip bounds fixed before the first run. No variant reaches t ≥ 2 live with a consistent hold-out sign.

- **affine** is the worst everywhere. A trailing live intercept chases the two-week level swings, as `sf-weather-drift` predicts.
- **bias** looks good over the full live period (+5.4k/day at 180 MW) but is negative on the hold-out and negative on history.
- The scale variants only trim q in hours with small |Ŝ|. On history they are a small positive (t 2–2.6 over the full period, but ≈ 0 on the hold-out). Live they come out between −2.8k and +0.9k EUR/day.
- **fixed 0.566·Ŝ** is the only variant that is gate-legal (the constant comes from pre-live history) and not negative at 180 MW live. Its live t is 0.7 and it loses at 60 MW, so it is a **HOLD**. If anyone pursues it, it belongs in the sizing rule (`K_SIZE`) rather than in Ŝ, because the side does not change. Evidence of t ≥ 2 on fresh live data is needed first.

## Fresh data needed (do not call the API from research)

1. `get_round_data` realised fundamentals for 2025-02-13 → now. This would let §2 be refit after other teams reached their full 180 MW (the slopes above only cover Jan–Feb, when impact was small) and let us test whether the wind slope is flattening (late −0.0180).
2. `get_day_ahead_curves` after 02-17, to check whether team bids at ≤ 0 grow (+33 → +71 MW drift) and whether the blend still fits.
3. The live `v2rd_dhat.jsonl` snapshot for 03-15 → now. With it, the v2rs split book can be replayed with real limit fills (`research/decide_drift/part2_live_and_starvation.py::replay_live_book`) instead of the full-fill approximation.
