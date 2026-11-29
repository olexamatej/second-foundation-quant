# reclear3_nightjump: night jump 40 -> 60 MW/z over the current master book

Read-only. No API calls, no ssh, nothing in `bot/` changed. Scripts: `reclear.py` (DA-curve re-clear, `out_reclear.txt`)
and `proxy.py` (linear proxy, `out_proxy.txt`).

**Candidate:** `NIGHT_JUMP_MW_PER_Z` 40 -> 60. Day `JUMP_MW_PER_Z` stays 80. The source is `research/opp180_jump`.

## Data cutoff
- Re-clear: released curves through **2027-07-30**. There are 117 full 24 h days, 2027-04-05..07-30.
  - The window starts at 04-05 because the own-book log (VM `pnl.jsonl`) starts there.
  - The OOS window 07-01..07-30 has 30 days.
- Proxy: `/tmp/sf_r3x/data/r3.csv` settled rows through **2027-08-04**, plus the 2023-24 archive, r1 and r2. That is 1674
  days in all.
- Ŝ comes from `/tmp/sf_r3x/fresh/h/prep.py`, re-run into `/tmp/rc3_nightjump/base.parquet` on the 04:19 refresh.
  - The tilt checks pass: slope 1.557, placebo 0.005.

## Master book as replayed (bot/strategy.py @ 624be24)
- Selector settings:
  - shape 2 MW/EUR;
  - jump 80/40 (day/night);
  - the night book is the jump alone, `q = n·z`;
  - day `q = 0.641·Ŝ + 2·shape14 + 80·z·w(h)`, clipped to ±180.
- `RHAT_UNIFIED_ALPHA = 0.55`: each product is executed as the R̂ convex MM ladder centred at `R̂ + 0.55·q_live`.
- `RHAT_BLEND` is **False** on master. 2882f65 was reverted in 3b9cc6b, so the blend is not live and appears only as a
  side check (`B*`).
- Re-clear method:
  - released curves, with our own logged book stripped and the candidate inserted, all 24 h;
  - `pnl = q·(rt − k·(q − q_own) − cp)`;
  - sanity check: re-clearing OWN reproduces logged fills with corr 1.0000 and the DA price with mean |Δ| 0.000.

## Re-clear: increment of the night step (EUR/day, k 0.02)

| book | window | mean | t | ex-top-5 | worst day | by month |
|---|---|---|---|---|---|---|
| **master (U, α 0.55)** | 04-05..07-30 (117 d) | **+696** | **1.94** | +44 | −7.0k | Apr +841, May +995, Jun +9, Jul +949 |
| master (U) | **OOS 07-01..07-30 (30 d)** | **+949** | **1.03** | −540 | −5.5k | Jul +949 |
| plain book (market orders) | 04-05..07-30 | +649 | 2.29 | +263 | −5.6k | +1110 / +737 / +58 / +752 |
| blend (B120/60 -> 120/90) | 04-05..07-30 | +357 | 1.74 | +75 | −4.2k | |

- The master step at other k values:
  - k 0.0087: +752 (t 2.06);
  - k 0.028: +657 (t 1.85).
- The gain is entirely in hours 00-05, as it should be.
- Best days: 07-24 +23.8k, 05-13 +19.2k, 05-23 +15.0k. Worst day: −7.0k (06-08).
- Night 40 -> 80 (U80/80): +1319 (t 1.78), but ex5 is only +43 and the worst day doubles to −15.2k.

## Is day 80 still right inside the netted master book? (re-clear, k 0.02, Δ vs U80/40)

| day step | 04-05..07-30 | OOS July |
|---|---|---|
| 60 | −16 (t −0.02), ex5 −821 | +675 (t 0.54) |
| 100 | +90 (t 0.12), ex5 −933 | −938 |
| 120 | +318 (t 0.21), ex5 −1904, worst −54k | −1167 |

The surface is flat around 80, and every move adds tail risk. **Keep day 80.**

Inside the blend (`RHAT_BLEND`, not live), dropping the book leg from 120 to 80 costs −843 to −1118 (t −1.2 to −1.5), so
the blend's 120 is not contradicted.

## Linear proxy, 80/60 − 80/40 (EUR/day, t, ex5, worst day)

| period | K 0.0195 | K 0.03 |
|---|---|---|
| arch 2023 / 2024 | +219 (1.30) / +201 (1.13) | +149 (0.89) / +110 (0.62) |
| r1 | +627 (2.25) | +530 (1.92) |
| r2 | +850 (4.44) | +723 (3.82) |
| **HIST (arch+r1+r2, 1419 d)** | **+488 (t 4.91), ex5 +413, worst −20.0k** | +390 (3.95), ex5 +317 |
| r3 ..04-04 | +916 (2.03) | +747 (1.67) |
| r3 04-05..08-04 | +624 (2.16), ex5 +248 | +551 (1.93) |
| r3 OOS 07-01..08-04 | +534 (0.92), ex5 −463 | +444 (0.77) |
| ALL 1674 d | +532 (5.66), ex5 +465, 40+/16− months | +430 (4.61) |

The proxy's day-size check agrees with the re-clear:
- day 60: R3 −1728 (t −2.92);
- day 100 and 120: positive on R3 only, negative on the archive and r1.

## Verdict: PASS (Tier B; Tier A met but thin)
- Tier B: z = (t_hist 4.91 + t_live 1.94)/√2 = **4.84** ≥ 2.
- Tier A, checked on the 04-05.. re-clear: hist t ≥ 2 holds, live is not worse, and ex5 is +44 > 0. That margin is thin,
  and OOS July ex5 is −540, so treat Tier A as marginal.
- The step is small and Tier B is enough for it. It is positive in all periods of the proxy and in every month of the
  re-clear (June ≈ 0). Tail cost is about −7k on the worst day.

## Exact change (needs the user's explicit OK, not deployed)
- `bot/strategy.py`: `NIGHT_JUMP_MW_PER_Z = 40.0` -> `60.0`. `JUMP_MW_PER_Z` stays `80.0`. The strategy name changes
  `-njump40` -> `-njump60`.
- Rollback: `NIGHT_JUMP_MW_PER_Z = 40.0`.
