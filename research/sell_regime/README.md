# sell_regime: are one-sided sell days persistent, and can a regime-state flag cut the sell-day leak?

Read-only. No ssh, no refresh.sh, no fetch_curves.py, no game API calls, `bot/` untouched. The only network use was
`research/krejzac/fetch.py` (GET to sf.krejzac.cz), which extended the mirror to 2027-09-13.

**Verdict: no fix found. All 12 pre-registered candidates fail. Two meet the Tier B z arithmetic (S1-A3 z 2.52,
S1-A2 z 2.01), but both have a live t of about 0, negative ex-top-5 in every live window and negative fresh results.
No live change is proposed.** In r3, one-sided sell days are not persistent at any gate-legal lag.

## What is new here (versus dayside*, lead180_trend, krejzac/persist_gate)
Earlier work killed:
- day-direction forecasts from Ŝ and fundamentals (shm, nlr, leader copy, em010, dda, wind revision);
- trailing spread momentum (lead180_trend: r2/r3 ac1 0.06);
- MOM20 month-regime follow (lead180_luck, z 1.35);
- a trailing direction-persistence gate on our own PnL (krejzac/persist_gate).

This study tests the **day-label state itself**:
- counts of one-sided sell and buy days over trailing 3 and 7 days (S1, S2);
- sell-run lengths;
- seasonality and after-spike and after-windy-week conditionals;
- a walk-forward 3-state HMM on daily one-sidedness (S4).

It turns these into a long-size cut or a ±20 MW day tilt. S3 (sign of the trailing 7-day mean spread) is the
momentum control. Treat S3 as a re-check, not a new idea.

## Data cutoff
| input | covers |
|---|---|
| r3 CSV snapshot (`/tmp/sf_r3x/data/r3.csv`, copied to `/tmp/sell_regime/r3_snap.csv`) | settled to 2027-09-22 12:00 |
| analysis cutoff, frozen at `END = 2027-09-15` | pre-tilt Ŝ (`prep_base.py`, run into `/tmp/sell_regime/base.parquet`) ends 2027-09-15 11:00 |
| linear proxy | 1,715 days, 2023-01-02..2027-09-14 (2023-24 archive, r1, r2, r3) |
| curve re-clear | released curves in `data/sf_shadow/curves`, own book from VM `pnl_vm.jsonl`, 163 full days 2027-04-05..09-14 |

Re-clear windows:
- **scored live**: 04-05..07-30 (117 d);
- **true OOS**: 07-01..07-30 (30 d), shown separately;
- **fresh**: 07-31..09-14 (46 d). The curves on disk now reach 09-15.

Re-clear sanity check: OWN re-clear against logged fills gives corr 1.0000, mean |Δ| 0.025 MW, and clearing price vs DA
mean |Δ| 0.000.

The regime label uses the krejzac definition. It reproduces 988/988 mirror labels:
- r = Σ_h spread / Σ_h |spread| over 24 h;
- sell if r ≤ −0.8, buy if r ≥ 0.8, otherwise mixed.

Every feature for day D uses realised days up to D-2 only.

## 1. Persistence diagnostics (`diag.py` → `out_diag.txt`)
| | HIST (2023..r2, 1421 d) | R3 (296 d) |
|---|---|---|
| base P(sell) | 0.21 | 0.19 |
| P(sell \| sell at D-2) | 0.23 | 0.21 |
| P(sell \| ≥1 sell in D-4..D-2) | 0.26 | 0.18 |
| P(sell \| ≥2 sells in D-4..D-2) | 0.29 | 0.18 |
| P(sell \| 7d mean spread < −10) | 0.23 | 0.23 |
| P(sell \| spike at D-2) | 0.25 | 0.25 |
| corr(sell_D, nsell3) | +0.13 | −0.01 |
| autocorr of day r, lag 1 (not gate-legal) / lag 2 | +0.21 / +0.09 | +0.09 / −0.01 |
| mean sell-run length (iid) | 1.52 (1.26) | 1.30 (1.23) |

