# reason_R1_opus — root cause of the 20→60 MW collapse, local optimum, 180 MW plan

Author: R1_opus (lens: ROOT CAUSE and LOCAL OPTIMUM). Written 2026-11-29 about 02:20 UTC. Read-only; no edits to bot/ or note-mcp.
Scripts: `/tmp/R1_opus/a1.py`–`a5.py`, run with `.venv/bin/python` from the repo root. Data: `data/krejzac/days/*.json` (all-team daily PnL plus hourly `spread_components_eur_mwh`) and `data/shat_full.parquet` (live s_final per hour, 2025-01-01..2026-02, 413 days).
Phases follow C10: 20 MW = rounds 1–211 (sim 2025-01-01..07-30); 60 MW = rounds 212+.

## TL;DR

1. **Ŝ did not decay.** Its slope on the *fundamentals* part of the spread is 0.72 at 20 MW and 0.76 at 60 MW. At day level it is 0.71 (t 5.3) and 0.69 (t 4.1). What collapsed is the non-fundamental **residual** component of the spread. That component now loads against Ŝ: slope −0.13 at 20 MW and −0.63 at 60 MW (within-day t −24.6). The net slope of spread on Ŝ fell 0.59 → 0.14.
2. **In EUR:** at 60 MW our fundamentals-part PnL is **+4.58M** and our residual-part PnL is **−3.93M**, netting to +0.65M. At 20 MW the split was +1.09M / −0.19M. We still forecast the physics very well. Someone else's orders move the price against that forecast.
3. **The collapse hit the whole field in the same season, not just us.** Median team oracle capture was 15.1% in Jan–Jun 2025 (20 MW) and 3.1% in Jan–Jun 2026 (60 MW). We went 23.1% → 3.1%. The leaders also fell (Els 23→7, Gaians 19→5, fritezovane 17→8). This is an aggregate public-signal crowd tax, not something specific to our model.
4. **Ranked causes:**
   1. Crowd/aggregate price impact against public consensus: about 80% of the drop.
   2. Our sizing rule assumes Ŝ is calibrated (slope 1) when the true net slope is about 0.1–0.15. It sizes full on weak signals. This is the amplifier and the first wrong decision we control.
   3. Own size impact: about 0.3M of the 3.9M residual drag.
   4. Regime/calendar: small.
   5. Overlays/churn: small.
   6. Model decay: rejected.
   7. Pure noise: rejected for the break, but it dominates the overlay A/B results.
5. **The residual tax saturates with |Ŝ|.** It is −21 EUR/MWh at |Ŝ|>30 against a fundamentals edge of +31. That is the signature of a *capped* crowd. At 180 MW the cap rises 3×, so the tax at high |Ŝ| can rise up to 3× and flip even our best hours negative. **Never run the current sizing at full 180 MW.**
6. **Qmax decision:** with no code change, use **Qmax 60**. The better option needs the user's yes: cap 180 with conviction sizing `q = min(180, β·|Ŝ|/(2K))`, β ≈ 0.15. Under the own-impact-only proxy it gives +5.7k/day (t 1.65) against the live-like 3.2k (t 1.31), positive in both halves. It needs a hard kill trigger from live residual monitoring (section 5b).

---

## 1. State and root cause

### 1.1 Where we are
- Rank 8 overall: 1.55M against Els 2.67M (C7). At 60 MW we are 13th of 21 on per-day mean, 2.0k against a field median of 3.0k (C10). The last 30 days were −3.9k/day, rank 19.
- PnL ≈ net direction × spread: the correlation is 0.92 (C7). Direction is a coin flip at 60 MW: day hit vs spread sign is 0.50. **Against the fundamentals sign, the same Ŝ hits 0.59** (`a3.py`). The direction call against the physics is still right; the direction call against the *price* is not.

### 1.2 The decisive decomposition (`a2.py`, `a3.py`)
The dashboard splits every hourly spread into wind/solar/load/thermal/residual. "fund" below is the sum of the first four.

| | 20 MW | 60 MW |
|---|---|---|
| sd spread (EUR/MWh) | 56.6 | 57.0 (market not harder) |
| sd residual | 14.8 | **21.5** |
| slope fund ~ Ŝ | 0.72 | 0.76 (**model intact**) |
| slope residual ~ Ŝ | −0.13 | **−0.63** |
| slope spread ~ Ŝ | 0.59 | 0.14 |
| day hit vs sign(fund) | 0.68 | 0.59 |
| day hit vs sign(spread) | 0.64 | 0.50 |
| our PnL, fund part | +1,089k | +4,577k |
| our PnL, residual part | −188k | **−3,929k** |

