# sf_r6_th: scale up the thermal_merit (NUC) increment of Ŝ?

Research only. Nothing deployed, no orders, no sf-* service touched, no API calls.

Question: Ŝ_new = Ŝ_live + (γ − 1)·thermal, γ ∈ {1.25, 1.5, 2.0}, where `thermal` is the
`bot/thermal_merit.spread_adjustment` increment (scale 1 live).

## PRE-REGISTRATION (written before any result was computed)

**Data.** `research/sf_r5_nh/out/shat_full.parquet` column `thermal` is the *increment*
(`recompute.py`: `s_final = s_v2r + drift + thermal`). Live re-clear uses `sf_r5_nh/out/hours_base.pkl`
(base curve = released curve minus our logged orders, anchor d̂, realised, our actual net), 07-31..04-25,
hours 06–23 UTC. Book = H13 ladder (`strategy_v2rs.ladder`, WEAK_S 13, WEAK_OFF 10), cleared with
`bot._v2_backtest.clear_book`. Realised' = realised − K·(net_alt − net_act), K ∈ {0.0087, 0.02, 0.028}.
Baseline = same engine on Ŝ_live (γ = 1). Δ = candidate − baseline, per day.

**History sign check.** 2023-07..2024-12 on `runs/research/sizing/rec_*.parquet` Ŝ (pre-thermal) with the
archive thermal increment `fitted_slope(cutoff) · archive_nuc_series()`, cutoff = first gate of each month
(monthly walk-forward to save time; stated as a deviation from per-day). Base = Ŝ + thermal, candidate = Ŝ + γ·thermal,
H13 ladder, `clear_book` on archive DA curves, k_real 0.0195 (bt.py engine). Sign check only.

**Decision rule (result → action), primary γ = 1.5, γ 1.25/2.0 as dose-response:**
1. **Tier B PASS** if: live Δ and history Δ have the same sign (> 0), combined z = (t_hist + t_live)/√2 ≥ 2 at K 0.02,
   live Δ > 0 at all three K, no half (07-31..12-15 / 12-16..04-25) with Δ < 0 and |t| ≥ 1, ex-top-5 reported.
2. **Tier A PASS** additionally needs history t ≥ 2, live not worse, ex-top-5 > 0.
3. **AGENTS gate** needs live t ≥ 2.5 at all three K, history not negative, ex-top-5 > 0, months +/− reported.
4. **Event concentration**: Δ must be exactly 0 on days with thermal == 0 (mechanical check). Placebo: apply the
   same (γ−1)·thermal vector shifted +14 days (to non-event days); if the placebo Δ is of similar size and sign
   as the real Δ, the effect is a "more long" bet, not thermal information → KILL.
5. Count distinct NUC events (consecutive event days merged). If < 15 distinct events on live, any pass is labelled
   "underpowered, live-only" and does not lead to a deploy recommendation regardless of t.
6. Otherwise → KILL (Δ ≤ 0 or opposite signs) or HOLD (same sign, z < 2). Do NOT deploy in any case.

Results below this line were written after running.

## Verdict (by the pre-registered rule): KILL. Don't scale the thermal increment. Leave live at γ = 1.

At the primary γ = 1.5, live and history have opposite signs: live −5/d (t −0.11), history +164/d (t +1.83). The combined z is 1.22. That fails Tier B (needs the same sign and z ≥ 2), Tier A and the AGENTS gate. Only 14 distinct live NUC events exist, so rule 5 marks the live side as underpowered anyway. The +14 d placebo beats the real scale-up (+77/d vs −5/d), so rule 4 applies too: whatever moves is not thermal information.

**Why a slope above 1 does not pay.** The live book is sign-only. Hours with |Ŝ| ≥ 2.34 are already at full 60 MW. On the 359 event hours, mean Ŝ is +25 and 91 % are long, against a spread that is positive only 55 % of the time (mean +12.7). Scaling the increment only changes:
- hours in the H13 weak zone (26 % of event hours), where a bigger Ŝ moves the aggressive half from +10 to +20;
- 6 sign flips at γ 1.5.

br's regression slope of +2.4..+2.7 means the increment's sign is right. It does not mean the book is under-sized.

## Prior work (not redone)
- The KEEP `thermal-merit-nuc` archive run already tested a scale plateau of 0.5..2.0: t +3.26..+3.43 at 180 MW, fixed-price harness. That is the history scale test. This run re-does it only as the AGENTS sign check, on the H13 book with hours 06–23.
- `thermal-nuc-live-feeds`: live on vs off −90/d (t −1.05), observed-price, KILL as a live-validated edge. `nuc-delay-predictability`: KILL. FINDINGS says "no further nuclear overlay work unless new inputs exist". This run brings no new input, only new data, and agrees with that.

## Live re-clear (`live.py` → `out_live.txt`)
Setup: 253 days, 07-31..04-25, 4484 hours (06–23 UTC). 359 thermal ≠ 0 hours on 25 days, 14 distinct events. The baseline H13 re-clears at +3.46k/d.

