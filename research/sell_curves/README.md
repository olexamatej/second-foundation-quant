# sell_curves: do released DA curve shapes predict one-sided SELL days?

Research only. There were no game API calls and no ssh, and nothing under `bot/` was touched. **No live change is proposed.**

**Verdict: KILL. None of the 6 candidates passes Tier A, and none passes Tier B with matching signs.**
- The one strong curve feature, cheap0, measures renewables. It is not new information from the curves:
  - cheap0 is the share of supply offered at ≤0 EUR at D-1's clearing.
  - Its corr with D-1's gate-known (W+S)/L forecast share is 0.98–1.00 in every era.
- cheap0 works on history: proxy t 5.5, and 4 of 4 hist sub-eras are positive.
- It loses on the re-clear of the current book, 04-05..07-30: −3.6k/d (t −1.8).
- It does not help the May–Jun SELL days.

## What is new in this angle (vs dayside*, opp180*)
None of the 22 dayside kills or the opp180 work used the curves themselves. This study builds features from the released
curves of D-1 and D-2:
- **slope at clearing:** price move per ±100 MW and ±500 MW of price-taker shift;
- **convexity:** up500 − dn500;
- **cheap-supply depth:** share of supply offered at ≤0 EUR (cheap0) and at ≤cp−30 (cheap30);
- **headroom:** S(cp+50) − cq;
- **demand elasticity:** D(cp−50) − D(cp+50);
- **clearing price and volume.**

Each feature enters both raw and as a trailing-60-curve-day z-score. The study also asks whether curve slope predicts our own DA impact.

## Data and cutoffs
- **Curves:**
  - 2023-24 archive: `data/history/.../day_ahead_curves`;
  - released JSONs 2025-05-16 onward. The features use curve days up to **2027-08-31**. Curves for 2025-01-01..05-15 are missing.
- **Gate legality:** the curve file for day X is served from the round that clears X, at X−1 12:00. The file's
  `as_of_simulated_at` is the fetch time, not the release time. For target day D (gate D−1 12:00), the study therefore uses only X = D−1 and D−2.
- **Spreads:** `/tmp/sf_r3x/data/r3.csv`, settled to **2027-09-21 23:00**, plus the archive, r1 and r2 (1722 days).
- **Ŝ:** `prep.py` re-run into `/tmp/sell_curves/base.parquet`. Tilt checks: slope 1.558, placebo 0.005. Before 2025-07-31, Ŝ comes from `data/dayside3_cap/hourly.parquet`.
- **SELL label:** krejzac `regime == one_sided_sell` (2025-01..2027-09-15). Archive proxy: ≥17 negative hours and a 24 h mean ≤ −16. This proxy agrees with krejzac on 89.6 % of 2025+ days.
- **Re-clear:**
  - released curves with our logged VM book stripped (`pnl_vm.jsonl`);
  - sanity check: own re-clear vs logged fill corr 1.0000, cp vs DA mean |Δ| 0.000;
  - primary window 04-05..07-30 (117 d);
  - OOS 07-01..07-30 (30 d);
  - extra OOS 07-31..09-15 (47 d, from curves fetched by others after 07-30).

## Master book replayed
- `q_live` = 0.641·Ŝ + 2·shape14 + 80·z·w(h) in day hours and 40·z at night.
- It is executed as the unified R̂ MM: HEAD ladder `ew5-nel-8-44` (M 8..44, α 0.60, +25/+12 EUR/z in night/evening hours).
- Two approximations:
  - the R̂ bias is the 14-day causal hour bias from the reclear tool, not EWMA-5d;
  - the load_f2 midnight jump is omitted.

  Both are the same in the base and the candidate.

## Signal screen (`screen.py`, `out_screen.txt`): y_D (mean spread 06-23) ~ shm + feature(D−1), per 1 sd
| feature | hist 23-07..24 | r2 | r3 all | r3 May–Jun | r3 07-01.. | AUC→SELL hist / r3 May–Jun |
|---|---|---|---|---|---|---|
| cheap0 z | −5.1 (t −3.1) | −5.2 (t −2.7) | −2.3 (t −0.8) | **+5.4 (t +0.8)** | −7.2 (t −1.2) | 0.64 / **0.42** |
| sl100 z | +1.4 (t 0.8) | +0.1 | +5.4 (t 1.8) | −4.2 | +13.1 (t 2.3) | 0.48 / 0.54 |
| sl500 z | +1.3 | −0.8 | +5.5 (t 1.8) | −5.6 | +15.2 (t 2.7) | 0.48 / 0.55 |
| asym500 | +2.4 (t 1.5) | +4.0 (t 2.2) | +1.3 | +1.4 | +7.8 | 0.52 / 0.54 |
| cp z | +3.7 (t 2.2) | +2.8 (t 1.4) | +0.6 | −5.6 | +7.8 | 0.40 / 0.56 |
| head50, delast50, cq, cheap30 | \|t\| ≤ 1.8, no consistent sign | | | | | ~0.5 |