- **Clustering existed before the game rounds and is gone in the live rounds.** The archive and r1 show it (lag-1 autocorr of r 0.26–0.30; arch24 P(sell | ≥2 recent sells) 0.41 against 0.21).
- In r2 it drops to 0.07, and in r3 to 0.04–0.11.
- The lag-1 autocorrelation is not usable anyway, because the gate only sees D-2. At lag 2, r3 shows −0.01.
- **No seasonality.** The same month flips across years, e.g. May 0.13 / 0.48 / 0.29 / 0.16 / 0.13.
- Windy weeks: 0.22 vs base 0.21 in HIST and 0.21 vs 0.19 in R3, i.e. nothing. The spike condition gives about +0.05 in both eras, on small n.
- May–Jun 2027 had a sell rate of 0.13 and 0.30, so the 13 leak days are not an unusual cluster.

## 2. Flag precision (`flags.py` → `out_flags.txt`)
Pre-registered flags:
- **S1**: nsell3 ≥ 1 (buy mirror nbuy3 ≥ 1).
- **S2**: nsell7 ≥ 3.
- **S3**: ms7 < 0 / > 0.
- **S4**: HMM with 3 Gaussian states on r, refit every 30 days on data up to D-2 (min 180 d), forecast filtered(D-2)·A².
  - As registered, the rule P(low state) > 0.5 never fires: max P is 0.37 because the states are barely persistent.
  - Amended before any PnL was scored: a standardised (p_sell − p_buy) above +1 or below −1 SD, using expanding stats.
  - Even then it fires on 0 sell days in r3 and on 2 % of r3 days as a buy flag. It cannot be scored live.

P(sell | sell flag) in R3, against the 0.19 base: S1 0.18, S2 0.18, S3 0.21. **The flags carry no information in r3.**
HIST: S1 0.26, S2 0.25, S3 0.22, S4 0.25.

## 3. Scoring: increment over master (`eval_proxy.py`, `reclear.py`)
The base is the master book as replayed in reclear3_nightjump: day q = 0.641Ŝ + 2·shape14 + 80·z·w, night q = 40·z,
clip ±180, executed as the R̂ convex MM ladder at R̂ + 0.55·q (1dc4ceb module). An alpha 0.60 side check gives the same
signs.

Action applied on flagged days, to all 24 h of q_live:
- **A1**: long cut, q → 0.5q where q > 0.
- **A2**: q − 20 MW.
- **A3**: symmetric, −20 MW on sell flags and +20 MW on buy flags.

Results are in EUR/day. Proxy at K 0.0195 (K 0.03 has the same signs, see `out_proxy.txt`). Re-clear at k 0.02
(0.0087 and 0.028 have the same signs).

| cand | proxy HIST t | proxy R3 all | re-clear live 04-05..07-30 | t | ex5 | OOS July | fresh 07-31..09-14 | z | verdict |
|---|---|---|---|---|---|---|---|---|---|
| S1-A1 | +51 (0.19) | −982 (−1.47) | +320 | 0.32 | −1237 | +515 | +332 | 0.36 | KILL |
| S1-A2 | +954 (2.91) | −521 | −101 | −0.07 | −1983 | +2046 | −1023 | 2.01 | KILL: live sign negative, ex5 < 0 |
| **S1-A3** | **+1266 (3.51)** | −307 | **+79** | **0.06** | −1674 | +3973 | −1198 | **2.52** | FAIL: z comes from hist alone, see below |
| S2-A1 | −235 (−1.04) | −104 | +783 | 1.30 | −211 | +110 | −645 | 0.18 | KILL, signs flip |
| S2-A2 | +459 (1.92) | +277 | +553 | 0.68 | −728 | −469 | −17 | 1.84 | KILL |
| S2-A3 | +260 (0.86) | +450 | +1653 | 1.47 | −59 | +3079 | −17 | 1.65 | KILL |
| S3-A1 | −366 (−1.28) | +54 | +616 | 0.70 | −958 | −113 | +3852 | −0.41 | KILL, signs flip |
| S3-A2 | +631 (1.83) | +228 | +265 | 0.20 | −1601 | +52 | −6 | 1.44 | KILL |
| S3-A3 | +733 (1.61) | +522 | +1242 | 0.70 | −949 | +2115 | −1675 | 1.63 | KILL |
| S4-A1/A2/A3 | +63 / +343 / +742 (0.37 / 1.65 / 2.72) | 0 / 0 / +321 | 0 (no flags) | – | – | 0 | 0 | ≤1.92 | KILL: no flags after 04-05 |
| ORACLE-A1 (realised label, bound) | +1824 (9.6) | +2448 | +1995 | 2.96 | +691 | +454 | +5347 | | ceiling |
| ORACLE-A3 (bound) | +9384 (27.8) | +10693 | +8859 | 6.99 | +6903 | +7759 | +7129 | | ceiling |

