# mid180_mech: why is midday negative at 180 MW, and can a gate-legal predictor beat the trailing 14-day shape?

Research only. No game API calls, no SSH, `bot/` untouched, no live change made. Order-writing changes need an explicit OK.

## Data

- **krejzac mirror** (refreshed to 2027-04-13). Gives per day:
  - the 24 hourly spreads and the dashboard driver components (wind, solar, load, thermal, residual);
  - our net position;
  - day PnL and implied MW for every team.
- **VM `rounds/r3/analysis`**, fetched month by month as CSV (2026-11-23..2027-04-17). Gives the gate forecasts, the DA view and realised values.
- **r2 analysis CSVs** (copied from `/tmp/sf_lufy`).
- **Released DA curves** for the slope check: `data/orders_decode/curves` and `data/sf_shadow/curves`, covering 2025-05..2027-02-14.
- **Our gate Ŝ** (`v2rb_shat.jsonl`, `shat_final.jsonl`). It runs to 2027-04-04, so the book-increment tests stop there.
- **History archive 2023-24.**

All caches are in `data/mid180_mech/`.

The driver components are exact linear maps of the DA-view errors. My reconstruction matches the dashboard to corr 1.0000:

    fund = -0.0191·(wind_real - wind_da) - 0.0195·(solar_real - solar_da) + 0.0211·(load_real - load_da) - 0.01·(th_av - th_ann)
    resid = spread - fund

The DA views are fixed provider blends:
- wind .664/.212/.054/.07
- solar .366/.069/.377/.188
- load equal weights

**Residual** = whatever the forecast errors do not explain, i.e. DA price pressure from the teams' orders plus model error.

## Mechanism (`mech.py` → `out_mech.txt`, `slope.py` → `out_slope.txt`)

**(d) Decomposing the midday shape.** The shape is spread minus the day mean, averaged over 09-14 UTC, in EUR/MWh:

| | spread | wind | solar | load | thermal | residual |
|---|---|---|---|---|---|---|
| r2 (60 MW, 480 d) | **+5.3** (t 3.0) | +0.1 | **+7.2** (t 4.3) | +0.4 | ~-1 | -1.7 (t -3.1) |
| r3 (180 MW, 142 d) | **-10.2** (t -3.1) | -2.2 | -2.3 | -1.1 | ~-1 | **-3.5** (t -2.5) |

By month in r3:

| month | spread | solar | wind | residual |
|---|---|---|---|---|
| Dec | -14.3 | +3.5 | | **-12.4** |
| Jan | -7.4 | +6.4 | | **-9.8** |
| Feb | -19.9 | **-14.1** | -6.2 | **+5.6** |
| Mar | -4.6 | -5.4 | | +4.8 |
| Apr (13 d) | -1.6 | | | ~0 |

The same months a year earlier (r2): Dec25 +1.9 (solar +12.4, residual -6.1), Jan26 +10.2 (solar +17.5, residual -6.3).

There are two regimes:

- **Nov-Jan: crowd overbuy.** The residual is -10 to -12 at midday. It was already -6 in the r2 winter, and -8/-9 in Oct-Nov 2026 at 60 MW, so it grew with the cap.
- **Feb-Mar: solar forecast error.** The DA view under-forecast solar, and the residual turned **positive**. The field over-corrected and went short midday (see (a)).
- **The midday short has faded.** Midday t is -0.5 in Mar and -0.2 in Apr.

**(c) Solar forecast bias flipped.** DA view minus realised solar, 10-13 UTC:
- r2 winter: **+670..+850 MW** over-forecast (t 3.5-4.2). This was the historical source of the positive midday spread: too much solar expected, so DA too cheap.
- r3: **-120..-370 MW** (t about -1).
- Monthly: positive Oct-Jan (+290..+1720 MW), negative Feb-Apr (-450..-1020 MW).
- The DA view and the provider mean have almost the same error, so the DA view itself (d) is not worse than the providers.
- The solar bias does **not** persist at 14 days in r3. The trailing solar-component shape predicts the wrong sign: OOS corr -0.11 at midday, and the book increment is -631 EUR/d.

**(a) Field long mass by hour.** Field day PnL (all other teams) is exactly Σ_h Q_field,h·s_h. I regressed it on block sums of spreads. Field MW (t):