- **Curves are weakly persistent day to day.** The corr of X = D with X = D−1 is 0.23 for sl100 and 0.27 for sl500, but 0.43 for cheap0 and 0.90 for delast50.
- **Do SELL days follow particular curve shapes? No.**
  - The only feature with AUC ≠ 0.5 is cheap0, at 0.64 hist and 0.55 r2.
  - In r3 May–Jun it is 0.42, pointing the wrong way.
- **cheap0 is renewables** (`control.py`, `out_control.txt`).
  - Its corr with the D−1 (W+S)/L forecast share is 0.98–1.00.
  - With ren_D and ren_D1 in the regression, cheap0 has t −1.0 (hist) and −0.8 (r2).
  - The underlying fact is that a high-renewables D−1 lowers y_D beyond shm (ren_D1 t −3.0 hist, −2.5 r2). This lags the renewables share by one day, whereas dayside3_wind used the same-day share.
  - The effect is not present in r3: −0.5 overall, and +1.4 over 04-05..06-30.

## Own impact (`reclear.py`)
Our DA impact per 100 MW of net fill:
- correlates with **same-day** curve slope: Pearson 0.66, Spearman 0.40 (n 2531 h);
- does **not** correlate with the gate-legal D−1 slope: 0.04 hourly, 0.00 daily.

The slope does not persist, so prior curves cannot predict our impact.

## Scoring (increment over the master book)
- **Proxy:** `proxy.py`, K 0.0195 (K 0.03 within about 5 %). Only days with a D−1 curve are scored. HIST = arch + r1 (from 05-16) + r2.
- **Re-clear:** k 0.02 (k 0.0087 and 0.028 change mean values by at most 0.6k).
- dq = −c·clip(x, −2, 2) on q_live.

| candidate | hist €/d (t) | hist ex5 | R3 all proxy | re-clear 04-05..07-30 | OOS 07-01..07-30 | extra 07-31..09-15 | SELL days May–Jun (re-clear) | verdict |
|---|---|---|---|---|---|---|---|---|
| cheap0 z, c 20, 06-23 | +2355 (5.49) | +1980 | +364 (0.40) | −3551 (t −1.81) | −3274 (−1.13) | +4173 (2.22) | −335 | KILL: live worse; hist+/live− |
| cheap0 z, c 40, 06-23 | +4397 (5.15) | +3651 | +326 (0.18) | −9625 (t −2.42) | −8166 (−1.40) | +8667 (2.32) | −9486 | KILL |
| cheap0 z, c 20, 24 h | +3092 (6.30) | +2658 | +1006 (0.98) | −2220 (t −1.03) | −1316 (−0.34) | +3882 (2.21) | +1608 | KILL: live worse |
| cheap0 D−1 minus D−2, c 20 | +1120 (2.47) | +813 | +1909 (1.61) | −2240 (t −0.84) | −3269 (−0.91) | +2670 (0.71) | −5790 | KILL |
| sl500 z, c 20 (follows the r3-July screen) | −319 (−0.85) | −589 | +1468 (1.41) | −2075 (t −1.11) | −289 (−0.09) | +8244 (2.22) | +6953 | KILL: hist negative |
| SLOPE sizing α·(1 − 0.15·sl100 z) | n/a (impact-only, fixed-K proxy cannot score it) | | | +70 (t 0.11) | +91 (0.08) | −2127 (−2.70) | −528 | KILL |

- Plugging the cheap0 c20 numbers into the Tier B formula gives (5.49 − 1.81)/√2 = 2.60.
- The signs are opposite, though: the history t is positive and the live re-clear t is negative. The dayside synthesis
  reads this pattern as a regime break, not support.
- April, May, June and July are each negative on the re-clear. The 07-31..09-15 rebound alone is not grounds to deploy.

## Recommendation
- **Drop curve shape as a day-direction signal for SELL days.** Curve shape carries no gate-legal SELL-day information
  beyond D−1 renewables, and that renewables effect has broken in r3.
- **Do not retest** cheap0 / ren_D1 day tilts, curve-slope sizing, or D−1-slope impact prediction.
- **Still open:** same-day slope does explain our impact (corr 0.66), but it is not known at the gate.

## Files
- `feats.py`: features per curve hour and day.
- `common.py`: hourly frame.
- `screen.py`, `control.py`: signal tests.
- `proxy.py`: linear proxy.
- `reclear.py`: curve re-clear and impact.
- `out_*.txt`: outputs.
- Intermediate data: `/tmp/sell_curves/` (not committed).

