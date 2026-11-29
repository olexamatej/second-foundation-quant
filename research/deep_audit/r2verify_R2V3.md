# R2V3: Qmax size-scaling on R2 for the 180 MW phase (first answer 02:05 UTC)

**Recommendation: Qmax 60 at the 180 MW cap**, using the live rule q = min(60, |Ŝ|/(2·0.0195)). Do not let the book scale to 180.

**Expected value and downside of Qmax 60 at 180 MW** (REPLAY, K_self 0.0195):

| crowd world | mean €/d | 5th-pct day | worst day |
|---|---|---|---|
| crowd does not grow | +3.5k | −46k | −122k |
| crowd ×2 | −1.3k | −52k | −133k |
| crowd ×3, linear | −6.1k | −58k | −143k |

**Qmax 180 under the same worlds:** +4.1k / −9.9k / −23.8k per day, with a 5th-percentile day of −130..−168k and a worst day of −378..−441k.

**Important for the main thread: the bot has no Qmax knob.** `grep QMAX bot/` finds nothing, and the ladder reads the cap from the brief. So **at 03:00 the live book will trade q = min(180, |Ŝ|/0.039) automatically.** Keeping 60 is an order-writing change and needs the user's explicit yes. The smallest form of that change is clamping `cap_mw` to 60 in `strategy_v2rs.ladder`.

## Data and method (all numbers REPLAY unless marked)
- **Window:** R2 days 2025-07-31..2026-04-25, 253 days, 4484 hours (06–23 UTC, full logged book). It uses check.py's assembly: the Ŝ parquet `sf_r5_nh/out/shat_full.parquet`, curves in `data/orders_decode/curves`, round data in `/tmp/sfrefit_nh`, and H13 on from 2026-01-26.
- **Reproduction check:** the baseline at Qmax 60 is **+3.46k €/d**, which matches check.py's dry run (+3462).
- **Re-clear:** the live ladder `rs.ladder` runs at cap = Qmax and is cleared on the 60 MW curves (`clear_book`). PnL = n·(real − K·(n − net_act) − γ·Ŝ − pb).
  - K is own impact, at 0.0075 / 0.0195 / 0.029.
  - The **flat** rule uses the same ladder, but q = Qmax always.
- **Crowd sensitivity (PROXY assumption):** the extra crowd term shifts the realised price against Ŝ by γ·Ŝ. Fills are held at the 60 MW curves.
  - Calibration (C5): from 20 to 60 MW the crowd grew ×3.36 (131→363 MW/h) and the S~Ŝ slope fell .426→.207. That is −0.219 per +0.70× of the 60 MW crowd, or **γ ≈ 0.31 per extra 1× of the 60 MW crowd.**
  - The worlds are therefore:
    - ×1: γ 0
    - ×2: γ 0.31
    - ×3 with the 0.68 damage factor seen at 20→60: γ 0.42
    - ×3 linear: γ 0.62
    - ×3 br-style (0.029 × 2 × crowd slope 16.7 MW/€): γ 0.97, an extreme
- **Scripts:** `research/deep_audit/r2v_R2V3/{qmax.py, analyze.py, small.py}`. Outputs are in `/tmp/r2v_R2V3/{out.txt, qmax.csv, variants.csv, small.txt}`.

## Headline: mean €/d by Qmax (proportional rule), K_self 0.0195, 5th-percentile day in brackets

| γ (crowd world) | Q30 | Q45 | **Q60** | Q90 | Q120 | Q180 |
|---|---|---|---|---|---|---|
| 0 (×1) | +2.0k (−23k) | +2.8k (−35k) | **+3.5k (−46k)** | +4.3k (−70k) | +4.7k (−91k) | +4.1k (−130k) |
| 0.10 | +1.2 | +1.6 | **+1.9** | +2.0 | +1.6 | −0.4 |
| 0.20 | +0.4 | +0.5 | **+0.4** | −0.3 | −1.4 | −4.9 |
| 0.31 (×2) | −0.4 | −0.8 | **−1.3** | −2.8 | −4.8 | −9.9 |
| 0.42 (×3 at 0.68) | −1.3 | −2.1 | **−3.0** | −5.3 | −8.1 | −14.8 |
| 0.62 (×3 linear) | −2.8 (−30k) | −4.4 (−45k) | **−6.1 (−58k)** | −10.0 (−84k) | −14.2 (−113k) | −23.8 (−168k) |

