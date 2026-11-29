# lead180_runaway: synthesis of the EQF / Meow runaway analysis

Inputs: eight analyst threads (`research/runaway_{wind_err,hour_prof,crowd,vol_size,solar_load,when_earn,da_curve,wild}/`),
one adversarial verification (`runaway_da_curve/VERIFY_A_adapt_M15.md`), and one synthesis check in this directory
(`synth.py` → `out_synth.txt`). All data come from the Lufy VM dataset in `data/lead180_runaway/`. No API calls were made, `bot/` was not touched, and nothing was deployed.

## Bottom line

- **No gate-legal candidate survives.** We cannot recommend any live change.
- Nobody found what EQF and Meow do from our gate-legal data. Every gate-legal feature family gives walk-forward OOS R² ≤ ~0 for their day PnL in the runaway window. The tested families were: wind-error prediction, provider deviations, solar/load bias, DA curve, crowd pressure, volatility and rival lag-2 PnL.

## 1. Most likely explanation (confidence: low to moderate, about 40%)

From late May both leaders hold a **long midday (solar-hours) book**, with EQF also **short at night and in the evening**. They earn most of their money on a small number of **large realised solar-up / wind-down surprise days**. That points to their own better estimate of realised fundamentals that our features do not capture. It does not point to a mechanical trick or to crowd harvesting.

Evidence for:
- In the runaway window, day PnL correlates with the ex-post solar component at +0.35 (EQF) and +0.44 (Meow). Before 05-15 the signs were -0.27 and -0.13. EQF also correlates with the ex-post wind component at -0.24.
- Block positions flipped in late May.
  - EQF solar block: -97 MW before, +152 MW in the runaway (when_earn); -68 → +90 MW in the walk-forward profile (hour_prof).
  - Meow solar block: -29 → +58 MW.
- The EQF−us gap in the runaway is +10.1k/day: about +5.1k from the midday block, +3.3k from the night short and +2.6k unexplained (when_earn). By bucket, the gap sits on top-tercile solar days and bottom-tercile wind days.
- They earn more on days that turn out volatile (realised |s|: EQF +0.21, Meow +0.25) without trading larger on those days. That is direction skill on big days, not sizing (vol_size).

Evidence against, or limits:
- No gate-legal predictor of the solar, wind or load error reproduces the PnL. The best |r| is ≤ 0.19 and OOS R² is ≤ 0. Solar predictors also flip sign between windows.
- EQF's wind link (-0.24) is the same before and after 05-15. It looks like a standing net-short book meeting wind surprises, not new skill. The preliminary -0.47 did not reproduce on the VM data.
- The midday flip matches a market-wide hour-shape regime change. The DA-shape factor went from t -2.4 to +2.5 around May, and our own book flipped the same way (+0.34). So part of the "runaway" is a common regime that the leaders sized more aggressively, not an edge unique to them.
- The leaders do not fade the crowd. Their positions co-move with the field (+0.58 EQF, +0.40 Meow), and crowd-feature OOS R² is negative (crowd).
- No rule, constraint, spread_per_mw, DA weight or schema changed during r3 (wild).

## 2. Surviving gate-legal candidates

**None.** Every candidate was KILLed by its analyst or refuted by the verifier. Two near-misses are rescored below on the full 300-day book, with our_net NaN treated as flat. That handling is the verified convention: the reconstruction matches published PnL with error 6e-11. Neither near-miss passes.

| candidate (exact config) | incr EUR/d (t), K 0.0195 | K 0.03 | H1 / H2 | newest 60 | runaway | ex-top-5 /d | worst day | r3-only | tier |
|---|---|---|---|---|---|---:|---:|---|---|
| WFD_g2: d_h = 2 MW/EUR · spread_per_mw·(equal-weight wind provider mean − da_view), added to our_net, clip ±180 | +1263 (1.04) | +1148 (0.94) | +2763 / −236 | +284 (t 0.17) | −345 | −295 | −69k | no (hist r2 t 2.39) | Tier B only on paper (z 2.43); fails A (ex5 < 0); H2 and runaway negative → KILL |
| A_adapt_M15: o_h = 15 MW · sign(Σ unit DA-shape PnL D-31..D-2) · (−z_h DA(D-1), clip ±1.5, /1.5), added to our_net, clip ±180 | +523 (1.83) | +502 (1.75) | +39 / +1005 | +496 (t 0.73) | +1033 | +255 | −12k | no (hist 2023-24 t −0.72) | none (hist sign opposite, z 0.78) → KILL (refuted) |

