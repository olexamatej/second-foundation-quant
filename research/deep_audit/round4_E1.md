# Round 4 · E1: ladder geometry on top of HB14

**Headline:** The ladder geometry on top of HB14 has **no exploitable slack**. On the tuning window, OFF 20 / FRAC 0.5 / spacing 1 sit at the
fill-vs-€ frontier, and no single knob reaches |t| ≥ 1.6. The only structure in the block×side map is that **HB14 under-corrects the anchor**.
**C1** (HB14 shift ×1.5) passes in-sample: +946 €/d, HAC t 2.95, ex5 +62k, months 5/5 at cap 60. It **fails the holdout** at cap 60:
+221 €/d, t 0.51, ex5 −39k, months 4/7. C2, C3 and C4 also fail. **No live change.** All numbers are REPLAY. B0 equals the logged live orders on 414/414 HB14-live hours.

Scripts: `research/deep_audit/r4_E1/{build.py, geo.py, frontier.py, evaluate.py}`. HB14 reference code was recovered from git
(`98dd966`) into `r4_E1/ref/`. Scratch is in `/tmp/r4_E1/`. Nothing was touched under `bot/`, and nothing was committed.

## Frame (REPLAY)
- One row per live hour 06–23 UTC. Base curve = released curve minus our logged orders. Realised price comes from the rd files.
- **2025-07-31..2026-06-28:** `r3_OOS/out/hours_base.pkl`, used read-only. It holds the rebuilt Ŝ and an anchor inferred from the logged passive half (= D̂ + g7).
- **2026-06-29..2026-10-11:** logged Ŝ and anchor from `runs/live/shat_final.jsonl`. The base curve has all logged orders stripped, so it also works on the β days 10-03..10-11.
  - On logged days before HB14, the logged anchor equals D̂ + g7 (median |err| 0.000; 96.8 % within 1 €).
- **HB14 baseline:** anchor + (h14 − g7), with h14 the per-UTC-hour 14-day mean of DA − D̂ and the same causality as `sf_r8_hf/common.biases`. HB14-live days (≥ 09-10) already carry the shift.
- `runs/live/v2rd_dhat.jsonl` has **no D̂ before Nov 2025**. HB14 cannot be rebuilt for Aug–Nov 2025, so the **tuning window starts 2025-12-01** (140 days, 2,478 h) instead of 07-31.
- **Holdout:** 2026-04-26..2026-10-11, the newest data with curves and logs. The brief's live-forecast limit (08-31) does not bind, because the log days use logged Ŝ.
- PnL = net·(real − 0.0195·(net − net_act) − p_clear). Re-clear uses `bot._v2_backtest.clear_book`.
- `geo.geo_book` with default parameters is identical to `bot.strategy_v2rs.ladder` (2,000 random (Ŝ, d), exact match).

## Stage 1 · frontier (TUNING WINDOW ONLY, cap 60, REPLAY)
HB14 BASE by block × side: fill rate / €/MWh filled / €/day

| block | buy fr | buy €/MWh | buy €/d | sell fr | sell €/MWh | sell €/d |
|---|---|---|---|---|---|---|
| 06-09 | 0.88 | 0.1 | +16 | 0.81 | 11.0 | +685 |
| 10-15 | 0.83 | 13.5 | +2158 | 0.88 | 11.9 | +1579 |
| 16-19 | 0.80 | 3.2 | +266 | 0.85 | −1.1 | −115 |
| 20-23 | 0.76 | −3.7 | −206 | 0.86 | 2.6 | +343 |

HB14 already brought every block×side to 0.76–0.88 fill. That is no longer the 0.56/0.96 split of the H13 era.

One knob at a time, total Δ€/day vs BASE (paired daily t):
- **aggressive OFF** (|Ŝ| ≥ 13 only):
  - 0: +64 (0.43)
  - 10: +8 (0.11)
  - 30: −105 (−1.57)
  - 40: −137 (−1.20)
  - **The old OFF 20 optimum has not moved materially.**
