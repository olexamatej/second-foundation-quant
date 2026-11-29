# round4_E4: what top teams do differently in EXECUTION

**Headline: NOTHING passes.** The strongest execution difference is real in the recent data: top teams hold about a quarter of our size on evening (16–23 UTC) buy hours, where we lose −3 to −6 €/MWh. It is not a stable edge, though. In the tuning window (2025-07..2026-04) our evening buys *earned* +4.0 €/MWh [REPLAY], so shrinking, skipping or repricing them loses in-sample: E4a/b/c are at t −0.8 / −1.0 / −0.2 at cap 60. The gain is holdout-only (evening buys −4.2 €/MWh there), and that is the "recent-window flip" pattern. Morning aggression (E4d) is null or negative. Sitting out whole days is not what top teams do: 0–9 % of days, about the same as us.

Scripts: `research/deep_audit/r4_E4/` (`teams.py` descriptive, `test.py` candidates). Scratch: `/tmp/r4_E4/`.
The HB14 harness files (`research/sf_r8_hf/{common,reclear}.py`, `sf_mayjun/cf.py`) are deleted in HEAD; I restored copies read-only into `r4_E4/lib/` from git (98dd966, 6d5dfea^).

## 1. Descriptive: top 5 vs us, latest 120 complete days (2026-06-13..2026-10-10, cap 60) [RELAY]
Source: `data/krejzac` (refreshed 02:39 UTC, 649 days, last complete day 2026-10-10). Top 5 by window PnL: Gaians 1154k, fritezovane opice 841k, Els 792k, Shift Happens 782k, Lož nemá nohy 761k. We: 551k, 11th.

| team | €/day | hit | sit-out days | corr with us | worst-5 mean | best-5 mean |
|---|---|---|---|---|---|---|
| Gaians | 9,617 | 0.58 | 0 % | 0.51 | −72k | +94k |
| fritezovane opice | 7,005 | 0.58 | 3 % | 0.39 | −73k | +87k |
| Els | 6,601 | 0.57 | 0 % | 0.65 | −94k | +89k |
| Shift Happens | 6,515 | 0.54 | 9 % | 0.34 | −78k | +91k |
| Lož nemá nohy | 6,341 | 0.55 | 2 % | 0.60 | −89k | +79k |
| **us** | 4,596 | 0.54 | 0 % | 1 | −80k | +76k |

- **Sitting out is not the difference.** Only Shift Happens skips days often (9 %). Hit rates are close (0.54–0.58), and tails are as fat as ours. The gap is about 2–5k €/day of mean.
- Per-team hourly positions are not published, and the order decoder does not resolve ladder teams at 60 MW (REPORT: Els, Lož and similar teams are ≈0 % "cap" days). So per-block exposure is estimated by regressing team day PnL on Σ sign(our net)·spread per (block × our side) [PROXY, R² 0.31–0.52 for the top 5 and 0.95 for us]. Coefficients above 60 MW are impossible at the 60 MW cap, so they show collinearity. **Read only signs and relative sizes.**

Our own book by block × side, from our hourly fills in krejzac [FILLS]:

| block UTC | side | hours | mean MW | €/day | €/MWh |
|---|---|---|---|---|---|
| 06-09 | buy | 200 | 53 | +682 | +7.7 |
| 06-09 | sell | 236 | 54 | +1,081 | +10.2 |
| 10-15 | buy | 223 | 50 | +1,788 | +19.2 |
| 10-15 | sell | 416 | 56 | +1,421 | +7.3 |
| **16-19** | **buy** | 196 | 52 | **−270** | **−3.2** |
| 16-19 | sell | 222 | 48 | +585 | +6.6 |
| **20-23** | **buy** | 163 | 53 | **−459** | **−6.4** |
| 20-23 | sell | 220 | 45 | +57 | +0.7 |
| 00-05 | both | 128 | 52 | +225 | ~4 |

Estimated effective MW in our direction on the same block × side [PROXY]:

| | Gaians | opice | Els | Shift | Lož | top-5 mean | us |
|---|---|---|---|---|---|---|---|
| 06-09 we buy | 156 | 98 | 153 | 125 | 104 | **127** | 60 |
| 16-19 we buy | 34 | 39 | 13 | 57 | −55 | **18** | 52 |
| 20-23 we buy | 31 | −49 | 1 | −4 | 76 | **11** | 61 |
| 16-19 we sell | 25 | 63 | 66 | −28 | 45 | 34 | 59 |
| 10-15 we buy | 22 | 51 | 35 | 48 | 33 | 38 | 52 |

**Strongest execution difference.** On evening buy hours (16–23 UTC, Ŝ > 0), where we lose −3 to −6 €/MWh, the top teams hold about a quarter of our size: about 15 MW against our 52–61 MW. The top-5 €/day attributed to 16–23 buys is about −80, against −840 for us. On morning-ramp buys (06–09) they load far more than we do.

The second difference cannot be cleanly isolated from day direction, because the coefficient is above the cap. It also matches HB14's known evening/midday anchor bias (`sf_r8_hf` README: DA − D̂ is −13 to −15 € in 16–23). The open question is whether that bias, which HB14 already corrects in the limit price, still leaves the evening buys negative.

## 2. PRE-REGISTRATION (written before any candidate PnL was computed)
Baseline (BASE): the live book with HB14 and QMAX 60. Each hour uses `rs.ladder(Ŝ, anchor_HB14, cap, 10, −500, 4000)`, WEAK_S 13, hours 06–23.
- anchor_HB14 = inferred live anchor d + (h14[hour] − g7). h14 and g7 are the causal 14-day per-hour and 7-day global means of DA − D̂ (`sf_r8_hf/common.py`), with D̂ from `runs/live/v2rd_dhat.jsonl`.
- The shift is applied only where |d − D̂ − g7| < 1 €. Hours where live already traded HB (|d − D̂ − h14| < 1) keep d. Other hours keep d.

