# dayside2_diag: why the daily level of Ŝ lost calibration on live (slope 0.94 → 0.33)

Read-only diagnosis. No API calls, nothing under bot/, runs/live, systemd or SF_* touched. No PnL claim, no candidate.
Inputs on disk only: archive (`bot._v2_core.training_arrays`, `history_frame`), live GET caches
(`/tmp/sfrefit` round data incl. realised fundamentals, `/tmp/sfrefit2` gate feeds, via research/sf60_refit2/livedata),
`data/krejzac/days` (live spread components, dominant_driver), `data/shat_full.parquet` (live drift/thermal),
`runs/research/sizing/v2rb/rec_*.parquet` (history v2rb Ŝ incl. drift), `data/dayside_leaders/{days_live,pred_live}.parquet`.
Outputs: `data/dayside2_diag/` (gitignored).

## PRE-REGISTRATION (written 2026-11-29 before any number below was computed)

**Object.** Day-level (mean over hours 06–23 UTC) realised spread y_D and our gate Ŝ_D, split into additive pieces.

**Ŝ ingredients (gate-time, rebuilt with production code, `bot/_v2_core` + `bot/_v2r_core`, λ = 50):**
Ŝ = v2 + ov (lag1) + drift + th, v2 = rest + sstr, and sstr = (β_s/σ_s)·(c0 − μ_s) + Σ_k (β_s/σ_s)·c_k·ê_k
for k ∈ {solar, wind, load, thermal}, where ê_k = imbalance ridge prediction (GW), c = structural OLS, (β_s, μ_s, σ_s) the
final ridge's s_struct coefficient. So the Ŝ pieces are P_wind, P_solar, P_load, P_thermal (= (β_s/σ_s)·c_k·ê_k), P_const,
rest (all v1 features: hour dummies, trailing spreads, tightness), ov, drift, th.
- History 2023-07-01..2024-12-31: daily refit at each day's gate (cutoff D−1 12:00, asserted: all training rows < cutoff),
  as research/overlay/hist_shat.py. drift = v2rb rec drift column; th = 0 (no thermal overlay on archive).
- Live 2025-01-10..2026-07: frozen model (cutoff = archive end, as the live bot), gate briefs from the caches,
  spreads masked to delivery < D−1 12:00 (asserted). drift/th from data/shat_full.parquet.

**Realised components.**
- Model-structural split, both eras: R_k = c_k·e_k with e_k the realised imbalance (actual − DA view, GW; thermal =
  available − announced) and c the frozen end-of-archive structural OLS; R_res = y − c0 − Σ R_k. Same definition on both
  eras so slopes are comparable. Raw predicted counterpart P̃_k = c_k·ê_k (before the final-ridge shrink β_s/σ_s).
- Live only: krejzac spread_components (wind/solar/load/thermal/residual), daily mean 06–23.

**Analyses (descriptive; no knob is fitted for use).**
1. Slope decomposition: slope(y | shm) = Σ_k cov(R_k, shm)/var(shm) (exact additive), and the matrix
   cov(R_k, P_j)/var(shm), per era: history, live 20 MW (2025-01-10..2025-07-30), live 60 MW (2025-07-31..).
   Per component: slope of R_k on its own predicted P̃_k (daily forecast calibration), corr, and var share of P_j in shm.
   Same with krejzac components on live. Also: does the price mapping move? OLS of y on realised e_k by era (c refit).
2. History: same with the model-structural split (krejzac does not exist there).
3. Leaders' unexplained part u_D = (L − L̂)·fb (research/dayside_leaders, 60 MW days with L̂): Σ u by the day's dominant
   driver (krejzac day-sum |component| argmax and hourly dominant_driver majority), with t and day counts.
4. Time shape: rolling 60 and 120-day slope of y on shm and of the culprit component (R_k on P̃_k and contribution
   cov(R_k, shm)/var(shm)) over history + live; plus a single-break scan (sup-F / min-SSR break date for the
   y-on-shm slope over the joined series, 15 % trimming) and the pre/post slopes. "step" if the best break explains the
   change and rolling slopes are flat on both sides; "smooth" if the rolling slope trends without a dominant break.