The same table at K 0.0075 and at K 0.029 is in `/tmp/r2v_R2V3/small.txt`:
- At K 0.0075, γ 0: Q180 +7.0k vs Q60 +3.5k.
- At K 0.029, γ 0: Q180 +1.8k vs Q60 +3.4k.

### Paired Δ vs Q60 when the crowd does not grow (γ 0): the only data-only test

| Qmax | K 0.0075 | K 0.0195 | K 0.029 |
|---|---|---|---|
| 90 | +1.3k/d, t 1.43, ex5 +119k | +0.9k, t 0.98, ex5 +20k | +0.5k, t 0.62, ex5 −59k |
| 120 | +2.2k, t 1.29 | +1.2k, t 0.70, ex5 −85k | +0.4k, t 0.23 |
| 180 | +3.5k, t 1.03 | +0.6k, t 0.18, ex5 −596k; blocks +1.6/−0.1/+0.3k | −1.6k, t −0.49 |

- t is HAC (Newey-West, lag 5).
- Share of days with Δ > 0 is 0.48–0.52.
- **Even with zero crowd growth, no size increase passes on R2** (t ≤ 1.4 everywhere).

**Flat-at-cap** is worse than proportional at every Qmax ≥ 90: at γ 0, K 0.0195, Q180 flat is +2.8k vs proportional +4.1k. At Q60 the two are almost the same (Δ −0.2k).

### Break-even γ: above it the larger size loses to Q60

| | K 0.0075 | K 0.0195 | K 0.029 |
|---|---|---|---|
| Q90 vs Q60 | 0.17 | 0.12 | 0.08 |
| Q120 vs Q60 | 0.15 | 0.09 | 0.03 |
| Q180 vs Q60 | 0.12 | **0.03** | 0.00 |

- **Q180 beats Q60 only if the extra crowd at 180 MW costs < 0.03 € per € of Ŝ, i.e. less than 1/10 of the ×2 world.**
- Q60 itself breaks even (total PnL 0) at γ ≈ 0.23.

## Recommendation detail
- **Equal weights on ×1 / ×2 / ×3 (at 0.68), K 0.0195:**

  | Qmax | EV €/d |
  |---|---|
  | Q30 | +0.1k |
  | Q45 | −0.0k |
  | **Q60** | **−0.3k** |
  | Q90 | −1.3k |
  | Q120 | −2.7k |
  | Q180 | −6.9k |

- **Max regret:**
  - Q60: 0.6–3.5k/d. Its worst case is the ×1 world at K 0.0075, where Q180 earns +7.0k.
  - Q180: 21k/d in the ×3-linear world (17.7k/d vs Q60).
- **The 5th-percentile day** scales almost linearly with size: −46k at Q60 vs −130k at Q180.
- Q45 / Q30 are equally good on EV and safer in crowded worlds, but cost 0.7–1.5k/d if the crowd does not grow.
- **Q60 is the book actually validated in R2**, which is why I recommend it over Q45. Q45 is the minimax choice if the user wants to be more defensive; C5 found the same.
- **Re-open rule after 5–10 settled 180 MW days**, using check.py [1]: crowd net slope (60 MW: 18.7 MW/€, sd 495 MW/h).
  - Slope ≤ ~1.3× (≤ 24 MW/€), and baseline edge per MWh not below the 60 MW level: consider Q90.
  - Slope ≥ 2× (≥ 37 MW/€): consider Q45.