| window | 00-05 | 06-08 | 09-14 | 15-18 | 19-23 |
|---|---|---|---|---|---|
| r2 | -146 | -150 | -11 | -124 | -166 |
| r3 Nov-Jan | +67 | +860 | **+539 (1.6)** | **+1775 (3.3)** | -1005 (-2.0) |
| r3 Feb-Apr | -303 | +1314 (2.1) | **-364 (-1.9)** | -84 | -570 |

R² is only 0.1-0.36, so read this qualitatively.

- The field was long midday in Nov-Jan, when the residual was -12/-10, and short midday in Feb-Apr, when the residual was +5. The residual moves against where the field sits, which is the crowd price-pressure mechanism.
- The field also scales with our Ŝ. Its midday slope is +18.9 MW per EUR of Ŝ (t 4.3) in r3, against +10.8 in r2.
- Our Ŝ is **not** especially long midday: its shape is +2.4 at 09-14 against +7.7 in the shoulders. So the midday overbuy is a level/long bias of the field in the solar hours, not the consensus signal peaking there.

**(b) Curve steepness: rejected.** The median DA price move per MW (±90 MW demand shift on the released curves):

| hours | r3 | r2 winter |
|---|---|---|
| midday 10-13 | 0.0013-0.0015 | 0.0016-0.0021 |
| shoulders 07-08 / 16 | 0.0033-0.0042 | |

Midday curves are 2-3× **flatter** than the shoulders and not steeper than in r2. The same MW moves the DA price **less** at midday, so the midday effect is about where the field's mass sits, not about curve shape.

## Predictor test (`pred.py` → `out_pred.txt` / `out_pred.csv`, `extra.py` → `out_extra.txt`, `hist.py` → `out_hist.txt`)

**Live book proxy** (bot at 9b3d97f):

    q = clip(0.025·Ŝ/0.039 + 2·shape14_h + 20·z_jump·w(h), ±cap)
    hours 00-05 → 0;  hours 10-13: q > 0 → 0

- Candidate: add `c·pred_h` to the tilt. BUY_OFF and night-off then apply to it too.
- Increment = PnL_new - PnL_live, with PnL = Σ q·y - K·q².
- K = 0.0195; K = 0.03 is reported as well.
- Days: those with Ŝ (r2 379, r3 to 2027-04-04).
- Everything is gate-legal. Realised spreads and components are used only up to D-2. Ŝ, forecasts and the wind jump are known at the gate.

**Out-of-sample corr(pred_h, y_h - daymean):**

| predictor | r2 06-23 | r3 06-23 | r3 09-14 |
|---|---|---|---|
| shape14 (live) | +0.020 | +0.071 | -0.033 |
| shape28 | +0.033 | +0.067 | -0.053 |
| **res14 = trailing 14-row residual-component shape** | -0.022 | **+0.126** | **+0.151** |
| fund14 (wind+solar+load+thermal part of shape14) | +0.028 | -0.016 | -0.134 |
| sol14 | +0.047 | -0.048 | -0.106 |
| -Ŝ shape (crowd proxy) | -0.100 | -0.011 | +0.042 |
| solreg (rolling solar-shape slope) | +0.034 | +0.102 | -0.010 |
| ridge (shape14, solar, wind, load, Ŝ shapes) | +0.083 | +0.066 | -0.030 |

shape14 = res14 + fund14. In r3 all of shape14's skill sits in its residual part. The fundamental part is noise or anti-persistent, and it cancels the midday signal.

**Increments over the live book.** EUR/day (t); c = 2 MW per EUR unless stated; K = 0.0195:

| candidate | r2 | r3 | r3 ex-top-5 | r3 H1 / H2 | r3 months > 0 | z(r2, r3) |
|---|---|---|---|---|---|---|
| **res14 c=2** | -213 (-1.1) | **+1841 (3.0)** | +1118 | +1626 / +2053 | 6/6 | 1.39 |
| res14 c=2, K 0.03 | -224 (-1.1) | +1713 (2.8) | +995 | +1458 / +1964 | 6/6 | 1.21 |
| res14 c=4 | -616 (-1.6) | +3568 (3.0) | +2081 | +3220 / +3910 | 6/6 | 0.99 |
| res14 c=2, gated L=56 (on only when its own trailing PnL ending D-2 > 0) | -5 (0.0) | +1669 (2.8) | +940 | +1279 / +2053 | 5/5 + Nov off | 1.96 |
| res7 c=2 | -67 (-0.3) | +1977 (2.8) | +1155 | +2074 / +1881 | 6/6 | 1.77 |
| res28 c=2 | -116 (-0.7) | +1074 (1.9) | +382 | | 5/6 | 0.89 |
| shape14 doubled (c=2 more) | -497 (-1.9) | +1857 (2.0) | +698 | +2580 / +1146 | 5/6 (Apr -1.5k) | 0.06 |
| sol14 c=2 | -181 | -631 (-1.0) | -1592 | | | KILL |
| fund14 c=2 | -574 | -82 | -1223 | | | KILL |
| -Ŝ shape c=2 | -1742 (-4.1) | -744 (-0.6) | -2395 | | | KILL |
| -Ŝ midday only c=2 | -1124 (-4.2) | +1308 (1.4) | -29 | | | KILL |
| solreg c=2 | +137 (0.7) | +1435 (1.9) | +364 | | 3/6 | 1.88 |
| ridge c=2 | +920 (3.2) | +940 (1.1) | -161 | | 3/6 | 3.02, but ex-top-5 < 0 |