**Decision.** Culprit component = the piece with the largest drop in contribution to slope(y | shm) from history to live
60 MW (and that also drops at 20 MW). No candidate is listed: this study fixes nothing at source.

## RESULTS
Scripts: build.py → diag.py (out_diag.txt); leaders.py (out_leaders.txt). Sanity: rebuilt history Ŝ = v2+ov+drift matches the
v2rb rec s_hat exactly (corr 1.0000), and rebuilt live v2+ov matches the logged Ŝ_v2r (corr 0.998, mean |Δ| 0.23 €/MWh).
Frozen structural map c (€/MWh per GW): solar −19.5, wind −19.1, load +21.2, thermal −10.8. Day = mean of hours 06–23.
Note: krejzac spread_components equal c_k·e_k with this same frozen map (corr 1.000 with our R_k), so (1) and (2) use one split.

**Verdict (diagnosis, no candidate).** The wind term is **not** the culprit. The day-level slope did not collapse in any
fundamental component. It collapsed in the **non-fundamental residual** R_res = spread − c0 − Σ c_k·e_k, which becomes
strongly *anti*-correlated with our Ŝ on live. The shape in time is a **step**: a small one at archive → live (2025-01) and a
large one at the 20 → 60 MW cap switch (break 2025-07-26..08-01), flat inside the 60 MW era.

### 1–2. Slope decomposition: slope(y | shm) = Σ_k cov(R_k, shm)/var(shm)
| contribution | history | live 20 MW | live 60 MW | Δ 60 − hist |
|---|---|---|---|---|
| **slope y \| shm** | **+0.850** | **+0.563** | **+0.381** | −0.469 |
| R_wind | +0.511 | +0.301 | +0.421 | −0.090 |
| R_solar | +0.087 | +0.218 | +0.393 | +0.306 |
| R_load | +0.148 | +0.188 | +0.160 | +0.012 |
| R_thermal | +0.025 | +0.013 | +0.062 | +0.038 |
| **R_res** | **+0.079** | **−0.156** | **−0.655** | **−0.734** |
| of which: map shrink (c_era − c_frozen)·e | +0.006 | −0.022 | −0.147 | −0.154 |
| of which: residual after the era's own map | +0.073 | −0.134 | −0.508 | −0.581 |

- Daily calibration of each structural forecast (slope of R_k on its raw prediction c_k·ê_k) got **better** on live, not worse:
  wind 0.71 → 1.48 (20 MW) / 1.16 (60 MW), solar 0.61 → 0.94 / 1.33, load 0.52 → 1.01 / 1.34, thermal 0.78 → 0.91 / 0.96
  (all t ≥ 3). The forecasts of wind/solar/load imbalance carry day information on live as on history.