**Why S1-A3 is not a pass despite z 2.52:**
- Live t is +0.06 (alpha 0.60: −0.01; k 0.028: −0.00). Ex5 is negative in every live window. Fresh 07-31..09-14 is
  −1198 (t −0.68), and the r3 proxy is −307 (t −0.32).
- All of its hist t comes from arch24 (t 4.10). arch23 is +18, r2 +821 (t 1.38) and r3..04-04 +94.
- It does not touch the leak: on realised sell days in 04-05..07-30 it adds only +517/d, because the flag precision equals
  the base rate.
- This is the dayside pattern again ("hist +, live ~0/−"), for a mechanism that §1 measures as absent in r3.
- The z gate would be met with a live contribution of zero. A 12-cell grid makes one such hit likely: the best of 12
  hist t-stats ≈ 2.9 under a weak common signal.

**Ceiling:** a perfect day label with only ±20 MW would be worth +8.9k/d, and a long cut alone +2.0k/d. The leak is
real money, but trailing regime state carries none of that information in r3.

## Takeaways
1. One-sided sell days are memoryless at the gate horizon in r3: lag-2 autocorr of r is −0.01, and P(sell | any state)
   stays at the base rate within ±0.03. Archive-era clustering (arch24) does not survive into the game rounds.
2. Do not re-test trailing one-sided counts, ms7/r7 sign, sell-run, spike, windy-week or HMM regime flags as day tilts
   or long cuts. Any information about the day label has to come from same-day forecasts, not from the realised past.
3. The A1 long cut is the "right" shape for the leak (positive on sell days, small elsewhere), but it needs a flag with
   precision well above 0.19. The oracle bound on A1 is +2.0k/d.

## Files
| file | purpose |
|---|---|
| `prep_base.py` | copy of reclear3_nightjump/prep_base.py writing to `/tmp/sell_regime/base.parquet` |
| `common.py` | hourly frame, regime labels, D-2 features |
| `diag.py` | → `out_diag.txt` |
| `flags.py` | → `out_flags.txt` (pre-registered flags, walk-forward HMM) |
| `eval_proxy.py` | → `out_proxy.txt` |
| `reclear.py` | → `out_reclear.txt` |

Run from the repo root with `.venv/bin/python -I research/sell_regime/<x>.py`, in the order prep_base, diag, flags,
eval_proxy, reclear.

---

# v2 refresh (2026-11-29, data to 2027-12-10): frozen grid on unseen days, current master book

Read-only: no VM, no ssh, no game API. Inputs: `data/mirror/r3.csv` (krejzac mirror, settled to 2027-12-10 11:00,
full days to 12-09), `data/krejzac/days/*.json` (to 2027-12-11), curves `data/orders_decode` + `data/sf_shadow` (to
09-21), own books `/tmp/sf_r3x/fresh/pnl_vm.jsonl` (to 09-21), outlook `/tmp/sfrefit/rd_*.json`. Pre-tilt Ŝ is only in
the stale `/tmp/sell_regime/base.parquet` (from `/tmp/sf_r3x` logs, ends 2027-09-15 11:00). It is used for the HIST
model book and the re-clear only, never for r3 proxy scoring after 09-14.

