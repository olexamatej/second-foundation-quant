# r2verify_R2V7: non-monotone |Ŝ| sizing, residual forecast, contrarian flip, order shape (R2 only)

Scripts: `research/deep_audit/r2v_R2V7/build.py` and `analyse.py`. Raw output: `/tmp/r2v_R2V7/out.txt`, `results.csv`.
**Data (REPLAY):** sf_r5_nh `hours_base.pkl` contains the captured live curves with our book stripped, for 253 days from 2025-07-31 to 2026-04-25, hours 06–23 (4,484 hours). The baseline is the live ladder `strategy_v2rs.ladder` (H13 on, FRAC 0.5, OFF 20). It is re-cleared with `clear_book`, with own impact K 0.0195 on (n − net_act). Components (fund/residual) come from data/krejzac `spread_components_eur_mwh` via `/tmp/R1_opus/hours.pkl`. Crowd net is the decoded curve from sf_r5_nh `hours.parquet`. Every fitted quantity is walk-forward: it is trained on days < D, with a minimum of 20 days, and before that the hour gets the baseline. Stats are paired daily Δ against the baseline at the same cap. The HAC t is Newey-West with 5 lags. Blocks are Aug–Oct / Nov–Jan / Feb–Apr; the data stops at 2026-04-25, so there is no May–Jun block.
"crowd×3" is a **PROXY**: realised' = realised + 2·residual for our net, i.e. the whole dashboard residual triples at 180.

## Headline (REPLAY, K 0.0195, Δ vs the live book at the same cap)

| candidate | cap | Δ €/day | HAC t | ex-top-5 | days Δ>0 | blocks |
|---|---|---|---|---|---|---|
| baseline live book | 60 | (+3,460/d, t 1.88) | | | | |
| baseline live book | 180 | (+4,117/d, t 0.79) | | | | |
| baseline, crowd×3 PROXY | 180 | (−52,023/d) | | | | |
| 1 bucket gate (5 buckets) | 60 | −538 | −1.50 | −250k | 0.24 | −−− |
| 1 bucket gate (5 buckets) | 180 | −1,752 | −1.00 | −968k | 0.42 | +−− |
| 1 bucket gate (5 buckets) | 180 crowd×3 | +50,784 | +8.67 | +10.9M | 0.70 | +++ |
| 2a size on Ŝ_net (|Ŝ|-only res forecast) | 60 | −357 | −0.51 | −296k | 0.47 | −−− |
| 2a size on Ŝ_net | 180 | +1,337 | +0.58 | −363k | 0.47 | −++ |
| 2b gate Ŝ_net>0 (all features) | 60 | −32 | −0.06 | −174k | 0.39 | +−− |
| 3 contrarian flip (all features) | 60 | −906 | −0.87 | −545k | 0.38 | +−− |
| 3 contrarian flip (all features) | 180 | −1,962 | −0.71 | −1.33M | 0.39 | +−− |
| 4 FRAC 0 (all passive) | 60 | −233 | −0.83 | −118k | 0.49 | +−− |
| 4 FRAC 0.3, only if crowd agrees | 180 | +73 | +0.26 | −50k | 0.53 | ++− |

(Details below. 44 variants reported, see `results.csv`.)

## How to read this

The R2 baseline re-clear is **positive in every |Ŝ| bucket at 60 MW**: €/hour 9 / 59 / 105 / 142 / 745 for 0–2.3 / 2.3–5 / 5–15 / 15–30 / >30, REPLAY, 06–23 UTC only. R1's negative 5–15 bucket (−1.39 €/MWh on the sign·spread) included night hours and used a different sample. On the live hours and the live ladder, sign·spread is +3.3 €/MWh in 5–15, and the passive half adds price improvement. So at 60 MW there is no negative bucket to cut, and every gate or flip costs money. At 180 MW with the crowd held at its 60 MW behaviour, the 5–15 and 15–30 buckets are ≈0 / −35 €/h, and only >30 carries the book.

Descriptive table, in-sample (REPLAY, per hour):

| \|Ŝ\| | sign·fund | sign·res | sign·spread | base PnL €/h cap60 | cap180 | cap180 crowd×3 PROXY | n |
|---|---|---|---|---|---|---|---|
| 0–2.3 | 0.8 | −0.2 | 0.5 | 9 | 9 | 9 | 356 |
| 2.3–5 | 6.9 | −1.9 | 5.1 | 59 | 27 | 52 | 477 |
| 5–15 | 11.2 | −7.9 | 3.3 | 105 | 1 | −1,712 | 1,583 |
| 15–30 | 18.5 | −16.0 | 2.4 | 142 | −35 | −4,874 | 1,431 |
| >30 | 33.7 | −20.8 | 12.9 | 745 | 1,685 | −5,503 | 637 |