Run order:

```
feats → screen → control → proxy → reclear
```

Run every script with `.venv/bin/python -I`.

---

# Round 2 (2026-11-29 ~05:30 UTC): leak re-measured to 12-11, curve-implied DA move

**Verdict: KILL. All 4 pre-registered candidates fail Tier A and Tier B. No live change is proposed.**
The main finding is a mechanism: released curves forecast tomorrow's DA very well, but the R̂ MM ladder already trades
against the realised DA, so a DA forecast cannot add to the book.
The May–Jun SELL-day leak was mostly a property of the book that traded then. It reversed from July onward.

## Data cutoffs
| source | range |
|---|---|
| `data/mirror/r3.csv` (krejzac mirror) | delivery 2026-11-23..2027-12-11, settled to 12-09 in the hourly frame |
| `data/krejzac/days` | complete days 2025-01-01..**2027-12-11** (1075) |
| curves (`data/sf_shadow` + `data/orders_decode` + 2023-24 archive) | to **2027-09-21**, so curve features exist for target days to 09-22 only |
| pre-tilt Ŝ (`prep2.py` → `/tmp/sell_curves2/base.parquet`) | the stale VM log `/tmp/sf_r3x/fresh/shat_all.jsonl` (to 09-23, used only for pre-tilt Ŝ history) plus local `runs/live/shat_final.jsonl` (04-05..12-20), identical on the 4008 overlapping hours. Tilt check: slope 1.560 / 1.561 / 1.559 (all, ≤09-23, after) |
| D̂ log | `runs/live/v2rd_dhat.jsonl` snapshot |
| re-clear | 2027-04-05..09-21 (170 full days), own book from `pnl_vm.jsonl`. Own re-clear vs logged fill corr 1.0000, mean \|Δ\| 0.029 MW, cp vs DA 0.000 |

No VM, no ssh, no game API and no network calls. All data came from local files.

## 0. Leak re-measured (`leak.py`, `out2_leak.txt`)
- The label rule |Σy|/Σ|y| ≥ 0.8 reproduces krejzac on 1075/1075 days.
- In the table, "side right" means the sign of implied_avg_mw matches the side of the day.

| SELL days | n | us €/d (t) | Els | Meow | side right us / Els / Meow | us implied MW |
|---|---|---|---|---|---|---|
| r1 | 53 | +7593 (3.4) | +11893 | +8345 | 0.68 / 0.74 / 0.66 | −5.9 |
| r2 | 88 | +7393 (1.5) | +12397 | −645 | 0.56 / 0.58 / 0.51 | −4.0 |
| r3 ..04-04 | 26 | −10334 (−1.4) | +11093 | +15306 | 0.54 / 0.46 / 0.58 | +6.3 |
| r3 May–Jun | 13 | **−12501** (−1.3) | +52272 | −1245 | 0.31 / 0.77 / 0.62 | +6.8 |
| r3 Jul–Sep | 18 | +29386 (1.3) | −14875 | +3263 | 0.67 / 0.33 / 0.56 | −22.9 |
| r3 Oct–12-11 | 10 | +32620 (0.8) | −14049 | +15338 | 0.50 / 0.40 / 0.40 | −15.6 |
| **r3 07-01..12-11** | 28 | **+30541** (1.6) | −14580 | +7575 | 0.61 / 0.36 / 0.50 | −20.3 |
| r3 all | 71 | +5721 (0.7) | +11590 | +8670 | 0.51 / 0.51 / 0.56 | −4.4 |

- The leak does not persist out of sample. From 07-01 we beat Els on SELL days by +45k/d, while Els lost on them.
- **Re-clear of today's master book (k 0.02):**
  - May–Jun SELL days: **+8227 €/d**, against −12501 logged.
  - All 31 SELL days 04-05..09-21: +13090, against +3189 logged.
  - The current book has already closed most of the gap.

## 1. What is new in this angle
Round 1 used curve *shape* in isolation: slope, cheap-supply depth, headroom and elasticity. This round combines the curve
with the gate forecast change.
- Take D−1's released curve for hour h.
- Shift supply by ΔWind+ΔSolar (variant B also adds ΔThermal_announced) and demand by ΔLoad. Each Δ is the provider-mean
  gate forecast of D minus that of D−1.
- Re-clear the shifted curve. impA_h = cp_implied − cp(D−1,h) is the curve-implied DA move, which accounts for merit-order
  steepness at the actual size of tomorrow's net-load shift.
- Split impA into a linear part (lin = sl100 × Δnet / 100) and a nonlinear part (nonlin = impA − lin).

It is gate-legal: X = D−1 curves are served at the D−2 12:00 round, and both forecasts are known by D−1 12:00. Script: `feats2.py`.

