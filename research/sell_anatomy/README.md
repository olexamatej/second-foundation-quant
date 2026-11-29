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
