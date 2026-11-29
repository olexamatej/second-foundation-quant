# reclear3_res14: residual-shape tilt res14 (and solar fade stack) as an increment over the current master book

Research only. No game API, no ssh, no refresh, `bot/` untouched. Any live change needs the user's explicit OK.

## Data cutoff
- R3 rows `/tmp/sf_r3x/data/r3.csv` (refresh 2026-11-29 04:19 UTC): settled through **2027-08-05 11:00**; full
  24 h days through **2027-08-04** (proxy end).
- Released DA curves `data/sf_shadow/curves` ∪ `data/orders_decode/curves` to **2027-07-30** (re-clear end).
  Round-data frame (`/tmp/sfrefit/rd_*.json`) to 2027-07-31. Own book `/tmp/sf_r3x/fresh/pnl_vm.jsonl`.
- Q (pre-tilt Ŝ, shape, z) = `/tmp/sf_r3x/fresh/h/prep.py` rebuilt into `/tmp/rc3_res14/base.parquet`
  (slope check 1.557, placebo 0.005).

## Master book modelled (bot/strategy.py, 3b9cc6b = live)
`RHAT_UNIFIED_ALPHA 0.55`, `RHAT_BLEND False` (the 2882f65 blend is in the code but off), shape 2 MW/EUR,
jump 80/40 day/night, beta 0.025. Modelled as `UNI55` in `research/mm_blend/h2h4.py`: R̂ convex MM ladder centred at
R̂ + 0.55·q_live.

## Candidates (`signals.py`, definitions unchanged from the sources)
- **res14**: +2 MW/EUR × mean of (residual − day mean) over the 14 rows ending D-2, hours 06-23, on when the mean over
  56 rows ending D-2 of Σ_h res14·(spread − day mean) > 0 (opp180_dachg b / mid180_mech E1).
- **A28**: same shape, all 24 h, own-proxy-PnL L28 gate (opp180_night A_res14x2_gate).
- **solar**: −10 MW/GW × solar forecast anomaly vs D-15..D-2, hours 06-19, clip ±40 (opp180_ourpnl).
- **solar+res14**: sum.

Re-clear (`reclear.py`): our logged book stripped order by order from the released curves, candidate re-added, all
24 h, PnL/h = q(R − k(q − q_own) − cp). OWN re-clear reproduces our fills (corr 1.000, mean |Δ| 0.006 MW).
- `.in` = deploy-like: dq added to the hour tilt, so it enters the MM centre as 0.55·dq (realised |Δq| 8 MW of the
  9 MW intended for res14).
- `.out` = MM unchanged plus a separate market-order leg dq (what the linear proxy assumes).

## Re-clear, Δ vs master book, k 0.02 (EUR/day, t)
| cand | 04-05..07-30 (117 d) | ex-top-5 | worst day | Apr | May | Jun | **OOS Jul 01-30 (30 d)** |
|---|---|---|---|---|---|---|---|
| **res14.in** | **+1,236 (1.43)** | +60 | −27.2k (07-06) | +0.2k | +2.9k | +3.6k | **−1,989 (−0.99)**, ex5 −4.9k |
| res14.out | +1,344 (1.85) | +485 | −26.3k | +0.4k | +2.3k | +3.1k | −508 (−0.29) |
| A28.in | +1,290 (1.52) | +160 | −26.1k | −0.2k | +2.9k | +4.1k | −1,949 (−0.98) |
| A28.out | +1,270 (1.85) | +485 | −24.2k | +0.4k | +2.2k | +3.2k | −799 (−0.48) |
| solar.in | +1,118 (1.14) | −100 | −36.3k | +4.1k | +1.1k | +3.8k | −4,095 (−2.72) |
| **solar+res14.in** | +1,936 (1.38) | +213 | −59.4k (07-06) | +3.5k | +3.6k | +6.9k | **−6,139 (−2.08)** |
| solar+res14.out | +2,990 (2.43) | +1,426 | −33.9k | +4.6k | +3.1k | +6.7k | −2,185 (−0.85) |

k 0.0087 / 0.028 change nothing (res14.in 04-05..: t 1.51 / 1.38; OOS t −0.93 / −1.02). Full table: `out_reclear.txt`.

## Linear proxy on our realised net (`proxy.py`, K 0.0195; K 0.03 within 3%)
| period | res14 | A28 | solar | solar+res14 |
|---|---|---|---|---|
| hist 2023-24 (730 d) | −22 (−0.46) | +48 (1.12) | +1,046 (5.20) | +1,025 (5.00) |
| r2 60 MW (480 d) | −5 (−0.04) | −124 (−0.93) | +1,611 (4.27) | +1,606 (3.84) |
| r3 full (255 d) | +1,802 (3.59), ex5 +1,275 | +1,851 (3.87) | +842 (1.52) | +2,691 (3.50) |
| r3 04-05..08-04 | +1,275 (1.78) | +1,224 (1.81) | +1,206 (1.29) | +2,583 (2.02) |
| **OOS 07-01..08-04 (35 d)** | **−797 (−0.50)**, worst −26.3k | −982 (−0.65) | −3,466 (−2.19) | −3,891 (−1.50) |

res14 r3 months: Dec +2.5k, Jan +0.9, Feb +3.8, Mar +2.7, Apr +0.7, May +2.4, Jun +3.2, **Jul −0.7, Aug(4 d) −1.7**.
Gate56 was on 100% of days since 04-05, so it did not protect July.

## Verdict
- **res14 (c2, 06-23, L56): HOLD — do not deploy.** Tier A fails (hist t −0.46). Tier B: z = (−0.46 + 1.43)/√2 =
  **0.69** on the re-clear (0.93 with the proxy's 04-05.. t 1.78; the r3-full proxy t 3.59 would give 2.21 but the
  history sign differs). The first true OOS month after every selection window is negative in both the re-clear
  (−2.0k, t −0.99) and the proxy (−0.8k).
- **A28: HOLD.** z = (1.12 + 1.52)/√2 = 1.87 < 2; OOS July −1.9k.
- **solar + res14 stack: KILL for now.** OOS July −6.1k/day (t −2.08) re-clear, worst day −59k; the solar leg alone
  −4.1k (t −2.72) in July.
- Re-check res14 after another ~30 settled days; it was +2.3..3.6k/day in May-Jun and the July loss is one month.

If the user still wants res14 live (not recommended now): add `RES14_MW_PER_EUR = 2.0` (hours 06-23, L56 gate)
to the hour tilt in `bot/strategy.py`; needs D-2 realised fundamentals at the gate. Rollback: `RES14_MW_PER_EUR = 0.0`.
