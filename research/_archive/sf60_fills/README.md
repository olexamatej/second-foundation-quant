# sf60_fills: adverse selection of the live v2rs ladder at 60 MW, limit-only fixes

Question: at 60 MW on losing days hit rate is 0.1–0.3 but fill rate stays 0.6–0.9. Is the +20 aggressive half (or
the near-flat ladder spacing) buying adverse fills, and does a limit-only change (same Ŝ, side, q cap) fix it?

## Candidates (fixed before any re-clear result was seen, 2026-11-28 ~23:40 UTC; `books.py`)
| id | change vs A (live v2rs) |
|---|---|
| A | live: ½q on 5 rungs at +20 €, ½q on 5 rungs on the v2 ladder |
| T6 / T13 | +20 dropped (v2rb ladder, full q) when \|Ŝ\| < 6 / 13 (≈ live quartile / median) |
| H13 | +20 shrunk to +10 when \|Ŝ\| < 13 |
| W2 / W5 | passive rung j moved a further 2·j / 5·j € passive (rung 9 at −8 / −20 €) |
| P5 / P10 | whole passive half 5 / 10 € more passive |
"B without +20" (unconditional) is not repeated (research/sf60_diag/rollback: noise).

## Pre-registered rule
PASS iff history 550 d at 60 MW/10 (research/sizing engine = bot/_v2_backtest settlement) has paired daily Δ vs A
with t ≥ 2 at K 0.02 and Δ > 0 at all K ∈ {0.0087, 0.02, 0.028}, drop-top-5 > 0, AND live re-clear Δ ≥ 0 on the
actual 60 MW/10 days and on the p60 projection at every K. Otherwise FAIL → keep A. The 180 MW projection is
reported as a sign check. The rung-level log analysis (`rungs.py`) is diagnosis only.

## Run (VM scratch /tmp/sf60f, own venv, nice 19; no services touched)
`rungs.py /tmp/sf60f/snap` (log analysis), `SF_SNAP=… live.py`, `hist.py --procs 4`. Book A == `bot.strategy_v2rs.ladder`
on a 241×2×3 grid (0 mismatches); re-cleared A reproduces live (60 MW/10 side 1.000, limit max |Δ| 0.010 €).
Live curves exist only up to 09-03, so the live re-clear covers 158 days (35 actual 60 MW days); 09-04..09-22 are in
the log analysis only.

## Results (2026-11-29 ~00:05 UTC)
### (c) rung-level, live log, 54 days at 60 MW/10 (07-31..09-22), `out/` + `rungs_out.txt`
| rungs | fill rate | filled MWh | PnL € | €/MWh |
|---|---|---|---|---|
| 0–4 (+20 half) | 0.93 | 34.5k | +23.0k | +0.66 |
| 5–9 (passive half) | 0.70 | 25.8k | +67.6k | +2.62 |
- Within a half the rungs are only 0.23 € apart (2K·q/m), so the book is effectively two price points 19 € apart.
- Hours where only the +20 half filled (DA between the halves): 305 h, hit 0.47, **−42.8k** (sell −53.5k, buy +10.5k).
  That is the adverse slice. On a fixed DA it is −0.8k/day, but it is regime-shaped (the live market is long) and
  removing it also removes our own impact, see the re-clear.
- Daily PnL of the +20 half: t 0.15. Losing days lose on both halves alike (e.g. 09-14 −45k / −33k): wrong Ŝ sign, not fills.

### Paired Δ(X − A) €/day (t); history = 550 d, 60 MW/10, K 0.0087 / 0.02 / 0.028
| cand | hist 60 Δ (t) | hist drop-top-5 | hist months +/− (K .02) | live p60 158 d Δ (t) | live actual 60 MW 35 d Δ (t), dt5 | hist 180 Δ (t) K .02 |
|---|---|---|---|---|---|---|
| T6 | +171 (1.84) / +191 (2.06) / +205 (2.22) | +92 / +112 / +126 | 11/7 | −52 (−0.33) / −39 (−0.25) / −28 (−0.18) | +47 (0.14), −386 | +419 (2.66) |
| T13 | +129 (0.84) / +168 (1.09) / +196 (1.27) | −9 / +30 / +57 | 12/6 | +191..+241 (0.7–0.9) | +599 (1.08), −256 | +855 (2.06) |
| H13 | +94 (1.23) / +105 (1.38) / +113 (1.48) | +24..+43 | 12/6 | +294 (1.91) / +303 (1.97) / +310 (2.01) | +561 (1.46), −55 | +247 (1.41) |
| W2 | −59 / −9 / +27 (≤0.4) | < 0 | 8/10 | −82..−22 | +213..+253 (≤0.64) | +297 (1.53) |
| W5 | −527 (−3.6) / −392 (−2.7) / −296 (−2.0) | < 0 | 4/14 | −549..−383 (−1.1..−1.6) | +145..+238 | −137 |
| P5 | −84 / −29 / +9 | < 0 | 8/10 | −238..−176 | ≈0 | +280 |
| P10 | −290 (−1.8) / −173 / −91 | < 0 | 8/10 | −353..−221 | ≈+50 | +187 |
Per-month table: `out/hist_out.txt`. Live p180 is in `out/live_out.txt` (H13 +895..+1022, t 2.4–2.7).

## Verdict by the pre-registered rule: **FAIL, keep A.**
- **T6** (drop +20 when |Ŝ| < 6) is the only candidate that passes the history half: t 2.06 at K 0.02, Δ > 0 and
  drop-top-5 > 0 at every K, +419 €/d (t 2.66) at 180 MW. But it is **not better live**: p60 −28..−52 €/d (t −0.3), and
  on the 35 actual 60 MW days +47 €/d (t 0.14) with drop-top-5 −386. That is ≈ noise, so the rule fails.
- **H13** (+20 → +10 when |Ŝ| < 13) is the best live candidate (p60 t 1.9–2.0, p180 t 2.4–2.7), but its history t is
  1.2–1.5 and the 35-day actual-60 drop-top-5 is negative. Out of 7 candidates, live t ≈ 2 is within selection noise.
- **Wider or deeper passive ladders (W, P) lose on history** (W5 t −2.7) and live. The passive fills are not the
  adverse ones; making them rarer just skips hours that pay.
- The 60 MW losing days come from the Ŝ sign (both halves lose together), as sf60_diag found. No limit-only change fixes it.
