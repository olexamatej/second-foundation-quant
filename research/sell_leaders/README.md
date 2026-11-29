# sell_leaders: what Els and Meow do on one-sided sell days, and a sell-day-conditional fd fade

This is research only. I made no game API calls, used no ssh, and did not run `refresh.sh` or `fetch_curves.py`. `bot/` is untouched and nothing live changed. The only network calls were GETs to sf.krejzac.cz through `research/krejzac/fetch.py`. **Any proposal below needs the user's explicit OK.**

## Round 2 (2026-11-29 ~05:15 UTC): fresh data to 2027-12-11, re-clear to 09-21

Same rules: no game API, no VM/ssh, no `bot/` change. Data came only from local files (the mirror CSV was already downloaded; no new fetches). The scripts are unchanged except for data paths, the period splits and two **post-hoc** size variants of S4 (`S4x2`, `S4x4`, labelled as such in `cands.py`). The pre-registered rules U10/S1–S4/PL_S1 are frozen from round 1, so everything after 2027-09-15 is a true out-of-sample test of them. `out_*.txt/csv` now hold round-2 results. Round-1 outputs are in git at `5050aef`.

### Data cutoffs (round 2)

| source | coverage |
|---|---|
| `data/mirror/r3.csv` (krejzac mirror R3 CSV) | delivery to 2027-12-11; `team.net_energy_mwh` settled to **2027-12-10** |
| `data/krejzac/days` | complete days 2025-01-01..**2027-12-11** (1075 days; the sell label reproduces 1075/1075) |
| proxy | 2023-01-01..2027-12-11: archive 731 d, r1 211, r2 480, r3 384 |
| pre-tilt Ŝ for the re-clear | the unchanged `prep.py` run into `/tmp/sf_sell_leaders2/h/`. It uses the **stale** `/tmp/sf_r3x/fresh/shat_all.jsonl` (04:41 copy), so Ŝ ends 2027-09-21. Tilt check: slope 1.561, placebo 0.005 |
| re-clear | released curves plus the stale own-book log `pnl_vm.jsonl` (to 09-21): **170 days, 2027-04-05..09-21**. OWN self-check: |cp−DA|<0.01 on 100 % of hours, |q−q_own|<0.5 on 99.6 % |
| master book | `bot/strategy.py` @ `2a9c2b4` (unchanged since): `rhatu0.6-ew5-nel-8-44` |

### 1. The leak, re-measured over all of r3 (krejzac, EUR/d on one-sided sell days)

| period | n sell | us | Els | Meow | us − Els (t) | us imp % cap | Els imp % cap | side right us / Els / Meow |
|---|---|---|---|---|---|---|---|---|
| Nov–Apr | 30 | −9.5k | +18.4k | +14.0k | −27.9k (−1.7) | +3 | −6 | 0.50 / 0.53 / 0.60 |
| **May–Jun** | 13 | **−12.5k** | **+52.3k** | −1.2k | **−64.8k (−3.3)** | +4 | −26 | 0.31 / 0.77 / 0.62 |
| Jul–Sep 21 | 14 | **+20.0k** | −6.8k | −1.2k | +26.8k (+1.2) | −8 | +5 | 0.57 / 0.43 / 0.57 |
| Sep 22–Dec 11 | 14 | **+41.1k** | −22.4k | +16.4k | **+63.5k (+2.1)** | −15 | +8 | 0.64 / 0.29 / 0.43 |
| **all r3** | 71 | **+5.7k** | +11.6k | +8.7k | **−5.9k (−0.5)** | −2 | −5 | |

