# opp180_els: decoding Els Quantre Fantàstics (EQF) at 180 MW and testing a leader mimic

Research only. I made no game API calls, used only GET requests against the VM, and left `bot/` untouched. Nothing here
changes live behaviour. Any order-writing change would need the user's explicit OK.

## Data used

- **krejzac mirror** (`data/krejzac/days`): complete r3 days **2026-11-23..2027-06-28** (218 days). Partial days are skipped.
- **VM `rounds/r3/analysis`**: fetched in monthly chunks by `fetch.py` into `data/opp180_els/` (git-ignored). Settled spreads
  reach 2027-06-30.
- **Pre-r3 history**: 2025-07-31..2026-11-22, using the r2 CSVs in `data/live180_incr/`. The base book here is the
  `live180_incr` proxy of the current live book (Ŝ + shape14×2 + jump 80/40, no buy block), re-scored at 180 MW. 475 days.
- **Our gate Ŝ**: the local log stops at 2027-04-04, so in r3 I use our **logged net** (`team.net_energy_mwh`) as both
  "our signal" and the base book.

## Scoring

`dPnL_h = Δ·(y + K·q_log) − K·((B0+Δ)² − B0²)`, with K = 0.0195 and also K = 0.03.

- Tier A: hist t ≥ 2, live ≥ 0, and live ex-top-5 > 0.
- Tier B: hist and live have the same sign, and zB = (t_hist + t_live)/√2 ≥ 2.

## What EQF does (`decode.py`, `prof.py`, `daysign.py`)

- **They are not significant, and their edge is concentrated in a few days.** r3 mean is +7.4k EUR/d (t 1.38). Ex-top-5
  it is +1.9k/d. Their five best days, 302k / 281k / 215k / 206k / 202k, account for 1.2M of their 1.6M total.
  - EQF minus us: +5.9k/d (t 1.19).
  - Monthly EQF−us, in EUR/d: Dec +9.4k, Jan −11.1k, Feb +10.1k, Mar +5.1k, Apr +10.2k, May −17.4k, **Jun +40.0k (t 2.68)**.
  - The quoted May-Jun figure of +14.6k/d is mostly June.
- **Where they beat us is the day side, by regime.**

  | regime | EQF − us, EUR/d | t |
  |---|---|---|
  | one_sided_sell (43 days) | +39.1k | 3.06 |
  | one_sided_buy (51 days) | −22.7k | −1.77 |
  | mixed (124 days) | +6.2k | 1.27 |

  - From March on they run a short day tilt. On one-sided days their implied MW averages −45 in Mar-Apr and −27 in
    May-Jun; it was +3 in Nov-Feb. Our book averaged +2 to +10 MW on the same days.
  - corr(EQF−us, full_buy) is −0.35 over r3 and −0.51 in May-Jun.
- **Average MW by block** (fit of day PnL on block spread sums):
  - Feb-Mar: morning 06-09 +194, solar 10-15 −143 (t −4.7), late −171. This is the r3 midday-short leader pattern.
  - May-Jun: night −106, solar +69 (t 2.9), evening −139 (t −2.8). Ours: +26 / +46 / +3.
  - Their profile flips every 2–3 months. Fit R² is 0.4–0.5 within a window and 0.07 on all r3.
- **Profile on gate-legal features**, r3 (CV R² 0.22). Coefficients are in MW per unit of the feature:

  | feature | MW per unit | t |
  |---|---|---|
  | our book / cap | +159 | 4.9 |
  | dev nowcast, per 10 EUR | **−26** | **−6.9** |
  | wind-jump z·w | −27 | −4.2 |
  | load shape, per GW | +25 | 3.4 |
  | solar shape, per GW | −10 | −2.0 |
  | evening | −86 | −2.1 |

  - "dev nowcast" is the dashboard `forecaster_deviation_v1` value: the weighted-provider deviation from the provider
    mean, built from gate forecasts.
  - EQF shares our fundamental view and fades the dev nowcast.
