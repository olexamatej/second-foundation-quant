# opp180_night: did the crowd tax move to the night, and is an adaptive night/hour tilt worth adding?

No game API calls and no changes to `bot/`. All inputs were read with GET only.

**Data.**
- krejzac mirror: 909 complete days, 2025-01-01..**2027-06-28**. The only partial day is 2024-12-31, which has 12 h.
- 2023-24 history archive, with components rebuilt as in `mid180_persist`.
- VM `rounds/r3/analysis` for Apr-Jun 2027, fetched in monthly chunks. It matches krejzac spreads exactly (2136 h, max |Δ| 0.0). The VM has settled data through 06-30, but krejzac components stop at 06-28, so **the cutoff is 2027-06-28**.
- r3 = 2026-11-23..06-28 (218 d). OOS = May-Jun (59 d), the period after the April observation that motivated this thread.

**Scripts.**

| script | what it does | output |
|---|---|---|
| `build.py` | builds the hourly table | `data/opp180_night/hourly.parquet` (gitignored) |
| `persist.py` | Q1, persistence of the April pattern | `out_persist.txt` |
| `cand.py` | Q2, the pre-registered grid | `out_cand.txt`, `out_cand.csv` |
| `sens.py` | post-hoc neighbours | `out_sens.txt` |

**Definitions.**
- rel = spread minus the day mean.
- res = the ex-post residual component (the spread minus the wind, solar, load and thermal forecast-error parts), minus its day mean. This is the crowd proxy.
- Proxy: ΔPnL = Σ dq·y − K((q0+dq)² − q0²), with y = s + K·q0. Here q0 is our actual hourly net, which includes the live night jump book. K is 0.0195; K 0.03 is in the outputs and changes no verdict.
- Every signal uses only days up to D-2.

## Q1: the April pattern did not persist

Residual shape by r3 month, EUR/MWh (t):

| block | Feb | Mar | Apr | **May** | **Jun** | same month 2023-26 (no 180 MW crowd) |
|---|---|---|---|---|---|---|
| 01-05 | −5.0 | −4.1 | **−7.6 (−3.3)** | −0.8 (−0.5) | −2.0 (−0.6) | May −1.9..+0.4, Jun −1.1..−2.4 |
| 14-15 | +7.2 | +1.5 | **+6.6 (+2.7)** | −1.4 (−0.5) | +7.1 (+1.4) | −3.3..+3.0 |
| 17-19 | +1.4 | −0.7 | **+8.5 (+2.2)** | +0.6 (+0.1) | −2.5 (−1.1) | −2.0..+3.8 |

- **Half-months.** At 01-05: 04a −11.6 (t −3.2), 04b −3.7, 05a −6.3 (−3.1), **05b +4.3 (+1.9)**, 06a −2.7, 06b −1.3. The April night discount faded in mid-May. May-Jun night shape is back inside the normal seasonal range, which is slightly negative in every year.
- **Night level.** The night residual *level* is positive in May-Jun (01-05 +6..+10, t 2-2.8), but so is every other hour (22-23 +12, t 4). It is a whole-day positive residual, not a night-specific crowd tax.
- **Our night book.** In May-Jun it runs at mean |net| 17-18 MW with a net position of about 0 (jump only).

## Q2: pre-registered increments (K 0.0195, EUR/day, t)

The full grid is in `cand.py`. It was fixed before scoring and has 18 eligible candidates plus 1 reference. "gate" means the tilt trades on day D only if its own proxy PnL over the 28 days ending D-2 is > 0.