- As a share of the window, the sell-day gap to Els was −13.8k/d in May–Jun. Since then it is +4.5k/d (Jul–Sep 21) and +11.0k/d (Sep 22–Dec). Over all 384 r3 days it is −1.1k/d.
- **The May–Jun leak did not persist.** It flipped twice out of sample, and since July we are the team that is short on sell days (−8 % and −15 % of cap). On all days in Sep 22–Dec we make +22.3k/d, against Els +3.2k and Meow +1.7k.
- Els stopped shorting. Their implied-MW fit now has a large constant long (+45 % of cap, t 3.7, Jul–Sep; +49 %, t 6.7, Sep–Dec), and their fd loading is gone (−4.7, then +2.5, |t| < 1). Meow still loads fd lightly (+5.8 per 10 EUR, t 2.0, Sep–Dec). Their sell-day short when fd < 0 shows up in only 2 of 6 periods.

### 2. Gate predictability of sell days (fresh periods added)

AUC for the sell label: −fd 0.52 (Jul–Sep) and 0.47 (Sep–Dec); wind level 0.62 / 0.57; −y(D-2) 0.44 / 0.63. The walk-forward logistic S4 scores OOS AUC 0.623 (07-01..09-21) and 0.584 (09-22..12-11), against 0.52–0.55 before July. It is still weak, but it has been above 0.5 in every OOS block.

### 3. Increments over the master book (EUR/d (t) ex-top-5)

**Proxy** (K 0.0195; K 0.03 within about 5 %, see `out_proxy.txt`). Base book = our realised net:

| cand | HIST arch+r1+r2 (1422 d) | r3 ALL (384 d) | OOS 07-01..09-21 | OOS 09-22..12-11 | OOS 07-01..12-11 |
|---|---|---|---|---|---|
| U10 | +1078 (4.99) +933 | +662 (1.12) +6 | +168 (0.17) −1060 | +333 (0.26) −1689 | +249 (0.30) −893 |
| S1 | +326 (1.44) | +487 (0.84) −90 | +537 (0.43) | +1049 (1.07) | +790 (0.99) −247 |
| S2 | +517 (3.42) | +351 (0.80) −221 | +480 (0.56) | +1234 (1.44) | +852 (1.40) −178 |
| S3 | +708 (4.37) | +447 (0.96) −124 | +565 (0.61) | +1346 (1.42) | +951 (1.44) −96 |
| **S4** | **+176 (3.69) +132** | **+181 (2.11) +92** | +206 (1.24) −38 | +243 (1.29) −41 | **+224 (1.80) +53** |
| PL_S1 (placebo) | +392 (1.71) | +84 (0.15) | −54 | +921 (0.85) | +427 (0.57) −503 |

S4 history by era: arch +91 (1.76), r1 +686 (4.20), **r2 +81 (0.89)**. Most of the history t comes from r1.

**Re-clear** (k 0.02; k 0.0087/0.028 give the same signs). Rows ending `m` add an extra market leg on the unified ladder; rows ending `c` take the code path, which moves the centre by 0.6·c:

| cand | 04-05..09-21 (170 d) | May–Jun | OOS 07-01..09-21 (83 d) | fresh 07-31..09-21 |
|---|---|---|---|---|
| U10m | +232 (0.30) −741 | +178 | +213 (0.21) −1015 | +196 |
| U10c | −436 (−0.38) −1794 | −545 | −482 | −878 |
| S1m / S2m / S3m | +199 / +146 / +243 (t ≤ 0.34), ex5 ≤ −703 | −434 / −507 / −420 | +605 / +529 / +641 (t ≤ 0.70), ex5 < 0 | |
| PL_S1m | +188 (0.22) −882 | −163 | −45 | −597 |
| **S4m** | **+108 (0.94) −44** | +62 | **+195 (1.16) −52** | +210 (0.96) |
| S4c | +81 (0.38) −175 | −260 | +332 (1.28) −71 | +482 |
| S4x2m / S4x4m (post-hoc) | +210 (0.92) −87 / +414 (0.91) −183 | +92 / +188 | +389 (1.16) / +756 (1.13), ex5 < 0 | |

S4m has a mean |c| of 1.4 MW, a fill slope of 0.99 and a worst day of −7.3k.

### Verdicts (round 2)

