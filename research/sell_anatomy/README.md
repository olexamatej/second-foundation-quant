# sell_anatomy: why we are long on one-sided SELL days, a gate fingerprint, and an asymmetric long cut

Research only. There were no game API calls, no ssh, no refresh.sh and no fetch_curves.py, `bot/` is untouched, and
nothing changed live.

**Verdict: KILL.** No gate-legal fingerprint separates sell days well enough to use: walk-forward AUC on r3 is 0.52–0.54.
The best asymmetric long cut gets Tier B z = 1.09. **No live change is proposed.**

## Data cutoffs
| source | range used |
|---|---|
| `/tmp/sf_r3x/data/r3.csv` (refresh 04:41Z) | settled to **2027-09-22 11:00** |
| `/tmp/sfrefit` rd caches (forecasts, DA, settlement) | to 2027-09-21 |
| released DA curves (`data/sf_shadow` + `data/orders_decode`) | to 2027-09-21 |
| re-clear rows | **2027-04-05..2027-09-08**: 157 full days, limited by own-book log `pnl_vm.jsonl` |
| krejzac mirror (not re-fetched) | complete days 2025-01-01..2027-08-01 |
| archive | 2023-01..2024-12; Ŝ from 2023-07 |

- I rebuilt Ŝ with `prep.py` into `/tmp/sell_anat/base.parquet` and left the shared copy alone. Tilt checks: slope 1.558,
  placebo 0.005.
- Re-clear sanity check: re-clearing OWN reproduces our logged fills with corr 1.0000, mean |Δq| 0.017 MW, and |cp−DA| 0.000.

## Label
krejzac `one_sided_*` is |Σ_h y| / Σ_h |y| ≥ 0.80 over 24 h, with the side given by the sign of Σy. This rule reproduces
**988/988** krejzac labels. Sell-day counts: arch 151/730, r1 53/211, r2 88/480, r3 57/304.

## Anatomy (`anatomy.py`, `out_anatomy.txt`; `reclear.py` rows)
1. **Most of the May–Jun loss came from the book that traded then.** Today's master book does much better on the same
   days. Sell days, re-clear at k 0.02, EUR/day:

   | book | May–Jun (13 d) | Apr–Sep (29 d) |
   |---|---|---|
   | OWN (what traded) | −12.5k | −7.4k |
   | α 0.55 master (as in the task text) | −2.3k | −4.3k |
   | master HEAD 2a9c2b4 (α 0.60, ew5, 8–44 ladder) | **+6.3k** | −2.0k |

   Sell days are still noisy month to month for HEAD: Apr −41.9k, Aug −33.0k, Jun +7.6k, Jul +27.1k.
2. **Which leg is long (r3, linear q_leg·y).**
   - **Ŝ day mean** no longer tells sell days apart. Mean shm is +0.82 on r3 sell days and +1.45 on buy days. Pooled
     history gives −3.9 vs +4.8, and its AUC falls from 0.34 (arch) to 0.50 (r3). This matches the R_res/crowd break
     already found in dayside2/3.
   - **Jump leg.**
     - 11-23..04-04: sell days −23 MW (right side), +40k/d.
     - 04-05..: sell days **+2.6 MW (long)**, −3.5k/d.
   - **Shape leg.**
     - 04-05..: about +1.7 MW, −6.1k/d on sell days and +8.4k/d on buy days.
     - The intraday shape flips on sell days: the 10–15 block runs −11 EUR below the day mean on sell days and +13
       above it on buy days. shape14 follows the buy-day shape.
   - **MM centre.**
     - R̂ − DA is −8.1 on sell days and +3.5 on other days, so the direction is right but small next to the realised
       −54.8.
     - The v2 leg sees −15.9 and the arch leg +9.4. The arch hour bias is −15 every day, so it carries no information
       about sell days.
     - The α·q_live tilt (shape + jump + extra wind) adds +4 to +8 EUR on sell days, so it pushes the centre long.