Candidates (frozen; no others will be added):
- **E4a EVEBUY_HALF**: hours 16–23 UTC with Ŝ > 0 get every BASE tranche volume × 0.5. All else equals BASE.
- **E4b EVEBUY_OFF**: hours 16–23 UTC with Ŝ > 0 are not traded (skip-hour version).
- **E4c EVEBUY_PASSIVE**: hours 16–23 UTC with Ŝ > 0 get the BASE ladder with anchor − 10 €/MWh (limit-price version: buy the evening only cheaper).
- **E4d MORNBUY_AGG**: hours 06–09 UTC with Ŝ > 0 get the BASE ladder with anchor + 10 €/MWh (fill more of the morning buys that the top teams load on).

Test: re-clear on released curves with our orders stripped (`research/deep_audit/r3_OOS/out/hours_base.pkl`, 2025-07-31..2026-08-29, reused read-only), `bot._v2_backtest.clear_book`, realised' = real − K·(net_arm − net_act), K_self 0.0195 (0.0087 and 0.028 also shown), book cap 60 and 180. The reported numbers are paired daily Δ arm − BASE: HAC t, ex-top-5, share of days with Δ > 0, and sign per month. Tuning window 2025-07-31..2026-04-25; holdout 2026-04-26..2026-08-29. Pass rule from BRIEF_round4: IS t ≥ 2 AND holdout same sign with t ≥ 1.5 AND ex-top-5 > 0 in both windows.

**Snooping caveat (declared up front):** the descriptive window (06-13..10-10) overlaps the holdout on 06-13..08-29, 78 of 126 days. The **clean holdout** is 04-26..06-12, and it is reported separately. Any pass that relies on the overlap counts as weaker.

## 3. Results [REPLAY], `test.py` → `/tmp/r4_E4/test.txt`, 28 s
Harness: 6,240 hours on 352 days. The anchor kinds are 'shift', 3,896 h, where HB14 was applied; 'nodhat', 1,649 h, where v2rd_dhat.jsonl has no D̂ for early IS days so BASE = arm anchor without HB; 'other', 677 h, left as d; and 'live_hb', 18 h. So **IS BASE is only partly HB14**, mostly on days before v2rd_dhat logging. This does not change the candidate deltas much, because the arms touch only side/size/hour and share the anchor.

Paired daily Δ arm − BASE at K 0.0195, €/day (HAC t), ex-top-5 sum:

| arm | cap | IS 253 d | IS ex5 | HOLDOUT 99 d | HO ex5 | HO-clean 33 d | pass? |
|---|---|---|---|---|---|---|---|
| E4a EVEBUY_HALF | 60 | −281 (−0.80) | −152k | +391 (+0.90) | −30k | −157 (−0.26) | no |
| E4b EVEBUY_OFF | 60 | −693 (−0.98) | −335k | +672 (+0.77) | −70k | −461 (−0.38) | no |
| E4c EVEBUY_PASSIVE | 60 | −25 (−0.19) | −48k | +184 (+1.13) | −7k | +5 (+0.01) | no |
| E4d MORNBUY_AGG | 60 | +38 (+0.46) | −14k | −115 (−0.88) | −24k | −22 (−0.06) | no |
| E4a | 180 | +333 (+0.35) | −160k | +1,914 (+1.58) | −14k | +580 (+0.35) | no |
| E4b | 180 | −307 (−0.16) | −556k | +2,944 (+1.21) | −104k | +11 (0.00) | no |
| E4c | 180 | +316 (+0.88) | −44k | +746 (+1.72) | +2k | +538 (+0.50) | no (IS t < 2, IS ex5 < 0) |
| E4d | 180 | −174 (−0.74) | −99k | −350 (−0.95) | −68k | −382 (−0.36) | no |

Months (cap 60, K 0.0195). E4a/E4b IS: 3 of 10 months positive (25-10, 26-01, 26-02, 26-04), HO: 26-05/06/08 positive. E4c IS: 5 of 10. Share of days with Δ > 0 among changed days: 0.46–0.56. K 0.0087 and 0.028 give the same signs at cap 60.

Where it comes from (BASE at cap 60):

| | IS €/day | IS €/MWh | HO €/day | HO €/MWh |
|---|---|---|---|---|
| evening buy 16–23 | +693 | **+4.0** | −672 | **−4.2** |
| evening sell 16–23 | +167 | +0.8 | +738 | +3.6 |
| morning buy 06–09 | +342 | +2.6 | +29 | +0.3 |

Reading: the evening-buy weakness the top teams avoid started in about May 2026. It is a regime (solar-season evening DA overpricing, the same profile `sf_r8_hf` found and HB14 partly prices), not an execution rule that held over the season. Copying the top teams' small evening buys would have cost about 0.3–0.7k/day in IS. At cap 180, E4c (buy the evening 10 € cheaper) is the only arm positive in every window and in 4 of 5 HO months. It still misses IS t ≥ 2 and IS ex-top-5, so it is a monitor, not a deploy.

Caveats: the team exposure numbers are PROXY regressions on RELAY day PnL; they are not decoded hourly positions. The holdout overlaps the descriptive window, so the clean HO (33 d) is null for all arms. I did not use a fresh fetch_all.sh; hours_base ends on 2026-08-29.

VERDICTS: E4a EVEBUY_HALF NOTHING; E4b EVEBUY_OFF NOTHING; E4c EVEBUY_PASSIVE SHADOW (monitor evening-buy €/MWh live; recheck at 180 MW after ≥30 new days); E4d MORNBUY_AGG NOTHING.