r3 months for res14 c=2 (EUR/d): Nov +2353, Dec +2455, Jan +457, Feb +3210, Mar +1249, Apr (1-4) +1786.

Other checks:

- **Where res14 earns.** Hours 09-14 give +1593 (t 2.4), and every month is positive. 06-08 gives +281 and 15-18 gives +128. 19-23 gives -161.
- **Against the newer live book** (e2fc631, jump 40 by day plus 20 at night): res14 c=2 gives r3 +1958 (t 3.2), r2 -251 (t -1.3). At K 0.03: +1833 (t 3.0).
- **Freshest days without Ŝ** (2027-04-05..13), standalone 2·res14 tilt: mean +2587 EUR/d, positive on 6 of 9 days.
- **History, no crowd** (`hist.py`; base is 2·shape14 only, cap 180):

  | variant | 2023 | 2024 | r1 | r2 | r3 | t_hist (2023-24) |
  |---|---|---|---|---|---|---|
  | +res14 c=2 | -41 | -197 (-2.0) | -331 (-2.1) | -278 | +2367 (3.5) | **-1.9** |
  | gated L=56 | | | | | | -0.9 |

  The gated version is on 52-56% of hist days and 93% of r3 days.

  The midday residual shape grows with the crowd: 2023 -0.95, 2024 -0.28, r1 -0.30, r2 -1.72, r3 -3.53 EUR/MWh.

## Verdict

- **Mechanism.** At 180 MW the midday negative has two separate causes.
  - Nov-Jan: the field's long mass in the solar hours depresses the residual by 10-12 EUR/MWh, on curves that are flat at midday.
  - Since Feb: a fundamental solar under-forecast by the DA view. The field over-corrected and went short midday, so the residual turned positive there.
  - The r2-era positive midday came from a solar over-forecast bias that has gone. The midday short is fading (Mar/Apr).
- **Predictor.** The trailing residual-component shape (res14) is better than the live trailing spread shape in r3:
  - corr 0.126 vs 0.071;
  - at midday +0.15 vs -0.03;
  - as an increment over the live book, +1.8k EUR/d (t 3.0);
  - stable: every r3 month positive, both halves positive, ex-top-5 +1.1k, K 0.03 +1.7k.
- **Why it is not a pass.** This rests on **r3-only** evidence. The same rule loses in 2023-24 (t -1.9), r1 (-2.1) and r2 (-1.1). That fits a crowd effect that only exists at 180 MW, but it fails Tier A and Tier B.
- **The gated variant** (L=56) removes most of the history loss: r2 0.0, hist -0.9. It is still not Tier B (z 1.96, and the hist sign is negative). Verdict: **PROMISING**.
- **Possible implementation, needs the user's OK.**
  - The bot already loads realised history. res_h = mean over 14 rows ending D-2 of (resid_h - day mean of resid), with resid built from the formula above.
  - Add 2 MW per EUR of res_h to the tilt, with the L=56 own-PnL gate.
  - Rollback: c = 0.
  - Not re-cleared on curves.
- **Caveat on the proxy.** The proxy level is not calibrated: the proxy live book makes +6.1k/d against an actual -0.1k/d in r3, with day-PnL corr 0.48. Treat the increments as linear-proxy estimates.

## Files

- `load.py`: hourly panel (r2 + r3) → `data/mid180_mech/panel.parquet`.
- `mech.py`: decomposition, solar bias, field mass.
- `slope.py`: curve steepness.
- `pred.py`: predictors and book increments.
- `extra.py`: windows, hour blocks, gate, fresh days.
- `hist.py`: residual reconstruction and the 2023-24 / r1 check.