| cand | Tier A | Tier B z | verdict |
|---|---|---|---|
| U10 (fd follow) | FAIL: re-clear t 0.30, ex5 < 0, code path negative | (4.99 + 0.30)/√2 = 3.74 on paper | **KILL as a deploy**. The history is strong but the master book takes none of it on curves. OOS proxy t 0.30. |
| S1 / S2 / S3 (sell-conditional short / fd) | FAIL | S1 < 2; S2 2.59, S3 3.33 on paper | **KILL**. Every window has ex5 < 0. S1 is no better than its D-7 placebo. In the problem window May–Jun all three lose on curves (−420..−507). |
| **S4m (walk-forward sell-risk tilt, extra leg)** | FAIL: re-clear t 0.94, ex5 −44 | (3.69 + 0.94)/√2 = **3.27**; OOS re-clear t 1.16 → 3.43 | **Tier B on paper, marginal**. It is positive in every fresh window, proxy and re-clear. But it is about 1.4 MW and +100–200 €/d (≈1 % of CUR +10.6k/d), r2 t is only 0.89, and re-clear ex5 < 0. |
| S4x2 / S4x4 | n/a, post-hoc | not eligible | Scales about linearly (+210 / +414 re-clear). This is a sensitivity check only; a larger size would need its own pre-registration. |

**Recommendation: no live change.** The leak this task targets (May–Jun −12.5k/d vs Els +52.3k) did not continue. Over all r3 our sell-day gap to Els is −5.9k/d (t −0.5), and after July we beat both leaders on sell days by 27–63k/d. Fixing a closed leak with a day-direction layer would be a recent-window flip. S4m is the only candidate that meets a tier, and only Tier B. If the user wants it, S4m (−40·(p−p̄) clip ±20 MW, hours 06–23, separate market leg) is the one to propose, and it needs the user's explicit OK. Its expected value is small.

---

## Round 1 (2026-11-29 05:05, data to 2027-09-15, re-clear 04-05..07-30)

## Data cutoffs

The files were snapshotted at the 04:39 UTC refresh into `/tmp/sf_sell_leaders/`.

| source | coverage |
|---|---|
| `r3.csv` | settled to **2027-09-15 11:00** (it had been extended since the task text was written) |
| krejzac mirror | complete days 2025-01-01..**2027-09-15** (988 days) |
| 2023-24 archive | `data/history/bf318d…` `prices_hourly` |
| DA curves / rd frame | the re-clear uses 2027-04-05..**07-30**, as the task asks. Curves now exist to 09-11, but the re-clear was not extended. |
| `base.parquet` | rebuilt with an unchanged copy of `prep.py` into `/tmp/sf_sell_leaders/h/`. The shared file was not touched. |

## What is new versus opp180_els / opp180_meow / dayside*

- The krejzac regime label is reproduced exactly: a day is a sell day when at least 90 % of its |spread| mass sits in negative hours (a buy day when at most 10 %). This matches 988 of 988 days. It lets the sell-day label be scored on the 2023-24 archive too.
- Sell days are screened for predictability across all eras, including the out-of-sample stretch 07-01..09-15.
- Four **sell-conditional** variants (S1–S4) plus a placebo are tested against the unconditional fd follow (U10). Each is scored as an increment over the **current master** book: `2a9c2b4`, unified MM `ew5-nel-8-44`, alpha 0.60. Both the code path and the extra-leg implementation are re-cleared.
- None of the 20+ killed dayside signals is repeated. Every day tilt here is built from fd, wind, solar or D-2 spreads, never from shm.

fd_h = Σ_tech c·(equal-weight provider mean − DA blend) is exactly −`diagnostic_nowcast` (corr −1.000). So Els' "dev-nowcast fade" and Meow's "fd" loading are the same signal.

## 1. Decode (`decode.py` → `out_decode.txt`)

Mean day PnL (EUR) on krejzac one-sided sell days. "imp" is the implied MW as % of cap.