- **WEAK_OFF:**
  - 0: −265 (−1.29)
  - 20: +227 (1.36). This would undo H13's 10, so per `sf-no-recent-window-flips` it is **not** a candidate.
- **FRAC (aggressive share):**
  - 0.3: −95 (−0.81)
  - 0.7: +71 (0.66)
  - 1.0: +106 (0.42)
- **Passive offset:**
  - −10: −166
  - +5: +151 (0.86)
  - +10: +147 (0.60)
- **Spacing ×0.5 / ×1.5:** +1 / +29 (0.94). Flat; spacing does not matter.
- **Whole book shifted ±5/±10:**
  - +5: +172 (0.85)
  - +10: +270 (0.91)
  - −5: −89
  - −10: −434

**Fill-vs-€ frontier:** across all knobs, Δfill and Δ€ are nearly collinear (more aggression → more fill → slightly more €). No cell has a kink. The block×side split is the informative part. Whole-book shift Δ€/day by block × side:

| shift | 06-09B | 06-09S | 10-15B | 10-15S | 16-19B | 16-19S | 20-23B | 20-23S |
|---|---|---|---|---|---|---|---|---|
| −10 (passive) | **+163** | −138 | −173 | −188 | **+71** | −66 | −5 | −98 |
| +10 (aggr.) | −96 | **+116** | **+194** | −113 | −144 | **+84** | +47 | **+182** |

**Reading:**
- In 06-09, 16-19 and 20-23, sells want lower limits and buys want lower limits too. Both sides ask for a lower anchor.
- In 10-15, buys want higher limits and sells want higher limits. Both sides ask for a higher anchor.
- That is exactly the direction of the HB14 profile (midday DA − D̂ > 0, shoulders < 0). **HB14 under-corrects:** the 14-day hourly mean is shrunk relative to the profile the market pays.
- The geometry knobs proper (OFF, spacing) are flat. The passive share and passive offset show a small, uniform "more fill" gain.

## PRE-REGISTRATION (frozen 2026-11-29 before any candidate PnL beyond the one-knob grid above; holdout not yet computed)
Baseline B0 = live HB14 book (OFF 20, WEAK 13/10, FRAC 0.5, off_p 0, spacing 1). Evaluated at book cap 60 and at 180.

| id | candidate | frozen parameters |
|---|---|---|
| **C1** | HB14 amplified | anchor = D̂ + g7 + **1.5**·(h14 − g7); geometry unchanged |
| **C2** | passive half nudged | passive tranches **+5 €** more aggressive (off_p = 5); rest unchanged |
| **C3** | passive share 0.3 | **FRAC 0.7** (7 aggressive tranches with 70 % of q, 3 passive with 30 %) |
| **C4** | C1 + C2 | λ 1.5 and off_p 5 |

Pass rule (brief):
- in-sample (tuning window) t ≥ 2;
- holdout same sign with t ≥ 1.5;
- ex-top-5 > 0 in both windows.

HAC = Newey–West, lag ⌊4(n/100)^{2/9}⌋.

Caveats noted before the results:
- C1 is an anchor change, not geometry proper. The frontier pointed there, so it is included; it overlaps the HB14 owner's area.
- C2 and C3 have in-sample t < 1 on the grid already, so they are expected to fail the in-sample bar. They are registered because the brief asks for the passive-share and spacing directions.

## RESULTS (REPLAY, K_self 0.0195; B0 = live HB14 book; parity: B0 == logged orders on 414/414 HB14-live q60 hours)

Tuning: 140 days, 2025-12-01..04-25. Holdout: 141 days, 2026-04-26..10-11 (23 of them are HB14-live days, where B0 is exactly the live book).