3. **What drove the realised spread** (krejzac components, sell days, r3).
   - Wind −48, solar −16, load −5, thermal +8, residual +3 EUR/MWh.
   - Wind is the dominant component on 59% of sell days and solar on 25%.
   - The gate counterpart is weak: corr(R_wind, fd_wind) is −0.36 in r3 (−0.21 r1, −0.24 r2) and corr(R_solar, fd_solar)
     is about 0. The solar sell days are not visible at the gate in the provider deviation.

## Fingerprint (`fingerprint.py`, `out_fingerprint.txt`)
**What is new:**
- a one-class sell target using the exact krejzac rule;
- features no dayside study used: D-1 DA level, DA trend (D-1 vs the 7-day mean to D-2), D-1 DA range, D-2
  one-sidedness, trailing 28-day sell rate, announced thermal and its change, per-technology forecaster disagreement,
  weekday and season;
- an asymmetric long-only cut. M1/M2/C3 cut both sides.

**Results:**
- **Univariate AUC.** No feature reaches 0.6 consistently. The most stable across arch/r1/r2/r3 are da_tr
  (0.42/0.42/0.46/0.44), sh2 (≈0.46 everywhere), wind_lvl (0.60/0.53/0.51/0.55) and th (0.56/0.51/0.51/0.60).
- **Walk-forward logistic.** Refit monthly on days before month start − 1 d. OOS AUC:

  | feature set | arch | r1 | r2 | r3 | 04-05.. | OOS 07-01.. |
  |---|---|---|---|---|---|---|
  | all gate, no shm | .56 | .58 | .60 | .52 | .54 | .57 |
  | **pre-registered "cons"**: 14 features with the same side in arch, r1 and r2; r3 not used for selection | .54 | .60 | .62 | **.54** | .56 | .59 |
  | shm only | .65 | .63 | .54 | .50 | .52 | .64 |
  | calendar | .55 | .49 | .58 | .47 | .47 | .42 |

- **"cons" top-tercile flag on r3.** P(sell) is 0.22 against a base rate of 0.19, and P(buy) is 0.15–0.17 against 0.21.

## Fix: cut only the long side on flagged days (`score.py`, `out_score.txt`, `score.csv`)
**Break-even** (`oracle.py`): on HEAD, the buy-side ×0.5 cut gains +29.5k on each true sell day, loses −33.7k on each
buy day and gains +1.6k on mixed days. A perfect oracle would add +5.4k/d. With P(sell|flag) only 3 pp above base, the
result is noise.

Increment over the master book. Proxy is the q_live market book; re-clear runs on HEAD.

| candidate | proxy HIST t (K .0195 / .03) | proxy r3 04-05.. | re-clear 04-05.. | re-clear May–Jun | **OOS 07-01..07-30** | ex5 (re-clear) | verdict |
|---|---|---|---|---|---|---|---|
| cons flag, long q_live ×0.5 (Nq05) | +54/d t 0.41 / t 0.69 | +242 t 1.15 | **+339 t 1.13** | +315 | +30 t 0.24 (3 flagged d) | −158 | KILL: z 1.09, ex5 < 0 |
| cons flag, long q_live ×0 (Nq0) | +64 t 0.24 | +465 t 1.11 | +557 t 0.87 | −5 | +34 | −466 | KILL |
| cons flag, buy cap ×0.5 (Nb05) | (same as above) | | −24 t −0.04 | −738 | −295 | −1011 | KILL |
| cons flag, buy cap 0 (Nb0) | | | −197 | −1621 | −604 | −2136 | KILL |
| all-gate flag, Nq05 / Nb05 | +0 t 0.00 | −112 | −193 / −756 | −1055 / −1622 | +30 / −295 | < 0 | KILL |
| cons, 28-day threshold (post-hoc, Nb05 / Nq05) | −29 t −0.21 | −75 | −582 / −35 | −1530 / −932 | −427 / −762 | < 0 | KILL |

