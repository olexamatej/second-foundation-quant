# Round 4 E2: crowd-aware limit anchor (execution, not direction)

Agent E2. Read-only: no edits under `bot/`, no service touched, no commits, no note-mcp, no API fetch of my own.
Scripts: `research/deep_audit/r4_E2/`. Scratch: `/tmp/r4_E2/`.

## Headline
**All 4 pre-registered crowd-aware anchor shifts fail. Verdict: NOTHING for all four.** (REPLAY, K_self 0.0195, baseline =
the live HB14 book re-cleared on released curves. Frame rebuilt to 2026-10-11, which is 302 days: tuning 161 d from 2025-11-10,
where D̂ coverage starts, to 2026-04-25, and holdout 141 d from 2026-04-26 to 2026-10-11.)
- Tuning window: every arm is slightly negative at both caps (Δ −22..−114 €/d, |t| ≤ 1.3, ex-top-5 < 0). No arm reaches
  t ≥ 2, so all four fail at the first gate.
- Holdout: every arm is +12..+41 €/d, t ≤ 0.72, ex-top-5 < 0. That is noise, and it has the opposite sign to tuning.
- Why it fails:
  1. **The predictable residual is not stable.** The tuning-window Ŝ slope of the HB14 residual (+0.054 pooled, +0.19 in
     16–23 with t 4.1) **reverses in the holdout**: pooled −0.139 (t −2.76), 16–23 ≈ −0.04 (t −0.5), 10–15 −0.22
     (t −3.25). This is descriptive and post hoc. Once D̂ + HB14 has done its work, what is left of the crowd's push in the
     anchor residual is regime noise, not a fixed k·Ŝ.
  2. **There is almost no fill headroom.** The baseline fill rate is already 0.85 at cap 60 and 0.92 at β 0.10 / 180. The
     shifts are small (A1 median |shift| 0.8 €/MWh; evening median 2.2, p90 5.3) next to the ladder offsets of 10/20 €.
     So the arms move fill rates by only +0.5..+1.6 pp. The extra fills are the marginal, crowd-taxed MWh, and they earn ≈ 0.
- HB14 already took the anchor-shape edge, which is the hour profile. Shifting the anchor by a function of Ŝ (the crowd
  direction) adds nothing on current data.

| arm | cap | tuning Δ €/d (HAC t) | ex5 | Δ>0 | months | holdout Δ €/d (HAC t) | ex5 | Δ>0 | months | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| A1 LIN k 0.054 | 60 | −22 (−0.41) | −15.1k | 0.23 | +--+-- | +19 (+0.41) | −3.9k | 0.27 | --+++-+ | FAIL |
| A2 EVE k 0.175 | 60 | −47 (−0.60) | −23.3k | 0.17 | ++---+ | +13 (+0.15) | −13.2k | 0.20 | ---++-+ | FAIL |
| A3 EVECLIP k 0.187 | 60 | −54 (−0.67) | −24.4k | 0.19 | ++---+ | +12 (+0.15) | −13.9k | 0.20 | ---++-+ | FAIL |
| A4 SGN c 1.33 | 60 | −41 (−0.44) | −25.4k | 0.29 | +-+--+ | +41 (+0.47) | −8.9k | 0.32 | ---++-+ | FAIL |
| A1 LIN | 180 β0.10 | −67 (−1.08) | −19.6k | 0.16 | +--+-+ | +24 (+0.66) | −3.2k | 0.19 | --+++++ | FAIL |
| A2 EVE | 180 β0.10 | −111 (−1.28) | −28.7k | 0.16 | -+---+ | +18 (+0.29) | −7.6k | 0.17 | --+++-+ | FAIL |
| A3 EVECLIP | 180 β0.10 | −114 (−1.31) | −29.3k | 0.16 | -+---+ | +15 (+0.25) | −8.0k | 0.18 | --++--+ | FAIL |
| A4 SGN | 180 β0.10 | −32 (−0.57) | −16.5k | 0.20 | +----+ | +37 (+0.72) | −5.0k | 0.28 | --+++++ | FAIL |

The baseline re-cleared PnL (REPLAY) is 5,280 / 3,985 €/d at cap 60 and 5,498 / 6,504 €/d at β 0.10 / 180, for tuning / holdout.
"Δ>0" is the share of all days; an arm leaves a day unchanged on 40–70 % of days. Months are calendar months in order.
By block (tuning, cap 60), A2's loss sits in 16–19 (−72 €/d), which is exactly the block with the strongest tuning-window
residual slope. Predicting where the crowded DA clears more accurately did not raise PnL even in-sample.

Caveats:
- The hours from 2026-09-10 on were traded live under HB14, so net_act comes from an HB14 book. The K correction
  handles this.
- 91 % of hours rebuild the logged book exactly (`out/check_rebuild.csv`). The rebuilt Ŝ is on the logged side in 98 %.
- The baseline sizing follows the brief (QMAX 60). The live book is now `…-b0.1-hb14` (SIZE_BETA 0.10, no QMAX), so the
  b180 rows are the ones that match live at the 180 MW cap.