## (1) Non-monotone bucket sizing (WF gate: zero size where the trailing bucket mean PnL ≤ 0)

| variant | Δ €/d | HAC t | total | ex-top-5 | Δ>0 | blocks (k€) |
|---|---|---|---|---|---|---|
| 5 buckets, cap 60 | −538 | −1.50 | −136k | −250k | 0.24 | −49/−45/−41 |
| 6 buckets (0,5,10,15,20,30), cap 60 | −864 | −2.44 | −219k | −326k | 0.19 | −64/−75/−80 |
| 5 buckets, cap 180 | −1,752 | −1.00 | −443k | −968k | 0.42 | +58/−34/−467 |
| 6 buckets, cap 180 | −1,751 | −0.85 | −443k | −1,060k | 0.43 | −73/−266/−105 |
| 5 buckets, cap 180, crowd×3 (whole residual) | +50,784 | +8.67 | +12.8M | +10.9M | 0.70 | +3,736/+5,114/+3,999 |
| 5 buckets, cap 180, crowd×3 (predictable tax only) | +50,552 | +10.09 | +12.8M | +11.0M | 0.68 | +++ |
| 5 buckets, cap 180, crowd×1.5 (predictable tax only) | +7,794 | +2.04 | +2.0M | +0.84M | 0.51 | +528/+877/+567 |

Hours kept: 86% at cap 60, 58% at cap 180, 21% at cap 180 crowd×3.

**Reading.** Without crowd scaling, the gate loses at both caps. The WF estimates are noisy and keep switching off buckets that turn out positive. Under a crowd-scaling scenario the gate wins hugely, but that is mechanical: any size reduction wins once the scenario makes full size very negative. The proper comparison is against the simple alternative, **flat cap 60 at 180**:

| scenario (PROXY, predictable tax scales) | base cap 180 €/d | gate cap 180 €/d | flat cap 60 €/d | flat cap 90 €/d |
|---|---|---|---|---|
| crowd ×1 (REPLAY) | +4,117 | +2,365 | +3,460 | – |
| crowd ×1.5 | −10,254 | −2,460 | **−1,481** | −3,048 |
| crowd ×3 | −53,366 | **−2,814** | −16,305 | −25,162 |

The gate is a **hedge against a large crowd scale-up, not an edge.** It beats flat-60 only if the crowd tax really triples. It loses to flat-60 at ×1 and ×1.5. Gate at cap 60 under ×3: −977/d.

## (2) Forecasting the residual ex-ante (WF ridge, target sign(Ŝ)·residual)

Features, all gate-legal: |Ŝ| and min(|Ŝ|,30); residual of D−2 for the same hour and as a day mean (the dashboard settles with a lag, so D−1 is not known at the D−1 12:00 gate); decoded net and crowd of D−1 for the same hour (from the D−1 curve, legal per sf_r5_nh); load_fc; hour-block dummies. **No wind forecast:** it is not in this frame, and I ran out of time to join round-data outlooks.

| feature set | OOS R² | corr(res, pred) | corr(net edge, pred net edge) |
|---|---|---|---|
| \|Ŝ\| only | +0.130 | +0.361 | +0.009 |
| all | +0.130 | +0.366 | +0.026 |
| lags only | +0.016 | +0.153 | −0.015 |

- The residual is predictable, but almost entirely from |Ŝ| itself, which is the tax R1 describes.
- Lags add little. Partial correlations of the |Ŝ|-only forecast error with each feature: crowd_l1 −0.15, net_l1 −0.15, res_l2 +0.07, res_dm2 +0.06, load_fc +0.07. The crowd lag carries real signal, but adding it to the ridge leaves OOS R² unchanged.
- **The forecast of the net edge (fund + residual) has ~0 correlation with the realised net edge (0.01–0.03).** We can predict that the tax grows with |Ŝ|. We cannot predict, hour by hour, which hours net out negative.

| variant | cap | Δ €/d | HAC t | ex-top-5 | Δ>0 | blocks |
|---|---|---|---|---|---|---|
| 2a size on Ŝ_net (\|Ŝ\| only) | 60 | −357 | −0.51 | −296k | 0.47 | −−− |
| 2a size on Ŝ_net (\|Ŝ\| only) | 180 | +1,337 | +0.58 | −363k | 0.47 | −++ |
| 2a size on Ŝ_net (all) | 60 | −732 | −0.63 | −510k | 0.43 | +−− |
| 2a size on Ŝ_net (all) | 180 | −42 | −0.01 | −927k | 0.44 | +−+ |
| 2b gate Ŝ_net>0 (\|Ŝ\| only) | 60 | −316 | −0.88 | −183k | 0.30 | −−− |
| 2b gate Ŝ_net>0 (all) | 60 | −32 | −0.06 | −174k | 0.39 | +−− |
| 2b gate Ŝ_net>0 (all) | 180 | +801 | +0.58 | −216k | 0.40 | +−− |
| 2a Ŝ_net (all), crowd×3 whole residual | 180 | +26,462 | +6.23 | +5.4M | 0.60 | +++ (mechanical, see 1) |