Notes:
- The α 0.55 base (O) gives the same picture: Oq05 +274 t 1.05, OOS July −255.
- The 181-day flag threshold drifts with season, so in r3 the flags fall in Feb–May and there are about 3 per month in
  Jun–Sep. The 28-day post-hoc variant spreads them evenly and is worse.

## Dead (do not retest)
- A sell-day classifier built from D-1 DA level, trend or range, D-2 regime or one-sidedness, trailing sell rate,
  thermal, forecaster disagreement, or calendar. Walk-forward AUC is ≤ 0.54 on r3.
- Asymmetric long cuts, either on the buy-side cap or on the q_live centre, at ×0.5 or ×0, driven by such a flag.

## Where a fix would have to come from
The cost of being long sits in the α·q_live tilts (jump +2.6 MW and shape +1.7 MW on sell days after 04-05) and in the
solar-driven midday inversion, which shape14 cannot see. Both are symmetric bets that pay on buy days, so a sell-only
flag does not work. A real fix would need gate information about the realised wind or solar error (krejzac components),
and we do not have that source.

Run order: `prep.py` (into `/tmp/sell_anat`) → `reclear.py` → `build.py` → `feats.py` → `fingerprint.py` → `score.py`,
`anatomy.py`, `oracle.py`. Scratch files are in `/tmp/sell_anat/`.

## Round 2 PRE-REGISTRATION (written 2026-11-29 ~05:25 UTC, after leak2/fingerprint2 diagnostics, before any round-2 PnL)
- Flag: round-1 `cons` walk-forward P(sell), unchanged features (selected on arch/r1/r2 only) and unchanged threshold
  (p ≥ 2/3 quantile over D-182..D-2). Nothing re-tuned on r3.
- Candidates: `q05` (round-1 long ×0.5, re-scored on fresh data) and **new** `t05` (only the positive part of the tilt legs,
  shape + wind jump (+ HEAD extra wind/load EUR), ×0.5 on flagged days; Ŝ leg untouched).
- Scoring: proxy K 0.0195/0.03 on hist + r3 (replay base to 09-22; logged-net base to 12-09), re-clear k 0.02 on
  04-05..09-21 vs HEAD; OOS 07-01..12-09 (proxy) and 07-01..09-21 (re-clear) shown separately. Tier A / Tier B as in the task.

## Round 2 results (2026-11-29): fresh r3 data to 12-09
**Data.** Mirror `data/mirror/r3.csv` is settled to 2027-12-10 11:00, so the last full day is 12-09. Krejzac days run to
12-11, and the label rule matches 1073/1073 of them. Curves and the `pnl_vm` own-book log end at 09-21. The pre-tilt Ŝ comes from
the **stale `/tmp/sf_r3x` logs** (via prep.py) and ends at 09-22, so after that the proxy uses the logged net as its base book (base B).
Mirror and krejzac disagree on our PnL on 5 of 382 days (for example 04-13: 14.1k vs 0.4k). No VM and no game API were used.

**New compared with round 1:** fresh OOS 07-01..12-09 for the pre-registered `cons` flag, a leg-specific cut (`t05`), a
long-conditional AUC, and placebo, unconditional and dose controls. Nothing from the round-1 dead list was retested as a new idea.

### Leak (mirror team.pnl_eur on sell days, EUR/day) — `out_leak2.txt`
| window | n | us | Els | Meow |
|---|---|---|---|---|
| r3 all 11-23..12-09 | 70 | +4,390 (t 0.51) | +12.1k | +8.9k |
| Nov–Apr | 26 | −10,186 | | |
| May–Jun | 13 | −12,501 | +52,272 | −1,245 |
| Jul–Sep22 | 14 | +19,966 | −6.8k | |
| Sep23–Dec09 | 13 | +36,375 | −22.2k | +18.1k |
| **OOS 07-01..12-09** | 27 | **+27,867 (t 1.38)** | −14,219 | +8,107 |

