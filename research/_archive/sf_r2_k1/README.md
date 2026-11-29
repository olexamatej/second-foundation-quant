# sf_r2_k1: what K should the ladder use? (K_REAL = K0 = 0.0195)

**Data.** I fetched new live DA curves read-only, so `data/orders_decode/curves/` now runs from 2025-05-16 to **2026-01-27** (257 days; 2026-01-28 is not released yet).
- Our orders are stripped from each curve to give the base curve (`bot/impact` + `sf_re_re6/reclear.strip`).
- 2025-10-30..11-08 have no matching round.
- Our logged book at K = 0.0195 is rebuilt from (Ŝ, D̂) and matches **96.6 %** of 3526 hours on 170 days.
  - D̂ is backed out of the passive half of the book.
  - |Ŝ| = 2·K·q when q is below the cap; otherwise I use the logged Ŝ when its sign matches.
- Scripts: `build.py` writes `out/hours.csv` and `out/kgrid.csv`. `analyse.py` writes `out/analyse.txt`, which holds all the tables.

## TL;DR
1. **DA impact is about 0.007 per MW and falling.** The mean K60 on the base curve is 0.0077 for 07-31..12-07, 0.0057 for the new 12-08..01-27, and 0.0048 in Jan 2026. The median is about 0.002, and 84 % of 6 MW orders move nothing.
2. **The PnL-relevant number** is the q-weighted slope of our own book (cost = K·q²).
   - 60 MW overall: **K_qw = 0.0069**, 90 % CI [0.0064, 0.0074].
   - 07-31..12-07: 0.0075. New window: **0.0054** [0.0045, 0.0065].
   - Own impact costs 0.31–0.47k/day.
3. **The realised self-impact (the 0.0195 from the imbalance regression) cannot be identified hourly.**
   - Our-net coefficient with day FE: −0.03 ± 0.045. With Ŝ as a control: −0.07 ± 0.047 overall and −0.11 ± 0.056 in the new window. The cap-change test gives −0.12 ± 0.075.
   - All of these have the impact sign, but the SEs are 2–3× K, so they neither confirm nor reject 0.0195.
   - The crowd's decoded net comes out **positive** (+0.011 ± 0.005), which means skill, not impact. This matches sf60_h4.
   - Day FE absorbs the day-level system imbalance. That is the level where earlier work found K_real: live_impact 60 MW −0.0205 ± 0.002, and crowd_mech −0.031..−0.045 per MW of crowd flow at 20 MW.
4. **The ladder PnL is flat in K.** At 60 MW the cap binds in nearly every hour: |net| is 45–48 MW for every K. So K changes only the rung spacing.
   - Over all 170 days, the Δ vs 0.0195 stays within ±45 €/day (|t| < 0.7) for K from 0.004 to 0.03.
   - The sign flips between windows. Lower K helped on 07-31..12-07 (+130, t 0.8–1.3) and hurt on 12-08..01-27 (−310..−416, t −1.9..−2.0).
5. **K does not correlate with our PnL** (daily corr 0.02, hourly 0.01) **or with fill rate** (−0.07 / −0.03).
6. **Recommendation: keep K0 = 0.0195.**
   - It equals K_DA (0.007) + K_real (about 0.012–0.02, from the day-level estimates) and sits inside every CI.
   - No alternative K improves PnL robustly.
   - If you want one change to test, try **K = 0.0125** (all-period best +45/day, t 0.6, ex5 +41). It is within noise and does not meet Tier B.

## 1. DA impact K on the base curve (market order, mean of buy and sell), €/MWh per MW
| period | mean K6 | mean K24 | mean K60 | median K60 | p90 K60 | hours |
|---|---|---|---|---|---|---|
| 20 MW 05-16..07-30 | 0.0080 | 0.0075 | 0.0075 | 0.0018 | 0.016 | 1824 |
| 60 MW 07-31..12-07 | 0.0070 | 0.0077 | 0.0077 | 0.0023 | 0.020 | 3120 |
| **NEW 12-08..01-27** | 0.0059 | 0.0058 | **0.0057** | 0.0017 | 0.014 | 1224 |

**By size** (all 60 MW hours): the mean is 0.0067 / 0.0071 / 0.0072 / 0.0071 / 0.0071 / 0.0071 for 6 / 12 / 24 / 36 / 48 / 60 MW, so it is linear. The median is 0 / 0 / 0 / 0.0004 / 0.0015 / 0.0020. The share of zero moves falls from 84 % at 6 MW to 28 % at 60 MW. Buy and sell are the same (0.0071 / 0.0071).

**By block** (mean K60, q-weighted own K): 00-05 0.0068 / 0.0070 · 06-09 0.0075 / 0.0078 · 10-15 0.0065 / 0.0060 · **16-19 0.0087 / 0.0074** · 20-23 0.0065 / 0.0067.

**By month** (mean K60): May 0.0062 · Jun 0.0085 · Jul 0.0074 · **Aug 0.0105** · Sep 0.0081 · Oct 0.0066 · Nov 0.0054 · Dec 0.0067 · **Jan 0.0048**.

**By state** (mean K60):
- Base DA low / mid / high tercile: 0.0061 / 0.0064 / **0.0087**. A high price level sits on the steep part of the merit order.
- Slope regime, by tercile of the D−2 daily K: 0.0057 / 0.0071 / 0.0085. It is gate-legal but weakly persistent (corr with D−2 0.27).

**Our side**: sells 0.0060, buys 0.0076 (q-weighted).