By month, b_res_S was −0.02…−0.18 for Jan–Jun 2025. It was −0.20 in the first half of July and −0.30 in the second half (still 20 MW), −0.57 in Aug, then −0.56…−0.82 every month to Feb 2026. **The break begins in July at 20 MW and steps up at the cap change.** This explains the open question "what changed in July 2025?" (C2 §4b, C3 §3.3): the crowd converged on the same public signal during the 20 MW phase, and the cap step tripled its footprint.

**Why this resolves the CR vs BR contradiction (C2 §4a):** CR regresses spread on Ŝ and the decoded crowd net. The two regressors are nearly collinear, so CR cannot separate them. The dashboard decomposition can. It measures Ŝ's loading on fund and on residual *separately*, and only the residual loading moved. The size is consistent with BR's number: crowd net ≈ 18.7 MW per EUR of Ŝ × K 0.029 ≈ −0.54 per EUR of Ŝ, against −0.63 measured. **I side with BR.** The crowd tax is real and takes about 80% of the fundamentals edge at 60 MW, more than BR's 55%.

**Saturation (`a5.py`, 60 MW, per hour, E[sign(Ŝ)·x]):**

| \|Ŝ\| | fund | residual | net spread | n |
|---|---|---|---|---|
| 0–5 | +1.85 | −1.73 | +0.12 | 940 |
| 5–15 | +7.05 | −8.44 | **−1.39** | 1739 |
| 15–30 | +17.55 | −16.59 | +0.96 | 1537 |
| >30 | +31.32 | −21.31 | **+10.00** | 632 |

The tax grows with |Ŝ| and flattens above about 30. The fundamentals edge does not flatten. A crowd whose positions hit the 60 MW cap behaves exactly like this: −21 EUR/MWh ÷ 0.029 ≈ 730 MW ≈ 12 teams at full cap. **At 180 MW the same crowd at full cap would levy up to about −60 EUR/MWh**, above the +31 fundamentals edge in our best bucket.

### 1.3 Ranking the explanations

| # | explanation | verdict | share of the 20→60 drop | key evidence |
|---|---|---|---|---|
| 1 | **Crowd trading the same public signal (aggregate impact)** | **Primary** | about 80% | b_res_S −0.13 → −0.63 (t −24.6 within day) while b_fund_S is unchanged. The field-wide same-season capture collapse (median 15.1 → 3.1%) has the same timing. Saturation matches a capped crowd. |
| 2 | **Our sizing assumes a calibrated Ŝ** | **Amplifier (and the thing we control)** | – | q = min(cap, \|Ŝ\|/(2K)) is full at \|Ŝ\| ≥ 2.3 because it treats Ŝ as an unbiased spread forecast. The true net slope is 0.14 hourly and 0.07 daily, so we put full size on 5–15 EUR hours that net −1.4 EUR/MWh. C7: \|ŝ\|<3 lost 77k and \|ŝ\| 10–15 earned 0.28 EUR/MWh. |
| 3 | Own size impact | Real, small at 60 | about 0.3M of 3.9M | Within-day residual ~ our_net = **−0.0197 per MW (t −2.4)**, exactly K_REAL 0.0195. × our 322k MWh × mean ~45 MW ≈ −0.3M. It becomes dominant at full 180. |
| 4 | Regime change / sim calendar | Minor | ≤10% | Same-season comparison (H1-25 vs H1-26) shows the same collapse. Spread sd is flat (56.6 vs 57.0). Oracle EUR/day scales 2.83× for a 3× cap, so opportunity scaled. Month-to-month swings are large (Mar-26 capture 12.7% and rank 2), so regime drives *which months* are bad, not the level shift. |
| 5 | Bad overlays and churn | Minor | ±0.1–0.2M | Labels are confounded with sim periods. C3/live60_diag: "base model drop, not overlays". The fund slope is intact under every overlay. Churn cost is attention, not PnL. |
| 6 | Model decay | **Rejected** | 0 | b_fund_S 0.72 → 0.76; day-level 0.71 → 0.69. |
| 7 | Pure noise | Rejected for the break | – | t −24.6 for the residual loading. But noise *does* dominate every overlay A/B result (section 4). |

