# sf_search_level: search for a gate-legal direction fix (day level / evening). Research only, nothing deployed.

**Verdict: no candidate passes Tier A or Tier B. Recommendation: no live change.** No patch was written because nothing qualifies.
- The best-looking candidate is the **evening forecast ridge E_nlrw_w90_c10** (evening net load, ramp and evening wind; 90 d window; cap 10). It is positive on all live data (+190k, t 1.54) and in both out-of-sample windows (t 1.48 and 1.18).
- It still fails on two counts. History is negative (engine −34k, t −0.31, ex-top-5 −154k), and on the selection set it ranks in the middle (SEL t 0.05). Choosing it would mean choosing on OOS.
- The candidate the preregistered selection rule actually picks is **E_margin_w180_c10**: evening residual on the scarcity margin, thermal announced − evening net load. It is the best on the selection set (SEL t 1.17) but turns negative in both OOS windows (t −0.86 and −0.61).
- **The pattern repeats across families:** whatever wins in one regime loses in the next.

## Setup
- **Panel** (`build.py` → /tmp/sfsl/panel.parquet, not committed). Hourly data 2023-05..2026-02-07.
  - Base Ŝ' for history is the r3 `on` arm: recorded v2rd Ŝ + v2rb drift.
  - Base Ŝ' for live is r3 ON + drift + thermal: the bot's own `strategy_v2r.predict` on rebuilt gate briefs (/tmp/sfrefit, /tmp/sfrefit2), as in `research/sf_r3/eval.py`.
  - Predictors are the gate outlook consensus (mean of the 4 forecasters) for wind, load, solar, net load (load − wind − solar) and thermal_announced.
- **Gate legality.** For delivery day D:
  - Training uses only days ≤ D−2, the days fully settled by the D−1 12:00 gate.
  - The DA predictor is D−1's DA mean, which cleared on D−2.
  - All other predictors come from D's gate outlook.
- **Recipe** (`cands.py`, from the prereg in research/round2_daily_level):
  - Trailing W-day ridge (λ 50) on standardised, centred predictors. The target is the base book's daily mean residual (spread − Ŝ'). The E_ family uses the 16–23 UTC mean residual as target.
  - The adjustment is β·(x_D − x̄) only, with no intercept, capped at ±cap.
  - L_ adds the constant to all 24 h. E_ adds it to 16–23 only.
  - Ladder and sizing are unchanged.