Note on WFD: the analyst's version showed "Tier A on paper" with ex-top-5 +32. That pass came from skipping the overlay in the hours where our_net is NaN. Those hours are flat, not untradeable. Scored correctly, ex-top-5 is −295/day and the second half is negative. It is the same family as opp180_meow C2, and that family has also faded on newer data.

Other KILLs, with the best arm of each:

| candidate | best incr (t) | note |
|---|---|---|
| wind_err_overlay_a5 | +1205 (0.38) | ex-top-5 negative, worst day −202k, r3-only |
| copy_block5_a025 | −99 (−0.20) | r3-only |
| load_best_g2 | −129 (−0.13) | r3-only |
| solar_best_g2 | −1507 (−1.49) | r3-only |
| C_static_M15 | +174 (0.60) | first half t −1.9 |
| crowd fade, vol sizing, limit-price / rival | not built | Step 1 showed no signal |

## 3. Overlap / combination

Day-increment correlations at K 0.0195 (n = 279, `out_synth.txt`):

| pair | full r3 | runaway window |
|---|---:|---:|
| WFD_g2 vs A_adapt_M15 | −0.09 | −0.36 |
| A_adapt vs C_static | +0.15 | +0.95 |
| A_adapt vs EQF / Meow / us | +0.32 / +0.25 / +0.16 | +0.33 / +0.30 / +0.13 |
| WFD_g2 vs EQF / Meow / us | +0.27 / +0.25 / +0.02 | −0.10 / −0.07 / −0.20 |

- The two near-misses are close to independent overall and hedge each other in the runaway. Combined they give +2002/d (t 1.59), newest 60 days +780 (t 0.47), ex-top-5 +282 and worst day −71k.
- Even combined they stay below Tier A on r3. Each fails its own historical test or its recent-half test, so combining them does not rescue either.
- A_adapt also partly re-levers the live shape tilt: it correlates +0.15 with the demeaned live hour shape, and shape14's correlation with the factor is +0.50 after May.

## 4. Single best next step

**Build a forecast-vintage panel and test revision features for solar and load.**

Why:
- The leaders' edge is concentrated on large realised solar/wind surprise days, and every same-snapshot gate-legal feature fails.
- The VM keeps only one forecast snapshot per hour, so the one untested gate-legal channel is how forecasts *move* before the gate.
- Our live book uses this channel only for wind, through the midnight jump overlay.

How:
- Archive provider forecasts at several pre-gate timestamps. The bot's brief already logs some of them (WIND_H23_LOG).
- Once about 60 days are logged, test pre-registered solar/load revision features as an increment over the live book, including the 80/40 jump.

Until then, no change.

## Could not be tested, and why

- **Forecast revisions / vintages** for all variables: the VM has no vintage history. This blocks:
  - a wind_err revision feature
  - an overlap check against the live 80/40 jump overlay
  - solar/load revision features
- **Hist (pre-game) tests for solar/load overlays:** the hist panel lacks the live book and spread_per_mw, so those results are r3-only and Tier A is impossible.
- **Crowd edges:** they cannot exist in pre-game history. On r3 walk-forward the crowd thread found none (flagged r3-only).
- **Exact rival hourly positions:** these are reconstructed only via ridge (lead180_reverse). There is no order-level data.
- **Curve re-clear against the current master book** (RHAT_BLEND MM leg): all increments use the linear K-impact proxy on the logged our_net.

## Data / process notes

- SCHEMA.md should say that our_net NaN means flat (the blocked hours). runaway_da_curve dropped 177 days because of this, and runaway_when_earn mis-scored those hours.
- `git pull --rebase --autostash origin master` fails with "Cannot rebase onto multiple branches". Threads used `git fetch` followed by `git rebase origin/master`.