| era | n sell | Els | Meow | us | Els imp | Meow imp | us imp |
|---|---|---|---|---|---|---|---|
| r1 20 MW | 53 | +11.9k | +8.3k | +7.6k | −44 % | −30 % | −29 % |
| r2 60 MW | 88 | +12.4k | −0.6k | +7.4k | −9 % | −1 % | −4 % |
| r3 Nov–Apr | 30 | +18.4k | +14.0k | −9.5k | −6 % | −5 % | +3 % |
| **r3 May–Jun** | 13 | **+52.3k** | −1.2k | **−12.5k** | **−26 %** | −0 % | +4 % |
| **r3 Jul–Sep 15 (after the problem window)** | 13 | **−11.5k** | **−8.3k** | **+6.4k** | +7 % | +4 % | −3 % |

- **The May–Jun sell-day gap reversed out of sample.** On the 13 sell days in Jul–Sep 15 we made +6.4k/d while Els lost −11.5k/d and Meow −8.3k/d. The side hit rates on sell days moved the same way: Els 0.77 → 0.38, us 0.31 → 0.54.
- **Meow was never short on sell days in r3.** Their implied position there is about 0 % of cap. The May–Jun gap was an Els thing.
- **Els' short is partly fd-driven.** Implied % cap regresses on fd at +11.5 per 10 EUR (t 2.3) in r2 and +9.9 (t 2.7) in r3a. It is +3.4 (t 0.5) in May–Jun and −5.2 in Jul–Sep, so the link has been weak lately.
  - On r3a sell days Els was short −18 % when fd < 0 and made +54.5k/d; when fd ≥ 0 they were long +14 % and lost −44.0k/d.
  - The rest of their May–Jun short is a flat tilt that is not explained by fd, wind or our book: constant −2.5 (t −0.1).

## 2. Can a gate signal flag sell days? (`screen.py` → `out_screen.txt`)

AUC for the sell-day label (0.5 means no signal):

| feature | arch | r1 | r2 | r3a | r3b MJ | r3c Jul–Sep |
|---|---|---|---|---|---|---|
| −fd (day mean 06–23) | 0.52 | 0.52 | 0.51 | 0.53 | 0.58 | 0.56 |
| wind level | 0.59 | 0.53 | 0.52 | 0.49 | 0.57 | 0.61 |
| −y(D-2) | 0.54 | 0.55 | 0.53 | 0.58 | 0.56 | 0.47 |
| walk-forward logistic S4 (7 gate features, OOS) | 0.52 (2024) | 0.55 (2025–26) | | 0.52 (r3 to 06-30) | | 0.63 (07-01..) |

**Sell days are essentially not predictable at the gate.** Days with fd ≤ −10 have a sell rate of 0.15–0.31, against base rates of 0.17–0.25. fd does predict the day level weakly (corr with the day mean spread 0.05–0.17), but it does not predict the sell regime.

## 3. Pre-registration

Written after the decode and screen and **before any PnL was computed**. Thresholds and sizes are fixed in `cands.py`.

| id | rule |
|---|---|
| U10 | Reference: +1 MW per EUR of fd_h, all 24 h (= Meow C2 / Els dev fade) |
| S1 | Flat −20 MW in hours 06–23 on days with day fd ≤ −5 EUR |
| S2 | U10 applied only on days with day fd ≤ −5 |
| S3 | Short-side-only fd follow: min(fd_h, 0) MW |
| S4 | Walk-forward logistic P(sell). Inputs: fd, wind fd, solar fd, wind, solar, y(D-2), m7. Trained on days ≤ D-2 and refit every 30 days. Tilt −40·(p − p̄), clipped ±20, hours 06–23 |
| PL_S1 | Placebo: S1 using the D-7 flag |

## 4. Results

Increment in EUR/day (t). Proxy uses K 0.0195; K 0.03 is within 5 % (`out_proxy.txt`). Re-clear uses k 0.02; k 0.0087 and 0.028 give the same verdicts (`out_reclear.txt`).