- **Scoring:**
  - **Proxy** (`grid.py`): q = sgn·min(60, |Ŝ'|/0.039), pnl = q·s − 0.02q², complete days. Base reproduces the r3 ON live proxy at 7.25 k/d.
  - **History engine** (`engine.py`) for finalists: leaders60/r3 gate engine with DA-curve re-clear, self-impact k 0.0195, live v2rs+H13 ladder. Base reproduces the r3 `on` arm at **8259.2k** ✓.
- **Selection** uses SEL = history 550 d + live 2025-01-01..07-30 (proxy). The OOS windows are 07-31..10-31 (93 d) and 11-01..02-07 (99 d).
- **Tiers.** z = (t_hist + t_live_all)/√2. For t_hist, the engine value is used where it exists, otherwise the proxy value (the proxy is optimistic: ev3 shows proxy t 0.60 against engine t 0.28).

## Exploration (`explore.py`)
Correlation of the daily residual with gate features is about 0 in history and early live (|r| < 0.08 for every feature). Signs flip between windows:
- wind: +0.27 in 07-31..10-31, 0.00 in history.
- ramp vs evening residual: −0.26 in OOS1, ≈0 elsewhere.
- weekend: +0.03 in history, −0.15 in OOS1.

Lag-1 autocorrelation of the residual is 0.13 in history and ≈0 live. No stable forecast-conditioned day level exists to learn.

## Results (Δ vs base, k€; t = paired daily t; ex5 = Δ without the 5 best Δ days)
| candidate | hist Δ / t / ex5 | live-early (25-01..07-30) Δ / t | OOS1 07-31..10-31 Δ / t / ex5 | OOS2 11-01..02-07 Δ / t / ex5 | live all Δ / t / ex5 | SEL t | z | tier |
|---|---|---|---|---|---|---|---|---|
| **L_wn_w90_c15** (prereg family: wind+netload) | −312 / −1.57 / −490 (proxy) | +94 / 0.93 | +12 / 0.10 / −159 | +45 / 0.36 / −107 | +151 / 0.76 / −58 | −0.98 | −0.57 | fail |
| L_wn_w180_c15 (prereg as written) | −195 / −0.97 / −399 (proxy) | +29 / 0.27 | −12 / −0.15 / −116 | +28 / 0.21 / −136 | +44 / 0.24 / −144 | −0.73 | −0.52 | fail |
| L_wnda_w90_c15 (+DA lag) | **engine** +6 / 0.03 / −160 | +107 / 0.86 | +91 / 0.61 / −143 | −64 / −0.51 / −205 | +133 / 0.58 / −124 | 0.31 | 0.43 | fail |
| L_wnwe_w90_c10 (+weekend) | −228 / −1.00 / −442 (proxy) | −41 / −0.28 | −35 / −0.29 / −190 | +66 / 0.48 / −93 | −10 / −0.04 / −240 | −1.00 | −0.74 | fail |
| **E_nlrw_w90_c10** (evening nl+ramp+wind) | **engine** −34 / −0.31 / −154 | +38 / 0.44 | +58 / **1.48** / +7 | +94 / **1.18** / −27 | **+190 / 1.54 / +30** | 0.05 | 0.87 (signs disagree) | fail |
| E_nlr_w90_c10 (evening nl+ramp) | **engine** −71 / −0.69 / −180 | −3 / −0.04 | +63 / **2.07** / +11 | +72 / 0.99 / −36 | +131 / 1.20 / −8 | −0.39 | 0.36 (signs disagree) | fail |
| E_nlrw_w180_c10 | −150 / −1.19 / −270 (proxy) | +64 / 0.69 | +41 / 1.12 / −10 | +60 / 0.67 / −65 | +165 / 1.24 / −6 | −0.55 | 0.04 | fail |
| **E_margin_w180_c10** (scarcity margin; **SEL-best**) | +67 / 0.71 / −67 (proxy) | +55 / 1.26 | −20 / −0.86 / −39 | −14 / −0.61 / −31 | +21 / 0.38 / −55 | **1.17** | 0.77 | fail |
| E_margin_w90_c10 | +56 / 0.50 / −89 (proxy) | +51 / 0.98 | +5 / 0.48 / −9 | −23 / −0.57 / −49 | +33 / 0.49 / −53 | 0.87 | 0.70 | fail |
| L_margin_w90_c10 | −16 / −0.09 (proxy) | +81 / 1.19 | −16 / −0.46 | −9 / −0.22 | +56 / 0.66 | 0.35 | 0.40 | fail |
| ev3 (fixed +3 in 17–23) | **engine** +24 / 0.28 / −55 | −12 / −0.21 | +4 / 0.12 / −34 | +25 / 0.52 / −44 | +18 / 0.22 / −64 | 0.43 | 0.35 | fail |
| ev4 (fixed +4 in 17–23) | **engine** +35 / 0.32 / −63 | −1 / −0.01 | +19 / 0.42 / −27 | +27 / 0.41 / −67 | +45 / 0.41 / −65 | 0.43 | 0.52 | fail |
| tilt3 (all hours +3, reference) | +272 / 1.26 / +114 (proxy) | −236 / −1.73 | +79 / 0.86 / −40 | +39 / 0.46 / −67 | −117 / −0.63 / −303 | 0.14 | 0.45 | fail |

The full grid (90/180 × cap 10/15 × feature sets, plus the evening trailing-bias reference E_int) is in `out.txt` and `grid.csv`. Cap 10 vs 15 barely matters, because the adjustment is rarely large: |adj| averages 2.5–3.4 €/MWh for L_ and 1.0–1.3 for E_.

## Notes
- **ev3 is weaker here than in sf_re_re7** (live +18k, t 0.22, against +91k, t 1.52 there). In this harness the base already includes the v2rb drift and the thermal term, and the drift absorbs most of a persistent evening bias. sf_re_re7 scored ev3 on the logged Ŝ.
- **The brief's winter-evening numbers do not reproduce on the rebuilt gate Ŝ.**
  - Brief: 01-09..01-16, 17–23 UTC, mean Ŝ −10.6 vs realised +22.6.
  - Rebuilt, 2026-01-09..16: base −15.3 vs spread −3.6, hit 0.38.
  - Rebuilt, 2025-01-09..16: base +19.6 vs +27.5, hit 0.73.
  - The realised spread for 2026-01 in the GET-API round data (/tmp/sfrefit, rd up to 2026-02-16) is negative. Either the brief used a different window or dataset, or that week's data was revised. Worth checking before more evening work.
- **The one-sided-day failure (wrong side for whole days) is not predictable from gate fundamentals in this data.** All day-level families have negative history t and negative ex-top-5 in every window.

## What would make something pass
- **E_nlrw_w90_c10 / E_nlr_w90_c10** would need history to agree. It is −0.3 to −0.7 on the engine, while live all is +1.2 to +1.5.
  - The live-only evidence is consistent with Round 2 having an evening ramp/net-load effect that history lacks.
  - A Tier B pass would need t_live ≈ 2.8 with t_hist ≈ 0, which is roughly another 2–3 months of live data with the same effect size.
  - A reasonable next step is a **shadow log** of E_nlrw_w90_c10 alongside the bot (no orders) and a re-test at about 04-30 game time. Freeze it now: 90 d window, λ 50, cap 10, hours 16–23, predictors nl_ev/ramp/wind_ev, no intercept.
- **Every day-level family:** nothing short of a new predictor. Wind, net load, load, DA level, weekend, the interaction terms and the margin all show |r| < 0.1 against the day residual outside a single 3-month window.

## Files
`build.py` (panel), `cands.py` (ridge recipe, gate rules), `explore.py`, `grid.py` (proxy grid → `grid.csv`), `margin.py` (extra family), `engine.py` (history engine for finalists), `out.txt` (all outputs). Caches live in /tmp/sfsl and are not committed.