## 2. Our own impact (q-weighted K_qw = Σ|net|·Δp / Σnet²), 90 % CI from a day bootstrap
| window | hours | days | mean \|net\| | K_qw | 90 % CI | cost €/day |
|---|---|---|---|---|---|---|
| 20 MW | 1345 | 76 | 19.7 | 0.0083 | [0.0068, 0.0098] | 58 |
| 60 MW 07-31..12-07 | 2719 | 120 | 50.3 | 0.0075 | [0.0069, 0.0081] | 469 |
| **60 MW 12-08..01-27** | 1021 | 51 | 51.4 | **0.0054** | [0.0045, 0.0065] | 311 |
| 60 MW all | 3740 | 171 | 50.6 | **0.0069** | [0.0064, 0.0074] | 422 |

Mean and q-weighted agree, because the impact is linear in size. The median per-hour impact is 0: in most hours we stay on one step.

## 3. Realised impact: spread = realised − DA on our net, crowd net (decoded, excluding us) and market net
Day FE, SEs clustered by day. If the realised price moves by −K_real per MW of net, the spread slope should be −(K_real + ~0.007).

| window | own | own (+crowd) | crowd | market | own (+crowd+Ŝ) | days |
|---|---|---|---|---|---|---|
| 20 MW | +0.51 ± 0.17 | +0.24 ± 0.20 | +0.064 ± 0.020 | +0.076 ± 0.016 | +0.00 ± 0.20 | 76 |
| 60 MW 07-31..12-07 | +0.022 ± 0.049 | −0.035 ± 0.058 | +0.012 ± 0.006 | +0.009 ± 0.005 | −0.048 ± 0.062 | 120 |
| 60 MW 12-08..01-27 | +0.040 ± 0.056 | −0.016 ± 0.060 | +0.011 ± 0.008 | +0.008 ± 0.007 | **−0.110 ± 0.056** | 51 |
| 60 MW all | +0.028 ± 0.037 | −0.029 ± 0.045 | +0.012 ± 0.005 | +0.009 ± 0.004 | −0.073 ± 0.047 | 171 |

**Cap-change test** (spread ~ Ŝ + sgn(Ŝ) + sgn(Ŝ)·cap, day FE, 232 days): −0.12 ± 0.075 per MW of cap.

How to read the table:
- Our net is endogenous: we trade the side we predict, so it carries a positive skill bias. Once Ŝ is controlled, the coefficient turns negative (impact sign), but its SE is about 0.05.
- So the hourly data can only say that K_real is somewhere in [−0.01, +0.2]. 0.0195 is consistent with it.
- Decoded crowd and market flow show a positive slope, which is skill or co-movement, not impact. The decoder misses hidden 1200 buys.
- The realised mechanism is system imbalance, which lives mostly at the day level and is absorbed by the day FE. The day-level estimates in `research/live_impact.md` (60 MW K_real −0.0205 ± 0.0021) and `research/crowd_mech/REPORT.md` remain the best evidence that the 0.0195 is real.

**Correlations** (60 MW): daily corr(K60, our PnL) = 0.02 and corr(K60, fill rate) = −0.07. Hourly: 0.01 and −0.03. Fills do not depend on how steep the curve is.

## 4. PnL vs ladder K (sanity table)
Setup: the H13 ladder (live: OFF 20, WEAK_S 13 / WEAK_OFF 10) is rebuilt at K and re-cleared on the base curve. realised' = realised − kr·(net − net_act). Only the 96.6 % of hours where the book matches are used. Δ is vs K = 0.0195, in €/day (t, ex-top-5).

| K | 07-31..12-07 kr 0 (119 d) | 12-08..01-27 kr 0 (51 d) | all kr 0 (170 d) | all kr 0.0195 | mean \|net\| MW |
|---|---|---|---|---|---|
| 0.004 | +161 (0.76, +150) | −383 (−1.87, −440) | −2 (−0.01, −5) | −43 (−0.26) | 48.5 |
| 0.0077 | +130 (0.80, +117) | −310 (−1.85, −333) | −2 (−0.01, −9) | −31 (−0.25) | 48.1 |
| **0.0125** | +129 (1.33, +129) | −149 (−1.63, −177) | **+45 (0.62, +41)** | +29 (0.40) | 47.5 |
| 0.0195 (live) | 3077/d | 956/d | 2441/d | 2441/d | 46.5 |
| 0.03 | −57 (−0.61) | +107 (0.94, +120) | −8 (−0.10) | +6 (0.08) | 45.4 |

The size barely moves, so K acts through the rung spacing (2K·(q/2)/5 per half: 0.23 €/rung at 0.0195 vs 0.09 €/rung at 0.0077). The effect is ±0.1–0.4k/day and changes sign between windows.

## Hand-off to the K0 backtest agent
Suggested setup:
- **Grid**: K0 ∈ {0.0077, 0.0125, 0.0195, 0.03}.
- **Center**: 0.0195. It equals K_DA 0.0069 (CI 0.0064–0.0074, latest 0.0054) plus K_real of about 0.0125 (day-level 0.0205 ± 0.002, hourly not identified).
- **Realised sensitivity**: run kr ∈ {0, 0.0195}.

What to look for:
- Watch the decoupling. q = min(cap, |Ŝ|/2K) uses the total K, but the spacing should probably reflect K_DA only, because rung prices only face the DA curve.
- A split variant is worth one history run: q with K = 0.0195, spacing with K = 0.007. Live does not separate them, since the cap binds anyway.

## Ranked candidates
1. **Keep K0 = 0.0195** (no change). The evidence does not support moving it.
2. **K0 = 0.0125** for spacing only, as a Tier B test. Live all-window Δ +45/day, t 0.62. It is negative in the new window (t −1.6), so the signs are not the same across windows. Not Tier B as it stands; it needs the history run.
3. Not worth pursuing: lowering K to the DA value 0.007 (new window −310/day, t −1.85), and K-regime switching (K does not correlate with PnL or fills).