**Is the crowd specifically trading *our* signal? Not distinctively.** Across the 20 other teams, the drop in capture correlates with their corr-to-us at 20 MW only in absolute terms (−0.56). In ratio terms the correlation is −0.16, and teams with low correlation to us lost about as much relatively (9.6 → 0.9%, against 17.8 → 3.0% for high-correlation teams) (`a1.py`). The tax hits *anyone trading the public fundamentals direction*. We lose more than the leaders (87% against 70–75% of capture) because we put full size on every hour, including the weak-|Ŝ| hours where the tax exceeds the edge (C2 RE5: weak-|Ŝ| days −10.7k vs leaders +3.3k). The leaders' implied size is 0.5–0.6 of cap (C7 §5).

## 2. Is Ŝ + overlays a local optimum?

**Yes.** The programme keeps improving E[fund | public data], which is the half of the payoff we already win (+4.6M). The PnL is set by the other half, the crowd residual (−3.9M), and no overlay touches it. Each overlay shifts the net slope of 0.14 by a few hundredths, inside the noise. That explains the 78 KILLs: we are hill-climbing a term that is no longer the binding one.

Fundamentally different approaches, ordered by how much I believe in them:
1. **Predict the target that pays: fund + crowd impact.** Size and sign on *net* expected spread = b_fund·Ŝ + E[residual | Ŝ, crowd state]. The simplest version is a recalibration: replace Ŝ with β·Ŝ, where β is the live net slope fitted on a rolling window, plus a |Ŝ|-bucket shape. Crowd state is observable: the crowd's hourly shape is stable (split-half 0.88–0.97, C3 SF3), and the D−1 curves decode their net. **We already compute and receive the residual component every settled day and do not use it.**
2. **Conviction sizing instead of binary sizing.** It follows from (1). Section 5 has the proxy.
3. **The second-order (contrarian) book at 180 MW.** If the capped-crowd mechanism holds, then at 180 MW E[sign(Ŝ)·spread] may turn *negative* in mid-|Ŝ| hours, and even at high |Ŝ|. The profitable side is then *against* consensus, sized small. It cannot be history-tested (history has no crowd). It can only be detected live from the first 180 MW days using the residual monitor. Pre-register the switch rule now (5b).
4. **Two-sided DA-band book (market making around D̂).** This is unused (C8 lever 8) and untested. It earns from the crowd *pushing DA* through our resting limits rather than from direction. Mechanically, a crowd that buys at full size lifts DA, so a resting sell above D̂ fills against them. This is the natural way to monetise a crowd that moves DA. It is speculative and needs a re-clear on decoded curves before any live use.
5. **Objective framing.** We are 1.1M behind #1 and about 0.26M behind #5 (C7). The 180 MW phase is 75–80% of remaining score. Maximising expected total PnL is the stated score, and it argues for the EV-best sizing above, not for a variance-maximising "catch-up" bet.

## 3. Blind spots

- **`spread_components_eur_mwh` is our best diagnostic and we never used it.** It gives a per-hour attribution of skill (fund part) against tax (residual part). It is far less noisy than PnL and available live with a one-day lag.
- **The sizing formula is the one piece of the bot nobody re-derived after 60 MW.** K_REAL sizing is only correct if Ŝ is unbiased. Four "sizing" KILLs (R6-UN etc.) tested *uncertainty* sizing, not slope calibration.
- **The crowd is capped, so its tax scales with the cap.** Every 180 MW crowd estimate (crowd180 "1.2×, not 3×"; sf_r5_nh) measured flow sizes, not the effect saturation curve. The saturation table in §1.2 is the one that matters for 180.
- **Night block:** the decomposition gives *independent* support for night-off. At 60 MW the net slope in 00–05 UTC is **−0.15**, the only negative block (b_res −0.76). 19–23 UTC is next worst (net 0.11, b_res −0.71) (`a5.py`). This is more robust evidence than the PnL windows the night decision rested on.
- **The leaders are not immune.** Their capture fell 70–75%. They lose less, which is consistent with partial sizing (implied 0.5–0.6 of cap) and with more mixed intraday positioning. We cannot see their hourly books; the D−1 curves could show them (orders_decode).
- **Unused levers (C8):** two-sided books, skipping weak hours deliberately, unequal tranche volumes. A conviction-weighted ladder is a cheap form of the third.

