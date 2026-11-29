# sell_leaders: what Els and Meow do on one-sided sell days, and a sell-day-conditional fd fade

This is research only. I made no game API calls, used no ssh, and did not run `refresh.sh` or `fetch_curves.py`. `bot/` is untouched and nothing live changed. The only network calls were GETs to sf.krejzac.cz through `research/krejzac/fetch.py`. **Any proposal below needs the user's explicit OK.**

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