| cand | hist proxy (arch+r1+r2, 1422 d) | r3 proxy all (297 d) | re-clear 04-05..07-30 (117 d, ex5) | re-clear OOS 07-01..07-30 | proxy OOS 07-31..09-15 | zB (hist + re-clear) | verdict |
|---|---|---|---|---|---|---|---|
| U10 c / m | +1078 (4.99) | +819 (1.21) | −236 (−0.18, ex5 −1882) / +248 (0.27, ex5 −938) | +219 / +245 | +435 (0.27) | 3.40 / 3.72 | Tier A FAIL (live ex5 < 0) |
| S1 c / m | +326 (1.44) | +330 (0.47) | −609 (−0.35) / −197 (−0.18) | +1032 / −218 | +949 (0.44) | <1 | **KILL**: the placebo matches it (hist +392, re-clear +270/+543) |
| S2 c / m | +517 (3.42) | +96 (0.19) | −979 (−0.81) / −83 (−0.11) | +717 / +309 | +467 | 1.85 / 2.34 | KILL. It is worse than U10 everywhere, so the gate adds nothing. |
| S3 c / m | +708 (4.37) | +202 (0.37) | −796 (−0.63) / +30 (0.04, ex5 −1097) | +781 / +511 | +600 | 2.64 / 3.12 | Tier A FAIL. It is worse than U10 on hist and live. |
| S4 c / m | +176 (3.69) | +158 (1.61) | −101 (−0.37) / +62 (0.46, ex5 −142) | +67 / +168 (0.65) | +179 (0.76) | 2.35 / 2.93 | Tier A FAIL (ex5 < 0). Size is about 1.5 MW, so the effect is negligible. |

- **Every conditional variant gains on sell days and gives it back on other days.** In the re-clear 04-05..07-30, S1c gains +12.9k on sell days, S3m +9.3k and U10m +5.9k, while each is net about 0. The leaders' sell-day profit is the payoff of a short tilt measured only on the days when it was right. No gate feature we have selects those days (section 2).
- **Code path versus extra leg.** The code path (c added to q_live, moving the centre by 0.6·c) is consistently worse than the extra market leg, by −0.5k to −0.9k/day. The ew5 MM centre interacts badly with day tilts.

## Verdict

**There is no candidate to deploy, and no live change is proposed.**

The May–Jun sell-day loss (−12.5k/d against Els +52.3k/d) is mostly an Els-specific flat short that paid on 13 days. It reversed on the next 13 sell days (Els −11.5k, Meow −8.3k, us +6.4k). Meow was never short on sell days.

Sell days cannot be identified at the gate: the best AUC is 0.52–0.63. The fd fade keeps its strong history (t 5.0), but it adds nothing over the new master book on curves (t 0.27, ex5 −938). Gating it on sell risk makes it worse.

S4 (the walk-forward sell-risk tilt) is the only variant that is positive in every window, both proxy and re-clear extra leg, and it passes Tier B on paper at z 2.9. But it is about 1.5 MW, its edge is around +60–170 €/d, and live ex5 is negative, so it fails Tier A. Watch it, do not deploy it.

**Fix-oriented next step (not done):** re-run U10m and S4m on curves 07-31..09-11 once the rd frame is extended. The decision rule is Tier A on the re-clear: t ≥ 1 with ex5 > 0.

## Files

| script | output |
|---|---|
| `build.py` | `data/sell_leaders/*.parquet`, `regime_by_day.json` |
| `decode.py` | `out_decode.txt` |
| `screen.py` | `out_screen.txt` |
| `cands.py` | candidate definitions |
| `proxy.py` | `out_proxy.txt`, `out_proxy.csv` |
| `reclear.py` | `out_reclear.txt`, `out_reclear.csv` |

Run them in this order with `.venv/bin/python -I research/sell_leaders/<x>.py`.