## 4. Evaluation errors

1. **Wrong target in history tests.** History (2023–24) has no crowd, so a history backtest measures only the fund half of the payoff. A history "PASS" is close to uninformative about live PnL at 60 MW, and requiring history agreement (Tier A, and B via z) mechanically rejects any crowd fix (as C1 notes). Use the fund/residual split instead. Test model changes on the *fund-part* PnL, which history does measure, and crowd/sizing changes on live *net* outcomes only.
2. **PnL as the test statistic is too noisy.** Day std is 34k against a mean of 2k, so the top 5 days are 65% of the phase. About 110 tests at |t|≈1–2 produce several false passes by chance. With 300 days, a +500 EUR/day effect has t ≈ 0.3. Per-hour slope regressions (b_fund, b_res, net) have t of 4–25 on the same data. **Evaluate by slopes and attribution, not by PnL deltas.**
3. **Unit of out-of-sample testing.** Days are autocorrelated (direction persists about 1.6 days, level about 10 days, C2 RE2), so naive day t-stats overstate. Use block-by-month or two-half splits (as in `a4.py`) and require both halves to have the same sign.
4. **Strategy-label segments are sim-calendar segments.** No label comparison is paired, and regime (Mar-26 good, Feb-26 bad) dominates them. Paired re-clear on the same days is the only valid comparison.
5. **Proxy vs re-clear:** re-clear holds the crowd fixed. That is fine at 60 MW and wrong at 180 MW, where the crowd's own size changes. No engine models the crowd's response. My `a4.py` proxy has the same limitation.
6. **Harness bug:** `market_eval.py:182` drops D−1 on 162/165 days (C3). Any v2r-stage replay through `live_market` silently tested plain v2.
7. **Multiple testing with selection on the same windows:** about 80 variants were tuned on history, then "sign-checked" on it.

## 5. Recommendations

### 5a. Next hour, before 03:00 UTC (180 MW switch)

**Position: do NOT run the current sizing uncapped at 180. Default to Qmax 60. Prefer conviction sizing (β = 0.15, cap 180) if the user approves a code change.**

EV reasoning, own-impact-only proxy (`a4.py`). The counterfactual spread is spread + K·our_actual − K·q_new·sign(Ŝ), with K = 0.0195 and the crowd held at its 60 MW behaviour. It uses the 202 60 MW days with s_final, night-off applied.

| variant | mean EUR/day | t | mean MW | H1 / H2 mean |
|---|---|---|---|---|
| live-like (cap 60, β = 1) | 3,165 | 1.31 | 57 | 3.1k / 3.2k |
| full 180, β = 1 | 3,325 | **0.48** | 156 | 4.0k / 2.7k |
| cap 180, β = 0.15 | **5,749** | **1.65** | 62 | 6.8k / 4.7k |
| cap 60, β = 0.15 | 3,188 | 1.57 | 42 | 3.7k / 2.6k |
| cap 180, β = 0.08 | 3,855 | 1.98 | 34 | – |

- **Full 180 at β = 1:** the same mean as 60 with about 3× the variance, *before* the crowd scales. If the crowd also triples (the saturation argument in §1.2), the residual tax at high |Ŝ| could reach about −60 against +31 fund, and the book loses about in proportion to size. EV ≤ Qmax 60 with a much fatter left tail. **Reject.**
- **Qmax 60:** keeps the measured 60 MW behaviour. The crowd tax still rises because the crowd itself goes to 180, but our exposure does not triple. It is the safe default with no code change (prepared diff `research/sf180_search/qmax60.diff`).
- **β = 0.15 with cap 180:** the size is ~38 MW at |Ŝ|=10, 60 MW at |Ŝ|≈16 and 180 MW at |Ŝ|≥47. Mean size equals the current one (62 MW), so variance is similar. Capacity moves from weak hours (net negative) to strong hours (net +10 EUR/MWh). β comes from the measured net slope (0.14 hourly, 0.07 daily); it was not grid-tuned on PnL. It is still estimated on the same data, so confidence is medium. **It needs the user's explicit yes (order-writing change).** It also needs the kill trigger in 5b, because its high-|Ŝ| hours are exactly where a 3× crowd would hurt most.
- **Expected impact:** Qmax 60 instead of full 180 avoids a left tail of order −50k/day if the crowd tax scales (sf_r5_nh scenario), at roughly zero EV cost. β-sizing adds about +2.5k/day under the fixed-crowd assumption (≈ +1.2M over 480 rounds), with confidence low-to-medium.
- **Quick validation (≤15 min):** re-run `/tmp/R1_opus/a4.py`. Then run the R6-180 kit (`research/sf_r6_180/check.py --cap 180`) with a β variant added. It uses the decoded books, not s_final, and covers 03–06/2026 too. Accept only if both halves are positive and the result beats Qmax 60.