**What is new versus v1:**
1. **Unseen window.** The v1 grid was frozen in d16d691 on data before 2027-09-15. 09-15..12-10 (86 days) is true OOS
   for all 12 cells.
2. **Current master as base.** The r3 proxy base is our actual filled net `q_us`, i.e. the real live book (2a9c2b4
   `ew5-nel-8-44` α 0.60 since 09-11). The re-clear uses the master module (`bot/strategy_rhat_mm.py` @ HEAD, which
   equals 2a9c2b4) with the NEW ladder from `audit_2a9c2b4/h2h.py`. v1 used 1dc4ceb α 0.55.
3. **One new pre-registered cell family, S5.** The sell flag is "max|spread| at D-2 above the expanding 90th
   percentile". It was the only v1 conditional with the same sign in HIST and R3 (+0.05). Actions A1 and A2. It was
   registered in `common2.flags` before any scoring.

## 1. The leak, re-measured on all r3 (krejzac days, EUR/day)
| window | sell days | us | Els | Meow | our avg MW | side right us / Els / Meow |
|---|---|---|---|---|---|---|
| May–Jun 2027 | 13 | **−12,501** | +52,272 | −1,245 | +6.8 | 0.31 / 0.77 / 0.62 |
| r3 ..04-04 | 26 | −10,334 | +11,093 | +15,306 | +6.3 | 0.54 / 0.46 / 0.58 |
| 04-05..06-30 | 17 | −10,604 | +55,452 | +322 | +5.5 | 0.29 / 0.82 / 0.65 |
| 07-01..09-14 | 13 | +6,421 | −11,535 | −8,336 | −5.8 | 0.54 / 0.38 / 0.54 |
| **unseen 09-15..12-11** | 15 | **+51,445** | −17,220 | +21,365 | **−32.8** | 0.67 / 0.33 / 0.47 |
| R3 all | 71 | +5,721 | +11,590 | +8,670 | −4.4 | 0.51 / 0.51 / 0.56 |

The leak is real up to 06-30. It is not present after 07-01, and since 09-15 (current master) we are net short on sell
days and lead the field there. Over all r3 we trail Els on sell days by 5.9k/d, not by 64.8k/d. Months are noisy:
sell-day n per month is 2–9, e.g. Nov 2027 −12.9k on 5 days, Dec +128.5k on 3.

## 2. Persistence on the unseen window (`diag2.py` → `out_diag2.txt`)
| | HIST | R3 ..09-14 | R3 unseen 09-15.. |
|---|---|---|---|
| P(sell) | 0.21 | 0.19 | 0.16 |
| P(sell \| sell at D-2) | 0.23 | 0.21 | 0.27 (n small) |
| P(sell \| nsell3 ≥ 1 / ≥ 2) | 0.26 / 0.29 | 0.18 / 0.18 | 0.20 / 0.12 |
| P(sell \| ms7 < 0) | 0.22 | 0.21 | 0.18 |
| ac(r) lag 2 / lag 7 | +0.09 / +0.01 | −0.01 / +0.06 | −0.02 / +0.00 |

The v1 conclusion holds on the new days: at the gate horizon, r3 sell days have no memory. S4 (HMM) gives no sell flag
anywhere in r3. Its buy flags (10 days) come from p_buy − p_sell deviations of about 0.03, which is noise. S5 precision
is 0.21 vs 0.21 in HIST and 0.20 vs 0.18 in R3.

## 3. Scores (increment over master; proxy K 0.0195, re-clear k 0.02; `out_summary2.txt`)
The proxy runs over HIST 1419 d and R3 382 d to 12-09. The re-clear covers 163 d, 04-05..09-14, with OOS 07-01..09-14
(76 d). Re-clear sanity: OWN vs logged fills corr 1.0000. The other K and k values give the same signs (`out_proxy2.txt`,
`out_reclear2.txt`).