| cand | hist t | r3 €/d (t) | OOS May-Jun | ex-top-5 | z | verdict |
|---|---|---|---|---|---|---|
| N_rel14 x1/x2 (night spread shape) | +0.2 / 0.0 | −138 (−1.0) / −298 (−1.1) | +25 / +26 | <0 | <0 | KILL |
| N_rel28 x1/x2 | +2.5 / +2.4 | −51 (−0.5) / −113 (−0.6) | +208 / +403 | <0 | 1.4 / 1.2 | KILL (sign differs) |
| N_res14 x1/x2 (night residual shape) | +2.8 / +2.7 | −34 / −77 (−0.5) | +10 / +12 | <0 | 1.7 / 1.6 | KILL |
| N_res28 x1/x2 | **+4.8 / +4.7** | −27 / −61 (−0.5) | −18 / −41 | <0 | 3.1 / 3.0 | KILL (r3 sign differs) |
| N_reslvl14 x1 | +4.1 | −73 (−0.6) | −46 | −211 | 2.5 | KILL |
| N_res14x2_gate / N_rel14x2_gate | +2.4 / +0.3 | −207 (−0.9) / −64 | −586 / −182 | <0 | 1.0 / 0.1 | KILL |
| **N_lvl14x1** (night: +1 MW per EUR of 14d mean spread level) | **+3.9** | +111 (+0.9) | +135 (+0.9) | −32 | 3.39 | PASS_B (arithmetic only; about +0.1k/d, mean \|dq\| 2 MW) |
| D_res14x2 (day 06-23 residual shape, = mid180 E1) | −1.5 | **+2421 (+4.5)** | **+2963 (+3.0)** | +1817 | 2.18 | PROMISING (hist sign differs) |
| D_res14x2_gate | −1.3 | +2398 (+4.5) | +3006 (+3.0) | +1779 | 2.21 | PROMISING |
| A_res14x2 (all 24 h) | −0.3 | +2343 (+4.7) | +2975 (+3.1) | +1800 | 3.14 | PROMISING |
| **A_res14x2_gate** (all 24 h + own-PnL gate) | **+1.1** | **+2343 (+4.7)** | **+2975 (+3.1)** | **+1800** | **4.11** | **PASS_B** (K 0.03: z 3.92) |
| REF static (April hours, −20 MW 01-05, +20 MW 14-15/17-19) | +1.6 | +203 (+0.6) | +1004 (+1.3) | −89 | | reference, not eligible |

**Night tilts are dead in r3.**
- All ten night-only signals have r3 t between −1.1 and +0.9.
- The residual-shape night legs are positive in 2023-24 (t up to 4.8). That is a small seasonal persistence with no crowd, and it does not carry into r3.
- The one arithmetic PASS_B, N_lvl14x1, is worth about +0.1k/day. It is not worth a live change.

**What survives is the day/all-hour residual-shape tilt (mid180 E1), now out of sample.**
- mid180 proposed it on data to 04-17. On 04-18..06-28 it made **+2.56k/day (t 3.0)**, with every r3 month positive (8/8).
- The own-PnL gate is ON on 100% of r3 days and on about 45-53% of pre-r3 days. It changes nothing in r3. It only turns the tilt off when there is no crowd, which moves the 2023-24 t from −0.3 to +1.1.
- The night leg of A_res14x2_gate adds −77/d in r3 (t −0.5) and +133/d in history (t 3.6). It is roughly neutral and earns its place only through the history leg.

**Post-hoc neighbours** (`out_sens.txt`, not used for the verdict):

| variant | r3 €/d (t) | after 04-17 | hist t | z |
|---|---|---|---|---|
| A_res14x1_gate | +1206 (4.8) | +1293 (3.2) | +1.2 | 4.25 |
| A_res28x2_gate | +1486 (3.3) | +1287 (2.5) | +0.6 | 2.76 |
| A_res7x2_gate | +2712 (4.0) | +3705 (2.3) | −0.8 | 2.22, sign differs |

This is not a knife edge.

## Bottom line

- The crowd tax did **not** stay at night. The April 01-05 discount (t −3.3) was gone by the second half of May, and May-Jun night shape is back at seasonal normal.
- Do not add a night tilt. No night candidate earns in r3.
- Instead, **A_res14x2_gate** passes Tier B (z 4.1, both signs positive, ex-top-5 +1.8k). The rule is +2 MW per EUR of the 14-day residual hour shape (D-2), on all 24 h, gated on its own trailing-28d proxy PnL.
  - It does not pass Tier A, because hist t is 1.1 < 2.
  - It is r3-crowd-driven, and 18 candidates were tested.
- **A live change needs the user's explicit OK.** Before any live use:
  1. Check that the bot has D-2 realised wind, solar, load and thermal plus the provider forecasts at the gate. The residual needs all of them; `bot/features.py` TRUTH_COLS suggests they are there.
  2. Check overlap with the live shape14 tilt. The increment above is measured on top of our actual net, so it already nets the overlap.