### 5b. The 180 MW phase (03:00–07:00 UTC, about 480 rounds)

**Monitor each settled day.** Rolling 10 and 20 days, from the dashboard `spread_components_eur_mwh` (a2/a5 logic):
- b_fund_S: skill. Alert if < 0.4.
- b_res_S: crowd tax. At 60 MW the baseline is −0.63.
- Net slope spread ~ Ŝ (baseline 0.14) and E[sign(Ŝ)·spread] in the |Ŝ|>30 bucket (baseline +10).
- Our residual-part PnL as a share of our fund-part PnL. The baseline is −86%.

**Pre-registered triggers.** Decide them now and do not revisit after a bad day.
- **T1 (de-risk):** if, after ≥10 days at 180, the rolling net slope is < 0 *and* the |Ŝ|>30 bucket mean is < 0, cut to cap 20 / β ÷ 3. The crowd has overwhelmed the fundamentals edge.
- **T2 (contrarian probe):** if T1 holds for 20 days with b_res_S < −1.0 (t < −3), the profitable side is against consensus. Pre-register a small fade book (cap 20, sign = −sign(Ŝ) for |Ŝ|>15) and evaluate it on the residual-part attribution. This needs the user's OK.
- **T3 (scale up):** if the net slope at 180 is ≥ 0.25 for 15 days (the crowd did not scale), raise β toward 0.3.
- Do not act on fewer than 10 days, and do not act on PnL alone. Use the slopes: at about 30 rounds per hour, 10 days is 20 minutes of wall time.

### 5c. Process

1. **One lens for evaluation:** PnL attribution into fund part and residual part per hour, plus the three slopes. It replaces PnL-delta t-tests for every live comparison. Expected impact: far fewer false KILLs and PASSes. Confidence: high.
2. **Freeze the book between pre-registered trigger checks.** No more than 1 change per 10 settled days. The 6 hot-swaps in an hour each had t < 1 evidence.
3. **Separate model work from crowd work.** Model changes are judged on fund-part PnL, where history is valid. Crowd and sizing changes are judged on live net outcomes, where history is invalid by construction. Rewrite the tier rules so that crowd fixes need live block-split agreement, not history agreement.
4. **Budget research on the binding term.** Spend the next research hour on predicting the residual (crowd state from D−1 curves, hour-block tax), not on more fundamentals overlays.

## 6. What we got right (keep)

- **The fundamentals model is excellent and still works:** b_fund 0.76, +4.6M of gross fundamentals PnL at 60 MW. It made us #1 at 20 MW (t 4.9). Don't retrain it in a panic.
- **K_REAL = 0.0195** was confirmed independently: the within-day own-impact slope is −0.0197.
- **Night-off (00–05 UTC)** is backed by the decomposition (net slope −0.15, the only negative block), not just by PnL windows.
- **The noisy D̂ as a fill filter** (C3 SF2b): keep it.
- **High-|Ŝ| conviction pays** (>40: 22 EUR/MWh, C7). β-sizing simply leans into what already works.
- **The infrastructure:** the all-team dashboard mirror, the hourly logs and the R6-180 kit made this audit possible in 30 minutes.

## Caveats

- The dashboard's "residual" definition is not documented. It could absorb sim noise that correlates with Ŝ. Against that, it was nearly orthogonal to Ŝ for 6 months at 20 MW, and the break tracks crowd growth and the cap step.
- s_final covers only to Feb 2026 (202 of 331 days at 60 MW). The β proxy holds the crowd fixed and is not a re-clear on curves.
- The regime-vs-crowd separation rests on the same-season comparison (H1-25 vs H1-26), and those years differ. No zero-team decomposition is available for 2023–24 to give the sim's own b_res_S baseline. That would be the next check if someone has the history decomposition.