Paired daily Δ vs live H13. The full-window figures hold at all three K values, which differ by under 2 €/d. The halves, event-day and monthly figures are at K 0.02.

| variant | K 0.0087 | K 0.02 | K 0.028 | H1 07-31..12-15 | H2 12-16..04-25 | ex-top-5 (K 0.02) | months +/− |
|---|---|---|---|---|---|---|---|
| γ 1.25 | +6.8 (t 0.32) | +6.5 (t 0.30) | +6.3 (t 0.29) | +22 (t 0.53) | −9 (t −1.20) | **−6.4k** | 3/3 |
| **γ 1.5** | −4.4 (t −0.10) | **−5.2 (t −0.11)** | −5.7 (t −0.13) | −5 (t −0.06) | −5 (t −0.97) | **−14.6k** | 3/3 |
| γ 2.0 | −17.0 (t −0.22) | −19.2 (t −0.25) | −20.8 (t −0.27) | −26 (t −0.17) | −12 (t −1.62) | **−26.1k** | 4/4 |
| γ 0 (thermal off) | −150 (t −1.36) | −151 (t −1.38) | −152 (t −1.39) | −393 (t −1.91) | +96 (t +1.45) | −60.6k | 2/5 |
| placebo γ 1.5 (+14 d) | +80 (t 0.69) | +77 (t 0.67) | +75 (t 0.66) | +18 | +138 | −30.8k | 5/1 |
| placebo γ 2.0 (+14 d) | +65 | +55 (t 0.21) | +48 | −106 | +220 | −91.1k | 4/2 |

- **Event concentration:** off-event-day Δ is exactly 0.00 for every real-γ variant, so the mechanics are confirmed. The whole Δ sits on the 25 event days, and on 11–15 of them it is nonzero.
- **γ 1.5 by month (K 0.02):** Sep −4.7k, Oct +4.0k, Nov −6.0k, Dec +6.0k, Jan −0.7k. It is pure noise around zero. The worst day is 09-05 (−6.1k) and the best is 12-10 (+6.1k).
- **Side finding: thermal at γ = 1 helps on the live re-clear.** Turning it off costs −151/d (t −1.38), with ex-top-5 −61k, all of it in H1. This differs from the observed-price harness result (−90/d for on). It is not significant, but it argues against removing the overlay, not for scaling it.

## History sign check (`hist.py` → `out_hist.txt`)
Setup: 550 d on `rec_*` Ŝ, H13 ladder, hours 06–23, archive curve re-clear, k_real 0.0195. The base is Ŝ + thermal at +11.9k/d. 1271 thermal hours, monthly walk-forward slope 3.2–4.7.

| γ | all 550 d | H1 2023-07..2024-03 | H2 2024-04..12 | ex-top-5 | months +/− |
|---|---|---|---|---|---|
| 0 (off) | −718 (t −3.53) | −1224 (t −3.54) | −211 (t −1.01) | −481k | 3/13 |
| 1.25 | +79 (t +1.79) | +194 (t +3.01) | −36 (t −0.60) | +13.7k | 10/6 |
| **1.5** | **+164 (t +1.83)** | +419 (t +3.12) | **−90 (t −0.76)** | +25.9k | 9/7 |
| 2.0 | +272 (t +1.73) | +733 (t +3.23) | −188 (t −0.87) | +36.1k | 9/7 |

- The γ = 1 vs 0 result (+718/d, t 3.5) reproduces the archive KEEP of about +669..+779/d.
- The history gain from scaling up is all in 2023-07..2024-03. In 2024-04..12 it is negative at every γ, and live (07-31..04-25) is about zero or negative. That is the same decay already seen in FINDINGS ("thermal benefit attenuates"). History is a sign check only, and about 80 variants were already tuned on it.

## Gate summary (γ 1.5)
| check | result |
|---|---|
| Tier A (hist t ≥ 2, live not worse, ex5 > 0) | FAIL: hist t 1.83, live −5/d, live ex5 −14.6k |
| Tier B (same sign, z ≥ 2) | FAIL: opposite signs, z = (1.83 − 0.11)/√2 = 1.22 |
| AGENTS gate (live t ≥ 2.5 at all K, hist ≥ 0, ex5 > 0, months) | FAIL: live t −0.10/−0.11/−0.13, ex5 < 0, months 3/3 |
| event-concentration / placebo | Δ only on event days (OK), but placebo > real, so no thermal-specific gain |
| power | 14 distinct live events (< 15): underpowered |

## Caveats
- The live re-clear reuses sf_r5_nh's base curves and anchor d̂. The rebuild is exact in 91.6 % of hours. Feeds were missing on 04-24/25.
- The history test uses monthly cutoffs for the slope, not per day. The history Ŝ is the `rec_*` recording, not the live chain with drift.
- 180 MW was not tested, because no 180 MW curves exist. At 180 MW the book saturates later (|Ŝ| ≥ 7 €), so scaling could matter more there. The history H2 sign is negative at 60 MW, so there is no lead to carry over.

## Files
`live.py`, `hist.py`, `out_live.txt`, `out_hist.txt`. `out/` is git-ignored.
