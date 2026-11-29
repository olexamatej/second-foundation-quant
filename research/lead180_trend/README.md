# lead180_trend: is the r3 (180 MW) leaders' edge a trend/regime bet?

Read-only research. No game API calls, no SSH, `bot/` not touched. Data: krejzac mirror refreshed
(791 days, r3 = 100 settled 180 MW days 2026-11-23..2027-03-02), 2023-24 archive `prices_hourly`.
VM API not needed for this angle.

Scripts (run in order, `.venv/bin/python -I`): `build.py` (krejzac -> `data/lead180_trend/*.parquet`),
`leaders.py` (out_leaders.txt), `signals.py` (out_signals.txt), `overlay.py` (out_overlay.txt,
overlay_results.csv), `verify.py` (out_verify.txt), `verify2.py` (out_verify2.txt).

## 1. What the r3 leaders do (100 days)

r3 totals: Mixstars +666k, Shift Happens +386k, Meow +378k, qs595 +345k, us -127k.
**Leader t-stats on the mean are small: 1.32 / 0.49 / 0.84 / 0.81.** The r3 ranking is mostly noise
(daily SD 45-80k).

Decomposition `pnl_d = a + b*fb_d + c*|fb_d|` (fb = full_buy, b = constant tilt, c = day-direction timing):

| team | r2/60 timing c (t) | r3/180 timing c (t) | r3 tilt b (t) | r3 implied avg MW |
|---|---|---|---|---|
| Gaians | +0.15 (2.69) | -0.04 (-0.93) | +0.03 | +1.8 |
| fritezovane opice | +0.10 (1.89) | -0.01 (-0.15) | -0.00 | +1.8 |
| EQF | +0.03 (0.49) | +0.04 (0.54) | -0.03 | -3.4 |
| Mixstars | -0.08 (-1.53) | -0.02 (-0.34) | -0.07 (-2.61) | -15.2 |
| qs595 | -0.15 (-3.63) | -0.02 (-0.45) | -0.09 (-4.46) | -23.9 |
| Meow | +0.02 | +0.05 (1.18) | -0.03 | -9.8 |
| bahnaci.cz | +0.03 | -0.02 | +0.03 (1.87) | +4.1 |

**Why the r2 leaders are not the r3 leaders:** the r2 winners earned day-specific direction skill
(timing c > 0). At 180 MW nobody has it (all |t| <= 1.2), consistent with the field-impact break
of the day level. r3 winners instead (i) hold a short tilt against a long-biased field (losers are net
long +30..+43 MW: Margin Call Me, 2Good2BeTrue, U235, Haminka; static full_sell over r3 = +1.66M),
and (ii) carry trend-following exposure that paid in r3.

Template regressions on r3 (template = sign(signal_lag) * full_buy, part = b * sum(template)):

| team | mom7 t | mom7 part | mom30 t | mom30 part | short part | oracle-dir part |
|---|---|---|---|---|---|---|
| Mixstars | 8.45 | 198k | 5.11 | 188k | 112k | 34k (t 0.05) |
| Shift Happens | 3.07 | 142k | 3.51 | 216k | -69k | 251k (t 0.22) |
| Meow | 3.96 | 101k | 5.96 | 189k | 57k | 893k (t 1.37) |
| qs595 | 5.12 | 118k | 2.03 | 70k | 153k | 117k (t 0.19) |
| fritezovane opice | 1.92 | 77k | 12.49 | 429k | 3k | -140k |
| bahnaci.cz | 3.78 | 69k | 4.37 | 105k | -52k | -452k |

Monthly beta on full_buy flips with the month's sign (Mixstars +0.13 Dec, -0.21 Jan, -0.16 Feb;
Shift +0.26/-0.05/-0.16; Meow +0.07/-0.11/-0.13). That is slow trend following, not a December-only long.
The whole field (us included) loads on trailing momentum in r3. In r2 the same templates lost
(mom7 full-cap -594k, mom30 -1524k), in r3 they won (+1152k, +1547k).

## 2. Gate-legal signals for the daily mean spread y_D

Legal inputs: realised spread of days <= D-2, DA prices of days <= D-1 (cleared at D-2 gate),
krejzac data lag >= 2, calendar. Month and weekday tables fitted on 2023-24 only.

corr(signal, y) t-values by era:

