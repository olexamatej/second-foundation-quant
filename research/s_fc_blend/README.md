# s_fc_blend: trailing-accuracy forecaster blend vs fixed `da_weights`, as an implied-spread leg

Research only. `bot/` is untouched and nothing is deployed. Data comes from the sf.krejzac.cz mirror only (not committed; cached in `/tmp/sfk/fcb_dl`). Pre-registration: `PREREG.md`.

**Hypothesis:** EQF's low-variance edge since 2028-04-26 comes from a better estimate of the DA forecast error. They might get it from a blend that tracks which forecaster has been accurate recently, instead of the fixed provider weights.

**Prior work (not redone):**
- `t_solar_hunt` #3 (8fe96e8): solar per-provider ridge and best-provider weights. KILL.
- `rev_provider` (f7c9226/ec80dca): inverse-MSE weighting of the wind/load **revision** jumps. KILL.

**New here:**
- the **level** gap on wind + load + solar;
- per-hour-of-day trailing weights;
- 7/14/28-day windows;
- the sim's per-MW price sensitivity.

## Verdict: KILL all 3 (Tier B not met; z < 0)

Exact curve re-clear vs the OWN book. Δ in EUR/day at k 0.02 (k 0.028 gives the same verdict, see `out_score.txt`).

| variant | S26 60 MW (n148) | S27 180 MW (n174) | z | ex5 S26 / S27 | 2028 proxy (n38, K .0195) | verdict |
|---|---:|---:|---:|---:|---:|---|
| B14h: inverse-MAE, 14 d, per hour (primary) | −489 t−0.88 | −225 t−0.09 | −0.69 | −1.0k / −3.3k | +563 t+0.10 | KILL |
| BEST7h: best provider, 7 d, per hour | +344 t+0.69 | −1,944 t−0.88 | −0.13 | −0.2k / −4.1k | −1,376 t−0.32 | KILL |
| B28: inverse-MAE, 28 d pooled, wind + load | −267 t−0.53 | −364 t−0.17 | −0.50 | −0.8k / −2.9k | +16 t0.00 | KILL |

- The re-clear self-check reproduces the logged fill in 99.83 % of hours.
- Placebo was not run: no variant has positive z, so a placebo test cannot change the verdict.

## Why (`mech.py` → `out_mech.txt`)

The fixed DA view is already close to the best blend you can build from the four providers. Hourly MAE in MW:

| | DA view | B14h | BEST7h | equal-weight |
|---|---:|---:|---:|---:|
| wind S27 | 1696 | 1640 (−3 %) | 1820 | 1640 |
| load S27 | 731 | 723 (−1 %) | 768 | 731 |
| solar S27 | 2430 | 2434 | 2571 | 2444 |
| wind 2028 | 1663 | 1673 | 1850 | 1668 |

- A 0–3 % MAE gain at −0.019 EUR/MWh per MW is about 1 EUR/MWh of signal. That is negligible next to the 40–60 EUR/MWh implied-spread noise.
- Picking the best recent provider is **worse** in every cell. Provider skill does not persist at a 7-day horizon.
- Correlation of the gap with the spread is between −0.03 and +0.06 in both summers (`fcb.py legs`).
- `spread_per_mw_eur` is a constant in the sim (wind −0.0191, solar −0.0195, load +0.0211). It adds no information beyond the MW gap.
- So EQF's edge is not a recency-weighted forecaster blend of these four providers. It must come from somewhere else, for example sizing or execution, or information outside `forecasters_mw`.

## Files
- `fcb.py legs | reclear`: builds the signal and runs the exact re-clear (harness `rhat_mm_verify`).
- `score.py`: scores the summers and the 2028 linear proxy. Add `placebo` to run the placebo test.
- `mech.py`: accuracy check.
