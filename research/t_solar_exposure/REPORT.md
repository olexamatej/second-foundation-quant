# t_solar_exposure — midday solar exposure of the live book (research only, nothing applied)

Data: /tmp/sfk mirror CSVs (full_r2, full_r3, r3_live), runs/live/shat_final.jsonl (post-tilt S_hat, 2027-04-05..2028-03-14),
released curves 2026-05-06..2027-12-19. Scripts: common.py, expo.py (tasks 1, 2, 4), fixes.py (proxy), reclear_fix.py.
Configs pre-registered in prereg.md before any candidate PnL was computed.

## 1. Where the midday position comes from (08-15 UTC, mean MW; decomposition from shat_final minus tilt)
| month | net q0 | book target | S_hat leg | shape14x2 | jump | rhatu/exec residual |
|---|---|---|---|---|---|---|
| 2027-09 | -54.7 | -7.2 | -3.5 | -4.9 | +1.8 | **-47.5** |
| 2027-12 | -22.9 | -11.2 | -2.7 | **-21.7** | +12.2 | -11.8 |
| 2028-01 | +15.1 | -7.1 | +5.6 | +7.8 | -21.5 | +22.2 |
| 2028-02 | **-45.4** | -22.0 | +0.3 | -7.0 | -15.4 | **-23.5** |

- The Feb-2028 midday short is about half rhatu0.6 execution (R_hat's own centre shift relative to the book) and half book target (jump -15, shape -7). S_hat contributes ~0.
- Midday PnL by leg in 2028-02 (≈ Σ leg·spread): shape -4.1k/d, rhatu residual -7.4k/d, jump +3.6k/d, S_hat -0.9k/d; total -8.7k/d.
- corr(daily midday leg, solar error) is ~0 for every leg (q0 -0.10 overall, 0.00 in Feb-2028; shape +0.37 in Feb-2028 = the wrong sign, since b_sol < 0). **So yes: the midday position is an unhedged solar bet.** It neither predicts nor hedges solar error, and its size is set by legs that are blind to solar.

## 2. PnL variance from midday solar error (Var of Σ_h q0·b_m·se, b_m = monthly fit, ≈ -14..-21 €/MWh/GW)
| month | mid q | sd solar part | sd midday | sd day total | solar share of day var |
|---|---|---|---|---|---|
| 2027-02 | -10 | 10.9k | 11.9k | 20.0k | 0.30 |
| 2027-03 | 0 | 8.4k | 10.2k | 16.3k | 0.26 |
| 2027-04 | -24 | 13.3k | 13.0k | 14.9k | 0.80 |
| 2027-06..08 | +18..+42 | 34-54k | 38-51k | 39-55k | 0.43-0.95 |
| 2027-09 | -55 | 47.3k | 61.4k | 77.5k | 0.37 |
| 2028-01 | +15 | 24.9k | 52.5k | 93.6k | 0.07 |
| 2028-02 | -45 | **37.7k** | 52.3k | 79.5k | **0.22** (0.52 of midday) |
Full table: task2_by_month.csv. The mean solar part is ≥0 in most months (+2.3k/d in Feb-2028), so solar is a **risk cost, not a mean drain**: the midday -8.7k/d in Feb-2028 is not explained by solar error.

## 4. Feb-Apr 2027 vs now
In 2027 the midday net was small (-10 / 0 / -24 MW) and the solar sd was 8-13k/d. Now the net is -45 MW and the solar sd is 38k/d. The exposure scaled with |midday net| (the 180 MW legs plus rhatu), not with the solar regime: solar in Feb-2028 (q90 15.4 GW) is milder than in April 2027 (21 GW). In summer 2027, solar was 0.43-0.95 of the total daily variance. Expect the same from about game April 2028 onward: the 21-day q90 is already 17.9 GW in March 2028.

## 3. Fixes (increment over live net; midday only; Δ €/day)
| cfg | era | re-clear k0.02 | proxy K0.0195 | sd day | worst day |
|---|---|---|---|---|---|
| A midcap ×0.5 if q90>18 GW | 60 MW (26-05..11) | -1.02k t-1.51 | -0.43k t-1.53 (R2 all) | 31.0→24.9k | -94→-82k |
| | 180 MW (26-11..27-12) | +0.03k t+0.05 | -0.40k t-0.65 | 52.5→46.1k | -163→-163k |
| | 180 sunny 27-04..09 | +0.00k (ex5 -1.7k) | -0.51k | **47.7→31.2k** | **-154→-86k** |
| B shape ×0.5 if se_vol>3 | 60 / 180 | -0.14k t-0.66 / -0.02k t-0.06 | -0.26k t-2.07 / -0.06k | 52.5→50.5k | -163→-165k |
| C shape7 if q90>18 GW | 60 / 180 | -0.34k t-0.67 / +0.92k t+1.76 (ex5 +0.23k) | -0.14k / +0.61k t+1.41 | 52.5→52.9k | -163→**-196k** |
| | 180 sunny | +2.32k t+2.34, 6/0 months | +2.08k | ≈ | -154→-196k |
| | Feb-Apr 2027 | -0.69k | -0.67k | 17.3→21.2k | -66→-71k |
k 0.028 / K 0.03 give the same picture (reclear_out.txt, fixes_proxy_out.txt).
**None of the triggers fire in Feb-Mar 2028** (q90 < 18 GW, se_vol < 3), so the newest 60 days show Δ = 0 for every config.

Verdicts:
- **A: KILL as an edge (mean ≈0 at 180 MW, -1k/d at 60 MW, ex5 < 0). As a pure risk trade it is the only candidate that works**: in sunny 180 MW months it cuts day sd by 35% and the worst day from -154k to -86k for about 0 to -0.5k/d. It is not Tier A or Tier B. Adopt it only as a deliberate variance decision.
- **B: KILL.** About 0 everywhere, with no meaningful risk cut.
- **C: KILL (fails Tier B).** The combined z is about +0.8, below 2. The 60 MW era and Feb-Apr 2027 are negative, it worsens the worst day by 33k, and the R3 gain sits entirely in summer 2027. No placebo was run, because it failed first.

## Best candidate, if the team wants to buy variance reduction (NOT applied)
A: for delivery hours 08-15 UTC, if the 21-day rolling 90th percentile of daily midday-q90 realised solar (ending D-2) exceeds 18 000 MW, scale the final net per product by 0.5. Apply it after rhatu, to the unified ladder volumes. Rollback: set the midday solar-cap factor to 1.0 (off).

## Risks / not tested
- The brief says we are **0.09M behind** the leader, while the task says a 0.09M *lead*. If we are behind, A (lower variance, mean ≤ 0) is the wrong direction: a chaser needs mean, not lower variance.
- The decomposition uses post-tilt S_hat minus the reconstructed shape/jump. The "exec" column is everything rhatu adds (EWMA bias, extra night/eve jumps, load jump, ladder fills), and it is not split further.
- B/C increments before about 2027-04 apply to a book that had no shape leg. The ×0.5 in A assumes fills scale linearly with the ladder.
- No re-clear exists for 2027-12-20..2028-03 (no curves), but the fixes are inactive there anyway.