| signal | hist2023 | hist2024 | r1/20 | r2/60 | r3/180 |
|---|---|---|---|---|---|
| y autocorr lag1 (r) | 0.31 | 0.33 | 0.20 | 0.07 | 0.06 |
| mom2 (y_{D-2}) | 0.83 | 3.69 | 1.76 | -0.63 | 0.48 |
| mom7 | 0.62 | 4.32 | 3.02 | -1.28 | 1.12 |
| mom30 | -0.48 | 1.88 | 1.92 | -1.11 | -0.07 |
| da_chg (DA_{D-1} - DA_{D-2}) | 1.08 | 1.28 | 1.57 | 1.12 | 1.81 |
| da_dev (DA_{D-1} - mean DA_{D-31..D-2}) | 3.74 | 4.52 | 1.92 | 2.40 | 0.92 |
| month-of-year (archive) | 3.17 | 5.89 | 3.64 | 1.14 | -0.71 |
| weekday (archive) | 0.37 | 1.29 | -0.84 | 0.40 | -1.09 |

Spread momentum existed in the archive and r1, then died in r2/r3 (ac1 0.31 -> 0.06), same story as the
earlier "persistence terms lost value" finding. Seasonality flips: archive January +7..+17 EUR/MWh,
live January -7.6 (2026) and -10.0 (2027). December is positive in both live years (+9.2, +6.9).
The DA-level trend signals (da_chg, da_dev) keep a positive sign in every era.

## 3. Overlay proxy on our book

Overlay o_D = frac * M flat over 24 h (M = cap/6: 30 MW at 180, 10 MW at 60, archive at 60-MW scale),
`dPnL_h = o*y_h - K*o*(n_h+o)`, n_h = our logged hourly net (krejzac), K = 0.0195, combined position clipped
to cap. Check: our r3 sum n*y = -134k vs krejzac -127k. **Caveat:** linear proxy. The crowd's response
to our extra MW is not modelled. At 180 MW this could matter, so a re-clear on curves is needed before
any live use.

| candidate | hist t | r1 t | r2 t | r3 EUR/d (t) | r3 ex5 sum | live-all t | verdict |
|---|---|---|---|---|---|---|---|
| da_dev_lin | 4.82 (23: 2.8, 24: 4.0; ex5 t 4.3; 19/24 months +) | -0.36 | 1.09 (25: 0.1, 26: 1.1) | +2794 (1.21) | +12k (ex5 t 0.06) | 1.25 | PROMISING (nominally meets Tier A) |
| da_chg_lin | 1.56 | -0.44 | 0.80 | +4960 (2.35), 5/5 months + | +224k (ex5 t 1.27) | 1.99 | PROMISING (z 2.77, hist < 2) |
| mom7_lin | 3.07 | -0.51 | -0.91 (26: -1.14) | +3414 (1.45) | +49k | 0.67 | KILL |
| mom2_lin | 3.61 | -0.55 | -1.06 | +1516 (0.61) | -132k | - | KILL |
| mom30_sign | 0.99 | - | -2.10 | +2036 (0.64) | -104k | -0.50 | KILL |
| static_short | 0.84 | -0.80 | -1.12 | +2376 (0.75) | -75k | -0.03 | KILL (r3 only, no-recent-window rule) |
| seas_mon_lin | 5.39 | -0.25 | 0.97 | -1908 (-0.79) | -426k | -0.33 | KILL |
| fld7 (lag-2 field net) | n/a | -0.40 | -0.39 | +318 (0.12) | -235k | - | KILL |

da_dev_lin sensitivity: holds at K in {0.0087, 0.0195, 0.028} for M <= cap/6. At M = cap/3 the r3 ex5 turns
negative (-19k at K 0.0195). Its r3 gain sits in Feb (+8.2k/d) and 2 March days; Dec -0.4k/d, Jan -1.5k/d.
Partial y ~ da_dev + our day-mean net: t 2.18 (r2), 0.93 (r3). Corr with our day-mean position 0.18 / 0.04.

da_chg_lin: its r3 gain is spread across months (Nov +16.3k, Dec +0.7k, Jan +1.4k, Feb +8.9k EUR/d) and
robust to K and M, but the archive t is only 1.1-1.2 per year and the r2 2025 half is -0.77.
It is a cousin of da_dev, picked among ~19 rules.

## Takeaways

- The r3 leaderboard edge is not a persistent single-direction bet. It is (a) a short tilt against a
  long field, plus (b) trailing-momentum exposure that paid in r3 but lost in r2. Day-direction skill
  (the r2 edge) is gone for everyone at 180 MW. Leader r3 mean t <= 1.3.
- Trailing spread momentum and archive seasonality are dead in live (r2) and must not be added because
  of r3 alone.
- The one structurally stable family is the **DA-price-level trend** (D-1 DA vs recent DA): positive in
  every era at the signal level. da_dev_lin (nominal Tier A) and da_chg_lin (Tier B z 2.77) are the
  next candidates for an impact-aware re-clear on curves. Not proposed for live as is.