- **Their day side is partly predictable from gate info.** On one-sided days, regressing their implied MW on our book,
  dev, z, m7, DA dev, wind and load gives LOO R² 0.27 and a LOO sign hit rate of 0.70, against a base rate of 0.61.
  - corr with our book: +0.45.
  - corr with dev: −0.37.
  - corr with solar level: −0.31.
  - corr with mom7: +0.22.
  - The predictable part is our own signal plus the dev fade. Their profitable flat short tilt is not predictable.

## Increments over our live book (`mimic.py`, `dev.py`)

Values are EUR/d (t). Live means r3.

| candidate | hist | live | live ex-top-5 | zB | tier (K .0195 / .03) |
|---|---|---|---|---|---|
| EQF mimic, rolling 60/120 d refit, non-us part, α 0.25/0.5 | −684..+778 | −1141..−292 | <0 | −1.2..−0.1 | KILL |
| EQF blend toward fitted q, α 0.25/0.5 | −5.0k..+11 | −1.7k..−0.4k | <0 | <0 | KILL |
| Meow mimic (control) | −4.7k..+5 | −556..+157 | <0 | ≤0.24 | KILL |
| flat short −20 MW (EQF's Mar-Jun tilt) | −817 (−1.0) | −443 (−0.3) | −1569 | −0.9 | KILL |
| load shape +10 MW/GW | +1037 (1.4) | −499 (−0.4) | −1493 | 0.7 | KILL |
| evening short 30 MW | −150 | −623 | −1060 | −1.1 | KILL |
| wind-jump fade −20 MW/z | −1971 (−3.6) | −3723 (−3.9) | −4497 | −5.3 | KILL. This confirms our jump overlay. |
| **dev fade −10 MW per 10 EUR** | **+1033 (2.50)** | **+986 (1.17)** | −46 | **2.59 / 2.50** | **B / B** |
| dev fade −5 MW per 10 EUR | +539 (2.59) | +511 (1.21) | −6 | 2.69 / 2.64 | B / B |
| dev fade, sign ×10 MW when \|dev\| > 5 | +523 (2.05) | +651 (1.30) | +129 | 2.37 / 2.28 | A (marginal) / B |
| dev fade −10, day hours 06-23 only | +643 (1.77) | +995 (1.28) | −8 | 2.16 / 2.07 | B / B |

**Caveats on the dev fade:**
- corr(dev, y) is negative in every period: −0.105 at 20 MW, −0.047 at 60 MW, −0.059 at 180 MW.
- The edge is uneven over time. Sub-period t values:

  | period | t |
  |---|---|
  | 2025-08..11 | +2.4 |
  | 2025-12..2026-04 | +2.0 |
  | 2026-05..2027-02 | ≈0 (about 300 days) |
  | Mar-Apr 2027 | +1.5 |
  | May-Jun 2027 | +0.2 |

- Live ex-top-5 is about 0.
- The night part paid only in history.
- I did not re-clear it on curves.
- It assumes the CSV `forecasters_mw` are the gate forecasts, which is how prior studies used them.
- Our book already leans against dev: corr(dev, base) is −0.15.

## Verdict

EQF is not a decodable, mimickable edge. Their r3 lead comes from a regime-dependent flat short tilt and a few very large
days (ex-top-5 +1.9k/d, t 1.38). Their profile changes every 2–3 months. Every gate-legal mimic loses money, both in
history and live.

The one transferable piece is that they **fade the forecaster-deviation nowcast**. As a small increment
(−5 to −10 MW per 10 EUR), this passes Tier B at both K values. It passes Tier A only in its sign form and only at
K 0.0195, and only marginally. It is weak: live t is 1.2, ex-top-5 is about 0, and it was flat for 300 days. Treat it as a
watch-list item, or deploy it at −5 MW/10 EUR at most, and only with the user's explicit OK after a curve re-clear.

## Files

| script | output |
|---|---|
| `fetch.py` | VM CSVs |
| `panel.py` | parquet panels |
| `features.py` | gate-legal hourly features |
| `decode.py` | `out_decode.txt` |
| `prof.py` | `out_profile.txt` |
| `daysign.py` | `out_daysign.txt` |
| `mimic.py` | `out_mimic.txt`, `out_mimic.csv` |
| `dev.py` | `out_dev.txt` |
