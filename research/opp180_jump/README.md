# opp180_jump: is the 80/40 MW/z wind jump overlay justified?

Read-only. GET-only VM fetch, no game API, nothing in `bot/` changed. Scripts: `fetch.py` (VM `rounds/{r1,r2,r3}/analysis`,
monthly chunks -> `data/opp180_jump/`), `eval.py` (size grid, `out_eval.txt/.csv`), `diag.py` (day/night legs, |z| caps,
paired steps vs live, `out_diag.txt`).

**Data cutoff used:** r3 settled through **2027-06-29** (fetched 2026-11-29 ~05 UTC). History is the 2023-24 archive
(`data/history/*/prices_hourly`, 729 days), r1 2025-01-01..07-30 (211 days) and r2 2025-07-31..2026-11-22 (480 days).
R3 is 218 days, split into ≤2027-03-31 (129 days, the window the 60/30 and 80/40 commits were tuned on) and 04-01..06-29
(89 days, out of sample for those commits). All days are scored at a 180 MW cap.

**Book.** This is a proxy of master `bot/strategy.py`. Day hours: q = 0.641·Ŝ + 2·shape14 + c·z·w(h). Night hours 00-05:
q = n·z. There is no buy block. z is gate-known.
- Ŝ is the pre-tilt value. The tilt was subtracted for 2027-03-08..04-04. There is no Ŝ for the archive or for r3 after
  04-04; on those days Ŝ = 0, which only changes the impact cross term.
- PnL = q·(y + K·q_us − K·q), at K 0.0195 and K 0.03.

## Size grid: overlay = book minus the no-jump book (EUR/day, t). Day c / night c/2, K 0.0195

| period | 20/10 | 40/20 | 60/30 | **80/40** | 120/60 |
|---|---|---|---|---|---|
| arch 2023 | +114 (0.3) | +150 (0.2) | +108 (0.1) | +4 (0.0) | −143 (−0.1) |
| arch 2024 | +127 (0.3) | +151 (0.2) | +74 (0.1) | −113 (−0.1) | −685 (−0.3) |
| r1 | +704 (1.1) | +1303 (1.1) | +1797 (1.0) | +2114 (0.9) | +2267 (0.7) |
| r2 | +1844 (3.8) | +3555 (3.6) | +5112 (3.5) | +6472 (3.4) | +8514 (3.2) |
| r3 ≤03-31 | +4117 (3.4) | +8039 (3.3) | +11727 (3.2) | +14991 (3.2) | +19518 (3.0) |
| r3 04-06 (OOS) | +1556 (1.7) | +3023 (1.7) | +4401 (1.6) | +5692 (1.6) | +8220 (1.5) |
| HIST (arch+r1+r2) | +790 (3.3) | +1472 (3.1) | +2042 (2.9) | +2474 (2.6) | +3002 (2.3) |
| R3 | +3071 (3.8) | +5991 (3.7) | +8736 (3.6) | +11195 (3.5) | +14906 (3.4) |

Tail risk of 80/40 at K 0.0195. Ex-top-5 is the mean daily gain with the 5 best days removed.
- HIST: worst day −213k, q05 −46k, ex-top-5 +1.8k.
- R3: worst day −117k, q05 −45k, ex-top-5 +7.5k.
- r3 04-06: worst day −95k, ex-top-5 only **+0.3k**.
- Worst day and q05 grow linearly with size: at 120/60 the R3 worst day is −176k and HIST is −315k.

At K 0.03, the 80/40 overlay makes HIST +2.0k (t 2.1) and R3 +10.7k (t 3.4). The archive turns negative from 60/30 up.

Closed-form optimum c* = E[x·y − 2K·q0·x] / (2K·E[x²]). The 10/50/90 values come from a day bootstrap.

| | day, K 0.0195 | night, K 0.0195 | day, K 0.03 | night, K 0.03 |
|---|---|---|---|---|
| HIST | 114 [54 116 170] | 187 [151 188 222] | 74 [35 75 111] | 121 [98 122 144] |
| R3 | 413 [278 412 550] | 212 [139 209 287] | 271 [183 269 359] | 138 [91 136 188] |
| r3 04-06 | 335 [66 331 618] | 241 [108 248 375] | 224 [49 221 408] | 160 [74 164 247] |
| archive 23/24 | −7 / −2 (p90 ≈ 105) | 134 / 109 | −4 / −1 | 87 / 71 |