- R_res: its sd doubles at 60 MW (after the era's own map: 6.6 hist, 6.9 live 20, **13.9 live 60** €/MWh). corr(R_res, shm)
  goes +0.17 → −0.37 → **−0.63**. It is anti-correlated with every Ŝ piece (60 MW: P_wind −0.20, ov −0.13, P_load −0.06,
  rest −0.05). The daily price map also shrinks at 60 MW (y on e_k: wind −19.2 → −16.6, solar −19.4 → −16.3, load +21.5 → +17.5,
  R² 0.97 → 0.90).
- Scaling with cap: the R_res drop vs history is −0.236 at 20 MW and −0.734 at 60 MW (ratio 0.32 ≈ 20/60). Our own book's
  impact (−0.0195·q_ours) explains only −0.011 / −0.037 of it. This pattern fits an impact term proportional to the field's
  position, which follows Ŝ-like signals. It is circumstantial and does not prove the crowd tax: direct tests remain null
  (sf_r4_cr, sf_r5_nh), and this is the same kind of indirect evidence as sf_r4_br.
- Seen from the Ŝ-ingredient side (contribution cov(y, P_j)/var shm), the structural pieces hold: P_wind +0.214 → +0.220,
  P_solar +0.101 → +0.137, P_load +0.084 → +0.058, P_thermal +0.065 → +0.001. The persistence pieces collapse: rest (v1
  trailing spreads/hours) +0.115 → −0.088, lag1 ov +0.177 → +0.049, drift +0.081 → −0.014. Rolling slope y | (rest+ov+drift):
  history +0.85, live 20 +0.80, live 60 −0.21. Single break at 2025-07-02 (sup-F 10.1), slope pre +0.95, post −0.34.
- History by year: slope 0.72 (2023) / 0.89 (2024). Wind was the main carrier there (contribution +0.67 / +0.47).

### 3. Leaders' unexplained 728k (u = (L − L̂)·fb, 60 MW, 301 days)
| driver (day-sum argmax) | days | Σ u k€ | share | mean u €/d (t) | leaders − us Σ k€ |
|---|---|---|---|---|---|
| wind | 147 (49 %) | +456 | 0.63 | +3099 (+1.70) | +817 |
| solar | 79 (26 %) | +227 | 0.31 | +2874 (+1.32) | −41 |
| load | 40 | +12 | 0.02 | +304 | +94 |
| residual | 23 | +29 | 0.04 | +1277 | +45 |
| thermal | 12 | +4 | 0.00 | +300 | −29 |
With the majority-of-hours driver, wind days carry 185 days, Σu +555k (0.76, t 2.04) and solar +270k. The leaders' total
edge over us (Σ L·fb − Σ L_us·fb = +887k) sits almost entirely on wind days (+817k). corr(L − L̂, day wind component) is
only +0.08, so the residual is not simply "knowing the wind day sign". It is concentrated on wind days, the days with the
largest |spread|.

### 4. Shape in time
- Rolling 120-day slope y | shm: history mean 0.76 (sd 0.25), live 20 MW 0.69 (sd 0.20; drifting 0.96 → 0.41 through
  2025-H1), live 60 MW 0.33 (sd 0.14, range 0.04..0.62, no trend). Rolling R_res | shm: +0.07 → −0.07 → **−0.55 (sd 0.13)**.
  Wind calibration (R_wind | P̃_wind) is ≥ 0.9 throughout the live period, so it did not drop.
- Break scans (single break plus intercept, 15 % trim): R_res | shm joined series break **2025-07-26** (sup-F 214; slope
  −0.007 before, −0.652 after). Live only: **2025-08-01** (sup-F 58.6). A linear-in-time model fits worse than the step.
  y | shm joined break 2025-01-25 (sup-F 4.9, 0.86 → 0.42), live only 2025-07-13 (sup-F 2.6). **Within 60 MW there is no
  break** (sup-F 1.3, 0.31 vs 0.36).
- Quarterly R_res contribution: 2023Q3..2024Q4 in −0.08..+0.18; 2025Q1 −0.10, Q2 −0.16; **2025Q3 −0.46, Q4 −0.51, 2026Q1
  −0.66, Q2 −0.67**.

**shift_type = step** (dates 2025-01 archive → live, small; **2025-07-31 cap 20 → 60 MW**, main).
**culprit_component = non-fundamental residual R_res** (spread not explained by c·e). Secondary in the Ŝ ingredients: the
persistence terms (rest/lag1/drift) lost their day-level value. Wind is not the culprit.

### Implications (no PnL claim)
- A wind-level recalibration at source would not restore the slope: the wind forecast is already ≥ 1 calibrated on live.
- What the day-level Ŝ misses at 60 MW is a term ≈ −0.65·shm that appeared stepwise with the cap and scales with it.
  sf_r8_dd S1 (day-level shrink) and C3 have already been tested and killed. This study does not measure any fix. The
  closest untested idea is a cap- or field-aware impact term. Any such test must be judged on both regimes and must not be
  fitted on a recent window.
