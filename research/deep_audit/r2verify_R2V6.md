# R2V6: conviction sizing q = min(cap, β·|Ŝ|/(2K)) on an R2 re-clear

Author: R2V6. Research only: no edit under `bot/`, no commit, no service touched.
Scripts: `research/deep_audit/r2v_R2V6/beta_size.py` (re-clear) and `analyse.py` (stats). Raw output: `/tmp/r2v_R2V6/analyse.txt`, `runs.pkl`.

## Headline (REPLAY, own K 0.0195, crowd as observed at 60 MW; paired daily Δ against the baseline H13-nonight β=1 at cap 60; 253 days)

| book | level €/d | Δ vs base60 €/d | HAC t | Δ ex-top5 €/d | share Δ>0 | blocks ASO/NDJ/FMA | Δ day p5 / worst | crowd×3 PROXY Δ vs base60 |
|---|---|---|---|---|---|---|---|---|
| **baseline cap 60, β=1** | +3,462 (t 1.87) | 0 | – | – | – | – | – | 0 (level −12.5k) |
| baseline cap 180, β=1 (live book uncapped) | +4,082 (t 0.78) | +619 | +0.18 | −2,405 | 0.49 | +−+ | −84k / −255k | **−29.6k (t −8.4)** |
| cap 180, β=0.10 | +4,454 (t 1.96) | +991 | +1.10 | −135 | 0.53 | +++ | −20k / −67k | +0.5k (t +0.5) |
| cap 180, β=0.15 (R1's candidate) | +5,472 (t 1.69) | **+2,009** | +1.21 | +52 | 0.53 | +++ | −29k / −159k | **−6.3k (t −3.6)** |
| cap 180, β=0.25 | +5,513 (t 1.30) | +2,051 | +0.81 | −471 | 0.47 | +++ | – | −17.0k |
| cap 180, walk-forward β (expanding) | +4,338 (t 0.98) | +875 | +0.32 | −2,026 | 0.47 | +−+ | – | −20.6k |
| cap 60, β=0.15 | +3,268 (t 1.97) | −195 | −0.49 | −641 | 0.47 | +−− | – | +1.3k (t +2.9) |

**In short:** no variant reaches the R2 bar (t ≥ 2 with the same sign in ≥ 3/4 blocks). The highest EV with the crowd held fixed is β 0.15 at cap 180, at +2.0k/day (t 1.2). It is positive in all 3 blocks and at all 3 own-impact K, but it loses 6.3k/day if the crowd's impact triples. β 0.10 at cap 180 is the one rule that is **never worse than baseline cap 60** across K and crowd ×1/×2/×3, though its edge is small: +1.0k/day, t 1.1. Shrinking β at cap 60 does not help at fixed crowd.

## Data and provenance
- **REPLAY.** Base curves come from `research/sf_r5_nh/out/hours_base.pkl`, which is the released D−1 curve with our logged orders stripped, plus the inferred ladder anchor d̂, recomputed traded Ŝ (= `data/shat_full`) and the realised price. Coverage is 2025-07-31..2026-04-25: **253 days, 4,484 hours, 06–23 UTC only** (night off, as live), restricted to hours with a full logged 10-order book. The cache stops at 04-25, so there is no May–Jun block; extending it needs `prep.py` re-run on newer curves, which was not done within the time budget.
- Books are the exact v2rs H13 ladder (`strategy_v2rs._tranches`, FRAC 0.5, OFF 20, WEAK_OFF 10, WEAK_S 13 from 2026-01-26 as live). The only change is `q = min(cap, β·|Ŝ|/(2·K_REAL))`. Clearing is `bot/_v2_backtest.clear_book`, the same clearing as `bot/impact`.
- PnL_h = n·(real − K_own·(n − n_actual) − DA'). **Check:** baseline cap 60 β=1 gives +3,462 €/d against sf_r5_nh's +3.47k. It reproduces.
- **Crowd ×m (PROXY on REPLAY):** real' −= (m−1)·0.029·crowd_net (decoded crowd net, `sf_r5_nh/out/hours.parquet`), with curves and DA unchanged. This is the same construction as `sf_r5_nh/proxy180.py`. It is pessimistic and nearly circular, because it assumes the full extra crowd impact lands on the realised price, linearly, with no team adaptation.
- HAC t uses Newey-West on daily Δ with lag 5. Ex-top5 is the mean Δ with the 5 best Δ days removed. Blocks: ASO = Aug–Oct 2025, NDJ = Nov–Jan, FMA = Feb–Apr 25.

## Walk-forward β (task 2)
β_D is the OLS slope of (realised − re-cleared base DA) on Ŝ, using prior R2 days only, clipped to [0.03, 1]. It needs at least 20 prior days; before that β = 1, the live rule.
- The full-R2 in-sample slope is **0.27**, not 0.14. R1's 0.14 used the dashboard spread, which includes our own impact and the night hours. The expanding-window β has a median of 0.27 (IQR 0.24–0.32). The 60-day β is noisy: median 0.20, IQR 0.10–0.37.
- **Walk-forward fails to recover the gain.** At cap 180, expanding gives +875/d (t 0.32, NDJ negative) and 60-day gives −214/d (t −0.09, 2 of 3 blocks negative). At cap 60 both are negative.
- So β 0.10–0.15 is a hand choice that an honest estimator would not pick. The β curve at cap 180 is flat from 0.10 to 0.25 in EV, and the tail and crowd risk rise steeply with β. That is the real argument for small β: it is not calibration, it is risk.

## Full tables (REPLAY; all 7 sizing rules × 2 caps × 3 K)

Paired Δ vs baseline cap 60 β=1, by own K. Format: Δ €/d (HAC t) [ex-top5] blocks.

| variant | K 0.0075 | K 0.0195 | K 0.029 |
|---|---|---|---|
| cap 60 β0.10 | −468 (−0.83) [−1,141] +−− | −385 (−0.68) [−1,060] +−− | −319 (−0.56) [−995] +−− |
| cap 60 β0.15 | −255 (−0.64) [−699] +−− | −195 (−0.49) [−641] +−− | −147 (−0.37) [−595] +−− |
| cap 60 β0.25 | – | −102 (−0.39) [−365] +−− | – |
| cap 60 β0.5 | – | −19 (−0.17) [−122] ++− | – |
| cap 60 wf-exp | −144 (−0.67) [−339] +−− | −116 (−0.54) [−312] +−− | −94 (−0.44) [−291] +−− |
| cap 60 wf-60 | – | −578 (−0.95) [−1,370] +−− | – |
| cap 180 β1.0 | +3,484 (+1.03) [+444] +++ | +619 (+0.18) [−2,405] +−+ | −1,648 (−0.49) [−4,660] −−− |
| cap 180 β0.10 | +1,060 (+1.17) [−91] +++ | +991 (+1.10) [−135] +++ | +937 (+1.04) [−170] +++ |
| cap 180 β0.15 | +2,467 (+1.47) [+462] +++ | +2,009 (+1.21) [+52] +++ | +1,647 (+1.00) [−272] +++ |
| cap 180 β0.25 | +3,315 (+1.29) [+749] +++ | +2,051 (+0.81) [−471] +++ | +1,049 (+0.41) [−1,436] +−+ |
| cap 180 β0.5 | +3,543 (+1.12) [+607] +++ | +1,272 (+0.40) [−1,634] +++ | −525 (−0.17) [−3,409] +−− |
| cap 180 wf-exp | +2,455 (+0.89) [−490] +++ | +875 (+0.32) [−2,026] +−+ | −375 (−0.14) [−3,242] +−+ |
| cap 180 wf-60 | – | −214 (−0.09) [−2,901] +−− | – |

Paired Δ vs baseline **cap 180** β=1, at K 0.0195: β0.10 +372 (t 0.12); **β0.15 +1,390 (t 0.58, +++)**; β0.25 +1,431 (t 0.90, +++); β0.5 +653 (t 1.05, +++, ex5 −75); wf-exp +256 (t 0.18). At K 0.029, every β < 1 at 180 beats β=1 at 180, from +1.1k to +3.3k/d, with t up to 1.81 (β0.5) and +++ blocks. At K 0.0075, β=1 at 180 is the best book (+7.0k/d level). The value of shrinking β at 180 therefore depends on own-impact K, which is measured at 0.0197 (R1). All levels and the remaining pairings are in `/tmp/r2v_R2V6/analyse.txt`.

Daily levels at K 0.0195 (€/d, HAC t, day p5, worst day):

| book | mean | t | p5 | worst | mean filled MW |
|---|---|---|---|---|---|
| cap 60 β1 (baseline) | +3,462 | 1.87 | −46k | −122k | 47 |
| cap 60 β0.15 | +3,268 | 1.97 | −36k | −122k | 37 |
| cap 180 β1 | +4,082 | 0.78 | −130k | −378k | 128 |
| cap 180 β0.10 | +4,454 | 1.96 | −42k | −190k | 37 |
| cap 180 β0.15 | +5,472 | 1.69 | −64k | −281k | 55 |
| cap 180 β0.25 | +5,513 | 1.30 | −98k | −369k | 82 |

## Crowd sensitivity at 180 (PROXY on REPLAY, own K 0.0195)

| book | crowd ×1 | crowd ×2 | crowd ×3 |
|---|---|---|---|
| cap 60 β1 (baseline) | +3.5k | −4.5k | −12.5k |
| cap 60 β0.10 | +3.1k | −3.3k | **−9.7k** |
| cap 60 β0.15 | +3.3k | −3.9k | −11.1k |
| cap 180 β1 | +4.1k | −19.0k | −42.0k |
| cap 180 β0.10 | +4.5k | **−3.8k** | −12.0k |
| cap 180 β0.15 | **+5.5k** | −6.6k | −18.7k |
| cap 180 β0.25 | +5.5k | −12.0k | −29.5k |
| cap 180 wf-exp | +4.3k | −14.3k | −33.0k |

Paired Δ at crowd ×3 vs the ×3 baseline at cap 60: cap 180 β0.10 +468 (t 0.48); β0.15 **−6,281 (t −3.62, −−−)**; β1 −29,580 (t −8.39). Paired Δ worst day vs baseline 60 is −67k for β0.10, −159k for β0.15 and −255k for β1 at ×1; at ×3 it is −87k, −208k and −337k (all on 2026-04-10).
If the crowd's impact really doubles or triples, **every** sign-following book loses, and the only partial defence is small size. This is the T1/T2 trigger territory of R1 §5b. This report cannot decide that; only live 180 MW days can.

## Variant count
There are 7 sizing rules (β ∈ {0.1, 0.15, 0.25, 0.5, 1.0}, plus WF-expanding and WF-60) × 2 caps = 14 books. K and crowd values are sensitivities, not selection. β=1 at cap 60 is the baseline, so there are **13 candidates** against it. A Bonferroni 5 % bar would be about t ≥ 2.9, and nothing comes near it. The best t is 1.21 (β0.15/180) at K 0.0195.

## Recommendation for the 180 MW phase (needs the user's explicit yes, because it is an order-writing change)
1. **Do not run the live book at full 180 (β=1).** Its EV equals cap 60 at the measured K (+0.6k, t 0.18), its tail is 3× fatter (worst Δ −255k/day), and it is the worst book under any crowd scaling (−29.6k/day at ×3).
2. **Preferred: cap 180 with β = 0.10.** EV is +1.0k/day over Qmax 60 (+4.5k level, t 1.96 level, Δ t 1.10) and positive in all 3 blocks and at all 3 K. It is not worse than Qmax 60 under crowd ×2 (+0.7k) or ×3 (+0.5k), and its mean filled MW (37) is *below* the current 47. Downside: paired Δ p5 is −20k/day and the worst day is −67k against Qmax 60; the level's worst day is −190k against −122k. Over 480 rounds that is about +0.5M EV if the crowd stays at its 60 MW behaviour.
3. **Higher-EV alternative: β = 0.15 at cap 180**, if the user believes the crowd's tax will *not* scale. That gives +2.0k/day (≈ +1.0M over 480 rounds, t 1.2, +++, ex5 ≈ 0). It costs −6.3k/day (t −3.6) if crowd impact triples, and its worst-day Δ is −159k.
4. **If no code change is approved: Qmax 60** (`research/sf180_search/qmax60.diff`). It is the baseline, and only β0.10/180 weakly dominates it.
5. Pair any choice with R1's §5b kill triggers. After ≥10 settled 180 MW days, re-fit the net slope and the crowd net. If the |Ŝ| > 30 bucket nets < 0, cut to β0.10 at cap 60 or smaller. That is the best crowd-×3 book here (−9.7k against −12.5k).
6. Not tested: walk-forward β is not usable (see above). Do not ship an adaptive β.

Verdicts: cap180 β0.10 — DEPLOY-CANDIDATE (risk-dominant over Qmax 60; fails the R2 t≥2 bar at t 1.10, user yes needed) | cap180 β0.15 — SHADOW (best fixed-crowd EV, t 1.21, −6.3k/d under crowd ×3) | cap180 β1 (uncapped live) — NOTHING | cap60 β<1 — NOTHING | walk-forward β — NOTHING