## The two legs behave differently (80/40, K 0.0195)
- **Night leg (0/40)** is positive in **every** period:
  - archive 23: +594 (t 1.8); archive 24: +606 (1.7)
  - r1: +1474 (2.6); r2: +1968 (5.1)
  - r3 ≤03-31: +2369 (2.5); r3 04-06: +1314 (2.0)
  - The tails are small: the worst day is −12..−39k.
- **Day leg (80/0)** behaves like a game regime:
  - archive 23 and 24: −590 / −719 (t −0.5)
  - r1: +640 (0.3); r2: +4504 (2.7); r3 ≤03-31: +12622 (3.1)
  - OOS r3 04-06: +4377 (1.3), with **ex-top-5 −496**
  - It carries all of the −100..−213k tail days.
- Capping |z| at 2 or 1.5 changes almost nothing (R3 −347/day, t −1.2) and does not cut the worst day. Tail days have
  |z| of only 1.3–2.3. Rejected as a fix.

## Paired steps vs live 80/40 (arm − live, EUR/day; zB = (t_HIST + t_R3)/√2)

| step | K | HIST | R3 | r3 04-06 | archive 23/24 | worst-day Δ | ex5 HIST / R3 | zB | tier |
|---|---|---|---|---|---|---|---|---|---|
| night 40→60 (80/60) | 0.0195 | +489 (4.9) | +814 (2.7) | +568 (1.7) | +219 / +201 | −20k | +414 / +433 | **5.37** | **A** |
| night 40→60 | 0.03 | +391 (4.0) | +685 (2.3) | +503 (1.5) | +149 / +110 | −21k | +318 / +314 | 4.40 | A |
| night 40→80 (80/80) | 0.0195 | +891 (4.6) | +1539 (2.6) | +1077 (1.6) | +385 / +343 | −40k | +746 / +796 | 5.06 | A (archive ex5 ≈ 0) |
| day 80→60 (60/40) | 0.0195 | −161 (−0.8) | −2012 (−3.1) | −984 (−1.2) | +233 / +313 | −45k | −301 / −2536 | −2.73 | worse |
| day 80→120 (120/40) | 0.0195 | +39 (0.1) | +2897 (2.6) | +1960 (1.2) | −366 / −773 | −86k | −165 / +1572 | 1.91 | fail |
| day 80→120 | 0.03 | −323 (−0.9) | +2494 (2.2) | +1667 (1.1) | −652 / −1127 | −87k | −524 / +1181 | 0.92 | fail |

## Verdict
- **80/40 is not overfit as a size.** The edge's t-stat is almost flat across sizes (R3 3.8 → 3.4 from 20 to 120). Every
  pooled optimum sits at or above 80 by day: HIST 114 at K 0.0195 and 74 at K 0.03.
- **The day edge is a game-round regime.** It does not exist in the 2023-24 archive and is weak in r1. It is also
  concentrated in the latest months: ex-top-5 ≈ 0 over 04-06.
- **Robust size:**
  - Day: **keep 80.** Going to 60 loses in R3 (t −3.1). Going to 120 fails Tier B, loses in the archive and r1, and adds
    a −86k worst-day Δ.
  - Night: **40 is under-sized.** Night 60 passes Tier A at both K values and is positive in all six periods. Its
    worst-day Δ is only −20k.
  - Recommended: **80/60.** Night 80 also passes, but in the archive its ex5 is about 0 and its tail doubles.
- Moving the night leg to 60 is a live change and **needs the user's explicit OK**. Rollback is
  `NIGHT_JUMP_MW_PER_Z = 40.0`.

Caveats:
- This is a linear proxy impact model, not the curve re-clear.
- Ŝ is missing after 2027-04-04, so the cross term is approximate there.
- The night book is jump-only, so night results do not depend on Ŝ.