**The leak reversed out of sample.** Our short share on sell days rose from 0.38 in May–Jun to 0.56 OOS. The one-sided-day hit
rate OOS is similar across teams: us 0.58, Els 0.58, Meow 0.60.
Leg anatomy on sell days (linear q_leg·y):
- May–Jun: shape −6.4k (+1.3 MW), jump −4.8k (+4.9 MW), rest −1.3k.
- OOS: shape −1.1k, jump +3.6k (−1.3 MW), rest (Ŝ + MM) +25.4k (−20.4 MW).

Realised drivers on r3 sell days were wind −51.6, solar −13.9 and load −4.0 EUR/MWh. Wind was dominant on 77% of those days. At gate time,
the provider-mean wind deviation correlates +0.34 with the realised wind component at day level; for solar the correlation is about 0.

### Fingerprint (walk-forward, `cons`, sell vs all) — `out_fingerprint2.txt`
| arch | r1 | r2 | r3 | May–Jun | OOS 07-01..09-22 | OOS 09-23.. | OOS 07-01..12-09 |
|---|---|---|---|---|---|---|---|
| .544 | .601 | .617 | .564 | .527 | .588 | .647 | **.617** (162 d, 27 sells) |

- **Flag hit rate OOS:** the flag fired on 22 days. P(sell|flag) = .273 vs a base rate of .167; P(buy|flag) = .091 vs .173.
- **Sell vs buy AUC:** .634 OOS.
- **Long-conditional AUC** (P(sell) given the gate book is long): unstable (r2 .680, r3 .534, OOS .399). The flag ranks sell days in general,
  but it does not pick out the days on which our long position is wrong.

### Scores (increment over HEAD 2a9c2b4) — `out_score2.txt`
| candidate | proxy hist K.0195 | proxy r3 | proxy OOS 07-01..12-09 (B) | re-clear 04-05..09-21 | re-clear OOS 07-01..09-21 | verdict |
|---|---|---|---|---|---|---|
| Nq05 (long ×0.5) | +54 t0.41 ex5 −77 | −45 t−0.22 | −29 t−0.19 | +314 t1.13 ex5 −145 | +133 t1.02 | KILL (z 1.09) |
| **Nt05** (positive tilt legs ×0.5) | +188 t1.32 ex5 +46 (K.03: +227 t1.60) | −14 t−0.09 | +217 t2.12 ex5 +10 | +435 t1.33 ex5 −157 | +125 t1.66 | WATCH, near miss (Tier A FAIL, z 1.87) |
| Nb05 (buy cap ×0.5) | – | – | – | −22 t−0.04 ex5 −931 | – | KILL |

- **Nt05 robustness:** the re-clear result holds at k 0.0087 / 0.028 (+422 / +445).
- **Controls for Nt05 (not candidates):**
  - Placebo flag shifted by D-7: re-clear −201 (t −0.35), proxy hist −128.
  - Unconditional (every day): proxy hist −572 (t −1.49); re-clear +796 (t 0.36, ex5 −1761).
  - Dose ×0 on flagged days: re-clear +749 (t 1.02, ex5 −507).
  - Reading: the flag carries the effect, since the placebo is negative. Halving is about the right dose.
- **Oracle:** to break even on its own, Nt05 needs about +24.3k on each flagged sell day vs −26.6k on each flagged buy day.

**Verdict.** No live change. The sell-day leak behind this task was a May–Jun episode, and it reversed OOS. Nt05 is the
best fix found. It passes the fresh-data proxy (t 2.12), but it fails Tier A (hist t 1.32, re-clear ex-top-5 < 0) and Tier B (z 1.87).
Keep it on the watch list and re-score it when curves past 09-21 exist. Any deployment needs the user's explicit OK.

Round-2 run order: `/tmp/sell_anat2/prep.py` (round-1 prep on the stale `/tmp/sf_r3x` logs) → `build2.py` → `leak2.py` →
`feats2.py` → `fingerprint2.py` → `reclear2.py` → `score2.py`. Scratch files are in `/tmp/sell_anat2/`.