| cand | hist €/d (t) | R3 proxy (t) | OOS 07-01..12-10 proxy | unseen 09-15.. (t) | re-clear (t) | rc ex5 | rc OOS 07-01..09-14 | z (hist+rc) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| S1-A1 | +51 (0.19) | −33 (−0.06) | −834 | −1681 (−1.02) | −128 (−0.11) | −1650 | +966 | 0.05 | KILL |
| S1-A2 | +954 (2.91) | −251 (−0.39) | +295 | +530 (0.56) | −1100 (−0.75) | −2666 | −30 | 1.53 | KILL |
| S1-A3 | +1266 (3.51) | −538 (−0.68) | −693 | −1618 (−1.21) | +87 (0.05) | −1644 | +1042 | 2.52 | **FAIL**: live t≈0/−, ex5 < 0, unseen −1.6k |
| S2-A1 | −235 (−1.04) | −180 (−0.76) | −644 | −563 (−1.10) | +247 (0.41) | −522 | −206 | −0.44 | KILL |
| S2-A2 | +459 (1.92) | +96 (0.33) | −344 | −405 (−1.69) | −47 (−0.05) | −1258 | −452 | 1.32 | KILL |
| S2-A3 | +260 (0.86) | +180 (0.39) | −105 | −576 (−0.77) | +633 (0.54) | −781 | +995 | 0.99 | KILL |
| S3-A1 | −366 (−1.28) | −170 (−0.28) | −702 | −2448 (−1.43) | +1574 (1.06) | −890 | +3195 | −0.16 | KILL, signs flip |
| S3-A2 | +631 (1.83) | +408 (0.58) | +255 | +932 (0.79) | −1028 (−0.61) | −2763 | −1055 | 0.87 | KILL |
| S3-A3 | +733 (1.61) | +639 (0.65) | −369 | +836 (0.50) | −1799 (−0.81) | −3737 | −2414 | 0.56 | KILL |
| S4-A3 | +742 (2.72) | +191 (1.09) | −129 | −244 (−0.88) | 0 (no flags) | 0 | 0 | 2.69 (proxy) | **FAIL**: 10 flag days, gain from 3 days in Nov–Dec 2026, unseen 0/4, ex5 < 0 |
| S4-A1/A2 | +63 / +343 | 0 | 0 | 0 | 0 | – | – | – | KILL, no flags |
| S5-A1 (new) | −384 (−2.16) | +376 (1.15) | +739 | +291 (0.50) | +1204 (1.39) | −344 | +2565 | −0.55 | KILL, signs flip |
| S5-A2 (new) | −89 (−0.54) | +311 (0.78) | +557 | +470 (0.68) | +770 (0.76) | −785 | +1751 | 0.15 | KILL |
| ORACLE-A1 (bound) | +1824 (9.6) | +2394 (4.7) | +2974 | +2454 (2.2) | +3971 (3.3) | +1583 | +5101 | | ceiling |
| ORACLE-A3 (bound) | +9384 (27.8) | +9795 (13.7) | +7331 | +6799 (6.0) | +12804 (8.3) | +11077 | +11391 | | ceiling |

**Verdict: no fix. 0/14 pass Tier A. S1-A3 and S4-A3 meet the z arithmetic only through HIST (arch24).** On the 86
unseen days both are negative, ex5 is negative in every live window, and S4 flags almost never fire. No live change is
proposed.

## Takeaways (v2)
1. The May–Jun sell-day leak (−12.5k/d) does not persist into the current master period. After 07-01 sell days are
   +6.4k/d, and after 09-15 they are +51.4k/d, with our net short 33 MW. A sell-day long cut now targets a leak that is
   mostly gone. The oracle long-cut ceiling is +2.0–4.0k/d.
2. Trailing regime state (counts, run, ms7, HMM, spike) carries no information on the label in r3, including on 86
   unseen days. Do not re-test it. Any sell-day fix needs same-day gate forecasts, not realised history.