## Assumptions the recommendation is sensitive to
1. **Crowd growth at 180 MW (γ)** dominates everything. The γ calibration comes from one 20→60 step and is **confounded**: Ŝ skill had already fallen in July 2025, at 20 MW (C2/C3). If the crowd does not scale, Q90–120 gains about +1k/d (not significant).
2. **Own-impact K:** low K (0.0075) favours size; K 0.029 makes Q180 worse than Q60 even with no crowd growth.
3. **Fills come from the 60 MW curves.** A ×3 crowd in the DA curve itself would also worsen our DA clearing price, which is not modelled beyond γ. This makes the larger books look better than they are.
4. **History (no crowd, 550 days, C5) favours the bigger cap** (180 MW ≈ 29k/d vs 60 MW ≈ 12.9k/d). That world did not exist in R2, and I did not re-run history.

## Pre-registered R6-180 variants (proportional rule, Δ vs baseline at the same cap, K 0.0195; min t over the three K in brackets)

60 MW dry run (data):

| variant | Δ €/d | t | ex5 | blocks AO/NJ/FA |
|---|---|---|---|---|
| V1 flip \|Ŝ\|<6 | −954 | −1.34 | −398k | +/−/− |
| V2 flip \|Ŝ\|<13 | −2632 | −2.21 | −1026k | +/−/− |
| V3 cut \|Ŝ\|<13 | −392 | −0.59 | −296k | +/−/− |
| V5 Ŝ−0.029·nh | +595 | +0.43 | −249k | +/+/− |
| V6 Ŝ−0.0145·nh | +525 | +0.95 | −29k | +/+/− |

These match check.py's dry run.

At 180 MW:

| variant | ×1 (γ 0): data | ×2 (γ .31): PROXY | ×3 linear (γ .62): PROXY |
|---|---|---|---|
| V1 | −1.3k, t −1.11 | −0.8k, t −0.64 | −0.2k, t −0.17 |
| V2 | −6.5k, t −2.19 | −2.4k, t −0.80 | +1.7k, t 0.56 |
| V3 | +0.7k, t 0.44 | +2.7k, t 1.67 | +4.7k, t 2.87 |
| V4 half (= Q90) | +0.2k, t 0.10 | +7.1k, t 2.93 | +13.9k, t 5.85 |
| V5 (nh ×1) | +3.8k, t 1.06 (FA −) | +7.1k, t 2.05 | +10.5k, t 3.07 |
| V6 (nh ×1) | **+2.5k, t 1.68 (min t 1.43), blocks +/+/+** | +3.6k, t 2.41 | +4.6k, t 3.14 |
| V5 (nh ×3) | −11.2k, t −1.07 | +11.1k, t 1.08 | +33.3k, t 3.28 |
| V6 (nh ×3) | +1.1k, t 0.17 | +9.0k, t 1.45 | +16.9k, t 2.81 |

- **Caution:** in γ > 0 worlds, any variant that shrinks the Ŝ-aligned position gains **by construction**, because γ taxes exactly that position. **Those columns are model consequences, not evidence.**
- **Only the ×1 column is a data test.** In it, no variant meets the R2 rule (t ≥ 2 with the same sign in ≥ 3/4 blocks).
  - V6 at 180 is the closest: t 1.68, positive in all 3 blocks, ex5 +137k.
  - V2 at 180 is significantly harmful (t −2.19).
- **Variants tried:** 6 pre-registered, with V5/V6 each at two net_hat scalings (8 specs), plus a Qmax grid of 6 sizes × 2 rules. That is about 20 comparisons, so a Bonferroni-ish bar is t ≈ 2.9.
- **Tier:** no history re-run. Tier A/B cannot be assessed for V5/V6 (no crowd in history). History for size (C5) points the opposite way to the crowd worlds.

VERDICT: Qmax 60 at 180 MW cap: DEPLOY-CANDIDATE (needs user's yes; bot has no knob) | Qmax 90/120/180: NOTHING | flat-at-cap: NOTHING | V1: NOTHING | V2: NOTHING | V3: NOTHING | V4: NOTHING (≡ Q90; only wins in assumed-crowd worlds) | V5: NOTHING | V6: SHADOW