2a sizes q = min(cap, |Ŝ_net|/2K). Ŝ_net is about 0.1–0.3·Ŝ, so this is close to R2V6's β-sizing with a residual adjustment. Its cap-180 number (+1.3k/d, t 0.58, ex-top-5 negative) is not significant.

## (3) Contrarian flip where predicted residual > fundamentals edge

| forecast | flipped hours | cap | Δ €/d | HAC t | flipped-hour PnL alt vs base | blocks |
|---|---|---|---|---|---|---|
| \|Ŝ\| only | 904 (20%) | 60 | −817 | −1.46 | −127k vs +80k | −−− |
| \|Ŝ\| only | 904 | 180 | −2,174 | −1.70 | −367k vs +183k | −−− |
| all | 1,074 (24%) | 60 | −906 | −0.87 | −221k vs +8k | +−− |
| all | 1,074 | 180 | −1,962 | −0.71 | −699k vs −203k | +−− |
| all, crowd×3 PROXY | 1,074 | 180 | +17,437 | +5.07 | +2.06M vs −2.35M | +++ (scenario-driven) |

On real R2 curves, flipping loses even on the flipped hours themselves. Flipping costs the passive price improvement and the fundamentals edge, and the residual does not more than offset it. Positive only under the PROXY ×3 scenario.

## (4) Order shape (FRAC = aggressive share, live 0.5; OFF live 20)

Re-clear on captured curves, so limit prices matter. Crowd held fixed.

| variant | cap 60 Δ €/d (t) | cap 180 Δ €/d (t) | blocks 60 / 180 |
|---|---|---|---|
| FRAC 0.0 (all passive) | −233 (−0.83) | −281 (−0.33) | +−− / +−− |
| FRAC 0.3 | −73 (−0.67) | +23 (+0.07) | +−− / +−− |
| FRAC 0.7 | +62 (+0.59) | −138 (−0.46) | −++ / −−+ |
| FRAC 1.0 (all aggressive) | +180 (+0.71) | −460 (−0.70) | −++ / −−+ |
| OFF 10 / OFF 40 | +8 / −0 (≈0) | – | |
| FRAC 0.0 only if crowd agrees (sign net D−1 = sign Ŝ, 61% of hours) | −202 (−0.84) | +30 (+0.04) | +−− / +−− |
| FRAC 0.3 only if crowd agrees | −67 (−0.71) | +73 (+0.26) | +−− / ++− |
| FRAC 0.0 only if crowd disagrees | −30 (−0.15) | −311 (−0.50) | ++− / −−− |

More passive limits do not capture enough better prices to pay for the missed fills, conditional or not. Everything is within ±1 t. The live 0.5 sits near the flat optimum.

## Variant count and tier

- 44 variants in `analyse.py` plus 10 in `crowd_fair.py`, 54 in total. The Bonferroni-ish bar for a single REPLAY winner is about |t| ≥ 3.3.
- **No variant reaches the R2-only bar** (t ≥ 2, same sign in ≥ 3/4 blocks) on REPLAY without crowd scaling. The 6-bucket gate at cap 60 is the only |t| > 2, and it is *negative* (−2.44, −−−).
- Every |t| > 2 positive result relies on the crowd-scaling PROXY, where any size reduction wins. Within those scenarios, flat cap 60 beats the gate at ×1.5 and the gate beats flat cap 60 at ×3. Which one is right depends on the true 180-MW crowd multiplier, and that can only come from the first 180 MW days (residual monitor, R1 §5b).
- History tiers A/B do not apply: history has no crowd and no residual.

## Caveats

- Re-clear holds the crowd fixed (correct for 60, wrong for 180). The 180 numbers without scaling are optimistic if the crowd scales.
- The crowd×k PROXY puts no own-impact term on the incremental crowd, and it scales the residual linearly in our net.
- The components come from the dashboard, and the residual includes our own impact (≈ −0.3M of the 60 MW total, R1).
- No wind-forecast feature (item 2 is incomplete on that point).
- The data ends at 2026-04-25 (hours_base), so there is no May–Jun block.

## Verdict
(1) bucket gate: NOTHING at 60. SHADOW at 180 only as a pre-registered hedge if the live residual monitor shows tax ≥ ~2× the 60 MW level; otherwise flat cap 60 dominates · (2) residual forecast / Ŝ_net sizing: NOTHING (net-edge forecast corr ≈ 0.02) · (3) contrarian flip: NOTHING · (4) order shape (FRAC/OFF, crowd-conditional): NOTHING