**It is a very good DA forecaster** (`screen2.py`, `dhat2.py`):
- corr(DA_D − cp_{D−1}, impA) is +0.93 in hist, r1, r2 and r3, with slope 1.03–1.15.
- In r3, DA MAE is **5.0 EUR/MWh with cpimp versus 36.0 with our logged D̂** (r2: 8.0 vs 22.3).
- **It still adds nothing to the spread beyond Ŝ.** In y ~ S + (D̂ − cpimp), b_gap is +0.03 (t 0.8) in r2 hourly and −0.02 (t −1.0) in r3.
  - The book uses Ŝ for the size and the R̂ MM ladder for limits, and the ladder already conditions on the realised DA clearing.
  - Knowing DA in advance is therefore redundant. Only RT-side information could help.

## 2. Screen: y_D (mean 06–23) ~ shm + x, coefficient per 1 sd (t)
| x | hist 23-07..24 | r1+r2 | r3 ..09-22 | r3 May–Jun | r3 07-01..09-22 | SELL AUC hist / May–Jun / OOS |
|---|---|---|---|---|---|---|
| impB_z | −3.7 (−2.3) | +1.0 (0.5) | +0.7 (0.3) | +7.0 (1.1) | +0.3 (0.1) | 0.46 / 0.62 / 0.45 |
| impA hourly (y_h ~ S_h + x_h) | −3.2 (−6.0) | −0.1 (−0.2) | −0.4 (−0.5) | | | |
| nonlin_z | −3.1 (−1.9) | +2.4 (1.3) | +6.2 (2.2) | +3.3 (0.5) | −4.4 (−0.8) | 0.46 / 0.50 / 0.51 |

The archive effect is a zero-team artefact: archive curves contain no other teams. It is gone once the field trades (r1 onward).
SELL days do not follow any particular curve-implied move (AUC 0.40–0.62, unstable sign).

## 3. Scoring: increment over the master book, 20 MW/sd tilts on 06–23
Proxy: `proxy2.py`, HIST = arch 23-07..24 + r1 (05-17..) + r2, R3 to 09-22. Re-clear: `reclear2.py`, unified R̂ MM `ew5-nel-8-44`, α 0.60.

| cand | proxy HIST €/d (t), K .0195 | K .03 | proxy R3 ..09-22 | proxy OOS 07-01..09-22 | re-clear 04-05..09-21 (k .02) | re-clear OOS 07-01..09-21 | re-clear May–Jun SELL | verdict |
|---|---|---|---|---|---|---|---|---|
| P1 day impB_z, short when high | −35 (−0.08) | −143 (−0.33) | −838 (−0.87) | −685 (−0.43) | **−3324 (−2.22)**, ex5 −4838 | −1132 (−0.57) | −15224 | KILL |
| P2 hourly impA/29 | −249 (−0.68) | −347 (−0.95) | −106 (−0.20) | −44 (−0.06) | −896 (−1.05) | −18 (−0.01) | −5401 | KILL |
| P3 = P1 short-only (SELL fix) | −328 (−1.01) | −382 (−1.18) | −770 (−1.27) | −1036 (−1.01) | −1943 (−1.80) | −1159 (−0.81) | +1583 | KILL (helps SELL days, loses more elsewhere) |
| C1 nonlin_z, + (control) | −83 (−0.22) | −125 (−0.33) | +874 (1.01) | −811 (−0.49) | −899 (−0.58) | −2353 (−0.87) | +994 | KILL |

- k 0.0087 and 0.028 change the re-clear means by ≤ 0.1k.
- Tier B z, using the hist proxy t and the re-clear t:
  - P1: −1.63
  - P2: −1.22
  - P3: −1.99
  - C1: −0.57
- The proxy OOS cannot reach 12-11, because the features need curves and the curves end 09-21.

## Recommendation
- No live change.
- Stop treating SELL days as a direction leak to fix:
  - Under today's master the re-clear is +8.2k/d on the May–Jun SELL days.
  - Logged live is +30.5k/d on 28 SELL days from 07-01 to 12-11.
- Do not retest:
  - the curve-implied DA move as a spread/day tilt;
  - a curve-implied DA forecast as a D̂ replacement. It is a far better DA forecast (MAE 5 vs 36), but the MM ladder makes it redundant.
- Still open, low EV: use cpimp only where the book prices against D̂, i.e. any remaining D̂-based ladder path. Master uses R̂ MM on all products, so there is nothing to wire today.

Run order for round 2:

```
leak → prep2 → feats2 → screen2 → dhat2 → proxy2 → reclear2
```

Use `.venv/bin/python -I` for every script. Outputs are in `out2_*.txt`. Intermediate files are in `/tmp/sell_curves2/` (not committed).