### Cap 60 (QMAX 60, live)
| id | TUNE Δ €/d | t | ex-top-5 | Δ>0 | months | HOLDOUT Δ €/d | t | ex-top-5 | Δ>0 | months (04..10) | rule |
|---|---|---|---|---|---|---|---|---|---|---|---|
| C1 λ1.5 | **+946** | **2.95** | +61.6k | 0.49 | +++++ | +221 | 0.51 | −39.2k | 0.49 | ++--+-+ | FAIL (holdout t, ex5) |
| C2 off_p 5 | +151 | 0.86 | −14.7k | 0.39 | +++++ | −163 | −0.83 | −49.3k | 0.35 | ---++-- | FAIL |
| C3 FRAC .7 | +71 | 0.66 | −11.6k | 0.47 | ++-++ | −150 | −1.06 | −46.0k | 0.36 | +--++-- | FAIL |
| C4 C1+C2 | +967 | 2.84 | +63.8k | 0.50 | +++++ | +146 | 0.36 | −46.7k | 0.45 | ++--+-- | FAIL |
B0: 4,727 €/d in tuning, 4,419 €/d in holdout.

### Cap 180 (no QMAX)
| id | TUNE Δ €/d | t | ex-top-5 | months | HOLDOUT Δ €/d | t | ex-top-5 | months | rule |
|---|---|---|---|---|---|---|---|---|---|
| C1 | +2019 | 2.35 | +109.9k | +++++ | +610 | 0.47 | −114.9k | ++--+-+ | FAIL |
| C2 | −439 | −0.85 | −156.4k | -+--- | −608 | −1.34 | −157.5k | ---++-+ | FAIL |
| C3 | −356 | −1.12 | −102.6k | -+-+- | −688 | −1.81 | −158.7k | +--++-- | FAIL |
| C4 | +1862 | 1.93 | +88.7k | -++++ | −225 | −0.18 | −216.4k | ++----+ | FAIL |
B0: 6,930 €/d in tuning, 6,496 €/d in holdout.

### Why C1 does not carry over
Cap 60, Δ€/day by block × side:

| window | 06-09B | 06-09S | 10-15B | 10-15S | 16-19B | 16-19S | 20-23B | 20-23S |
|---|---|---|---|---|---|---|---|---|
| tuning | +16 | +55 | +118 | +104 | +101 | +205 | +99 | +248 |
| holdout | +40 | −18 | **−177** | **+235** | +48 | −29 | +137 | −17 |

- In tuning (winter/spring), all 8 cells gain, which fits a stable profile that the 14-day mean shrinks.
- In the holdout (summer/autumn), the 10-15 gain moves wholly onto sells and buys lose. Raising the midday anchor further over-corrects once the midday premium is already fully in h14.
- HB14's own README flags the profile as seasonal. Amplifying it is a seasonal bet, not a stable gain.

### Answer to the brief's question
Has the OFF/FRAC optimum moved under HB14? **No.**
- After HB14, fill rates are 0.76–0.88 in every block × side. The aggressive offset (0..40) and spacing (×0.5..×1.5) are flat or worse.
- More passive share (FRAC 0.3) is worse. More aggressive share (FRAC 0.7) and a passive +5 € nudge give small in-sample gains (t < 1) that reverse in the holdout.
- The H13 WEAK_OFF 20 point (+227, t 1.36 in tuning) was not registered, because it reverses a deployed knob.

### Grading
- All PnL is REPLAY: live-curve re-clear, own impact 0.0195, realised from rd.
- Fill rates are REPLAY.
- Parity with live orders is FILLS-anchored (logged orders).
- No PROXY or RELAY numbers are used in any verdict.

### Limits
- HB14 cannot be rebuilt before 2025-12 (no logged D̂), so the tuning window is 140 days, not 269.
- Old-frame hours use the rebuilt Ŝ (r3_OOS, about 90 % exact). Log days 06-29..10-11 use the logged Ŝ (exact).
- The β days 10-03..10-11 are re-cleared as if Q60/HB14 had traded (all logged orders stripped).

**Verdicts:** C1 NOTHING · C2 NOTHING · C3 NOTHING · C4 NOTHING