Side observation (descriptive, post hoc, NOT pre-registered, not tested): in the holdout the HB14 residual is
+11.6 / +13.3 €/MWh higher on Saturday and Sunday than on Monday (t 3.2 / 3.0). In tuning it was null (|t| ≤ 1.2). A
weekend-specific h14, or a weekday-matched bias window, could be a separate round-5 pre-registration. Do not act on it
from this report.

## Step 1: residual diagnostic (tuning window only, written before any PnL)
`diag.py tune`. The residual is e = DA_ex_us − (D̂ + h14[hour]). DA_ex_us is the clear of the released curve minus our
logged orders (`hours_base.pkl`, r3_OOS frame), D̂ is the live `v2rd_dhat.jsonl`, and h14 is the causal 14-day
per-hour mean of DA − D̂ (the same rule as live HB14). Hours 06–23. The tuning window has 161 days / 2,852 hours
(2025-11-10..2026-04-25); D̂/DA coverage starts at 11-10. SEs are day-clustered. Grade: REPLAY (curves) for e.

| regressor | coef | t |
|---|---|---|
| Ŝ (pooled) | +0.054 €/MWh per € | +1.65 |
| \|Ŝ\| | −0.014 | −0.30 |
| sign(Ŝ) | +1.33 € | +1.99 |
| D-1 crowd net, same hour | +0.0014 per MW | +1.01 |
| D-1 crowd net, day mean | +0.0024 | +1.17 |
| Ŝ + D-1 crowd net | Ŝ +0.049 (t 1.42), crowd +0.0007 (t 0.49) | |
| weekday dummies | all \|t\| ≤ 1.2 | |
| **Ŝ, block 06–09** | +0.073 | +1.35 |
| **Ŝ, block 10–15** | −0.060 | −1.28 |
| **Ŝ, block 16–19** | **+0.203** | **+3.84** |
| **Ŝ, block 20–23** | **+0.178** | **+3.22** |
| Ŝ, 16–23 pooled | +0.186 | +4.12 |
| Ŝ, tuning halves H1 / H2 (pooled hours) | +0.069 (1.59) / +0.035 (0.64) | |

Reading:
- The pooled crowd push left over after D̂ + HB14 is small: about 5 % of Ŝ, not the ~0.3·Ŝ crowd tax. Most of the
  crowd's push is evidently already in D̂ (D̂ is fitted on DA that already contains the crowd).
- The D-1 crowd net and the weekday add nothing. |Ŝ| adds nothing.
- The one clear structure is in the evening. In 16–23 UTC the DA clears ~0.18–0.20 × Ŝ further in the Ŝ direction
  than the HB14 anchor. Midday (10–15) has the opposite sign, and it is not significant.
- Bucket means saturate: the |Ŝ| > 30 buckets sit at ≈ 0, not the largest values.
- Same picture with the actual DA (it includes our own push): pooled Ŝ +0.066 (t 2.03), 16–19 +0.217 (t 4.10).

## PRE-REGISTRATION (frozen before any PnL; fitted on the tuning window only, no-intercept fit on e)
The only change is to the limit anchor: anchor = D̂ + h14[hour] + shift. Side, size, ladder, WEAK_S 13, n 10 and
night-off 00–05 all stay as live. A positive shift moves both sides' limits toward the Ŝ direction, so the side we
trade gets more aggressive.

| id | shift (€/MWh) | params |
|---|---|---|
| **A1 LIN** | k·Ŝ, all hours | k = 0.054 |
| **A2 EVE** | k·Ŝ for hours 16–23, else 0 | k = 0.175 |
| **A3 EVECLIP** | k·clip(Ŝ, ±30) for hours 16–23, else 0 | k = 0.187 |
| **A4 SGN** | c·sign(Ŝ), all hours | c = 1.33 |

There are no crowd-net or weekday candidates, because the diagnostic is null on both.
Baseline: the live book with HB14 (anchor D̂ + h14), re-cleared, with REPLAY, K_self 0.0195, and
realised' = real − K·(net_arm − net_act). It is reported (a) at QMAX 60 (cap 60) and (b) at cap 180 with the live
β = 0.10 conviction sizing. Note that `bot/strategy.py` is now `…-b0.1-hb14`: SIZE_BETA 0.10, QMAX None. The brief
says QMAX 60, so (a) is the brief's baseline and (b) is what is live at 180. Both arms use the same sizing.
The pass rule is exactly the brief's: tuning t ≥ 2 AND holdout same sign with t ≥ 1.5 AND ex-top-5 > 0 in both. With 4
candidates, note whether a pass survives ×4 Bonferroni (t ≥ 2.5).

## Reproduce
`recompute.py 2026-10-11` → `build_net.py` → `prep.py` (copies of r3_OOS, output `r4_E2/out/`) → `diag.py tune` (and
`diag.py holdout r4_E2/out` post hoc) → `reclear.py` → `stats.py` (`/tmp/r4_E2/stats.txt`).

A1_LIN: NOTHING · A2_EVE: NOTHING · A3_EVECLIP: NOTHING · A4_SGN: NOTHING
