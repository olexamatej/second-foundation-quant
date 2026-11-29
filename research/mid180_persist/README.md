# mid180_persist: is the r3 midday overpricing persistent, and how is it changing?

No game API calls, no SSH, nothing in bot/ was changed. All inputs were read with GET only:

- the krejzac mirror, refreshed to 833 days (settled through 2027-04-13)
- the VM `rounds/r3/analysis`, fetched in chunks for 2027-02-15..04-17 and cached under `data/mid180_persist/` (git ignores it); it has gate forecasts and realised data
- `data/lead180_oracle/r3_analysis.json` for r3 up to 03-04
- the 2023-24 history archive
- `data/live_forecasts`
- `runs/live/shat_final.jsonl`, `data/shat_full.parquet`

The data covers r3 from 2026-11-23 to 2027-04-17: 146 days, 145 of them complete.

## Method

`build.py` writes one hourly table with these columns:

- spread
- gate provider-mean forecasts for wind, solar and load
- ex-post driver components (wind, solar, load, thermal, residual) in EUR/MWh. For 2025 onward they come from krejzac. For 2023-24 they are rebuilt from the archive using the VM's da_view weights and per-MW coefficients. The rebuilt values match: residual std is 13.3 in history and 14.8 in r1.
- our hourly net

Definitions:

- **rel_h** = spread_h minus the day mean.
- **residual**: the part of rel that the four fundamental forecast errors do not explain. This is the crowd / non-fundamental part.
- **solar-err**: the solar forecast error component.
- **t** is computed over days.

Scripts:

- `persist.py`: hour × month tables, half-months, the same calendar months in 2023-26, slope on solar shape, decomposition.
- `cond.py`: residual by hour, plus sunny/cloudy, weekday, wind and day-sign splits.
- `cand.py`: increments over the live book. q0 is our actual hourly net. The proxy is ΔPnL = Σ dq·s − K((q0+dq)² − q0²), with K 0.0195 and 0.03. Hours 00-05 are left untouched.

Outputs are in `out_*.txt` and `out_cand.csv`.

## 1. Midday by r3 month (rel 09-14, EUR/MWh, t)

| | Nov (8 d) | Dec | Jan | Feb | Mar | Apr (16 d) |
|---|---|---|---|---|---|---|
| rel 09-14 | -7.9 (-1.0) | **-14.3 (-2.4)** | -7.4 (-1.3) | **-19.9 (-2.5)** | -4.6 (-0.5) | -10.2 (-1.2) |
| of which residual (crowd) | -14.5 (-1.8) | **-12.4 (-4.9)** | **-9.8 (-4.4)** | **+5.6 (+1.6)** | **+4.8 (+1.8)** | -0.4 (-0.1) |
| of which solar-err | +2.8 | +3.5 | +6.4 | **-14.1 (-2.2)** | -5.4 | -7.0 |
| raw spread 10-13 (h10..13 means) | -4..-31 | -6..-13 | -10..-25 | -17..-37 | -3..+12 | -2..-8 |

Half-months, rel 09-14:

| 11b | 12a | 12b | 01a | 01b | 02a | 02b | 03a | 03b | 04a |
|---|---|---|---|---|---|---|---|---|---|
| -7.9 | -16.0 | -12.6 | -3.0 | -11.5 | **-34.1 (t -3.5)** | -3.5 | +1.7 | -10.5 | -7.9 |

After 02-15 no half-month has |t| ≥ 1.

**Phases** (midday 09-14):

| phase | rel | residual | solar-err |
|---|---|---|---|
| A 11-23..01-31 | -10.5 (-2.8) | **-11.5 (t -6.6)** | +4.7 |
| B 02-01..04-17 | -11.5 (-2.2) | **+4.2 (t +2.2)** | **-9.1 (-1.8)** |

**Main finding: the crowd overbuy at midday is gone.** Since February the residual has turned positive, so the field now under-prices midday. On sunny days in phase B (top tercile of the gate solar forecast) the residual is **+13.5 (t 5.9)**. The field has adapted, or the leaders' solar-peak short has overshot. Midday rel is still negative in Feb-Apr only because solar out-turned above forecast (Feb t -2.2), and that is fundamental noise, not crowd. In 2023-24 the midday residual is ≈ 0 in every calendar month, between -1.9 and +0.8. In r1/r2 it is -6..+5. Phase A's -11.5 is therefore a clear 180 MW break. It decayed over about 10 weeks.

**The crowd tax has moved, not disappeared.** In April the residual is:

- **negative at night**: 01-05 UTC -12..-15, t -2.5..-3.2
- **positive at 14-15 and in the evening**: 14-15 +14/+12 (t 3.1/3.4); 17-19 +19/+22/+13

In Nov-Jan the pattern was the opposite at the night/late hours: 22-23 was +17..+24, t 3-5.

## 2. Same calendar months elsewhere (rel 09-14)

| | Dec | Jan | Feb | Mar | Apr |
|---|---|---|---|---|---|
| 2023 | -0.7 | +9.2 | +8.6 | -9.0 (-1.5) | +5.3 |
| 2024 | -7.7 | +3.7 | -4.5 | -10.6 (-1.6) | -0.6 |
| 2025 (r1 / r2 Dec) | +1.9 | -5.6 | +21.2 | -5.1 | -7.8 |
| 2026 (r2, 60 MW) | | +10.2 | -7.3 | +13.0 | +15.5 |
| r3 (180 MW) | **-14.3** | -7.4 | **-19.9** | -4.6 | -10.2 |

r3 March and April sit inside the historical range: March was -9 to -11 in both 2023 and 2024. Only Dec and Feb stand out.

The slope of rel on gate solar shape (EUR/MWh per GW, hours 6-18) in r3 by month: Nov -1.0, Dec **-4.6 (t -2.5)**, Jan -1.1, Feb **-3.5 (-2.4)**, Mar -1.8, Apr -1.8 (-1.5). For comparison, March 2023 was -3.7 and 2024 was -3.2 (t -2.4/-2.1). **Midday is not growing with solar into spring.** The per-GW effect is back near the historical spring level.

## 3. What it is tied to (r3, midday 09-14)

- **Solar level**: corr(midday rel, gate solar forecast) = 0.03, and 0.01 within month. Sunny/cloudy terciles do not order rel. They do order the residual: phase A cloudy -17.6 (t -5.5) vs sunny -4.5; phase B cloudy -4.0 vs sunny **+13.5**. Phase A is not a sunny-day effect.
- **Weekday vs weekend**: phase A weekday residual -13.0 (t -5.8), weekend -7.7 (t -3.6). Phase B weekday rel -15.6 (t -2.8), weekend -0.2.
- **Wind**: calm days rel -17.5 (t -3.5), windy days -4.0. Residual -6.3 vs -0.8.
- **Field mood**: the lag-2 day-mean sign is gate-legal. Positive gives rel -14.7, residual -5.3 (t -2.8); negative gives -7.3 / -1.6. On the same day, ex post: the midday drop sits on day-short days (rel -23.6) and the residual on day-long days (-5.3, t -3.0). There is no published field net position per hour, so the ex-post residual is used as the field proxy.

## 4. Live performance after go-live

Go-live dates come from the `shat_final.jsonl` labels:

- nobuy10-13 from 02-22
- shape14x2 from 03-19 (also 03-08..10)
- jump20 from 03-29
- on the VM since about 04-05

Data runs through 04-13.

- **Shape tilt (L1, proxy)**: r3 +2014/d (t 2.1). By month: Nov +0.5k, Dec +4.3k, Jan +1.4k, Feb +3.8k, Mar +0.5k, **Apr -0.6k**. **After 03-19: -1854/d (t -0.8, 29 days).** It earned in the winter crowd phase and is now flat to negative, as expected once the residual flipped. A faster 7-day lookback does not help: S7 r3 -193/d, r2 t -2.0.
- **BUY_OFF 10-13**: L2 is the value of restoring the dropped buys, using Ŝ sizes. r3 -111/d (t -0.1, 60 days with buys). Phase A -1955 (t -2.0), so BUY_OFF helped. Phase B +1119 (t 0.8), so it hurt. After 03-19 -2458 (t -1.2, 12 days), so it helped again. r2 was +1534 (t 2.5), so it hurt there. **Net neutral in r3, a cost in r2.** Not a flip candidate on a recent window.
- **Actual own PnL by block** (impact in price): pre-nobuy r3 10-13 -718/d. nobuy, no shape (02-22..03-18) 10-13 -13/d, total +5.7k/d. nobuy+shape+jump (03-19..04-13) 10-13 -1362/d, total -1.5k/d. Our mean net at 10-13 went from +11.5 to -17.8 MW. We are now short midday just as the residual turned positive. The overlays are confounded, so read this as a direction, not a test.

## 5. Increments over the live book (K 0.0195; K 0.03 in out_cand.txt)

| cand | rule | hist 2023-24 t | r3 EUR/d (t) | ex-top-5 | months+ / halves+ | A / B | z | verdict |
|---|---|---|---|---|---|---|---|---|
| C5 solar_adapt L28 c10 | ±10 MW/GW solar shape, sign of trailing-28d solar-shape PnL (D-2) | +0.8 | +5072 (2.5) | +2828 | 6/6, 10/11 | +3353 / +6630 | 2.30 (K.03: 1.98) | **PASS_B** (marginal; c10 is about ±60 MW at the spring noon) |
| E1 residual-shape tilt x2 | +2 MW per EUR of 14-day residual hour shape (D-2) | -1.5 (r1 -2.1) | +2442 (3.6) | +1650 | 6/6, 10/11 | +2125 / +2737 | 1.51 | **PROMISING**: r3-only, stable in every month and in both phases; history is negative |
| E1x1 | +1 MW/EUR | -1.3 | +1256 (3.7) | +860 | 6/6, 11/11 | | 1.68 | PROMISING |
| E1x2 + C5 | both | +0.6 | +7350 (3.4) | +4765 | 6/6, 10/11 | +5113 / +9438 | 2.84 | PROMISING (Tier B arithmetic passes, but the E1 leg's history is negative) |
| E2 swap shape14 → residual shape14 | | -3.3 | -7 (0.0) | -1014 | 3/6 | | -2.35 | KILL |
| S7 shape 7d instead of 14d | | -0.2 (r2 -2.0) | -193 (-0.2) | -1099 | 2/6 | | -0.28 | KILL |
| C1 static solar short c10 (reference) | | -1.0 (r2 -2.2) | +4638 (2.3) | +2237 | 6/6 | | 0.92 | KILL (history sign flips) |

r3 day-PnL correlations: E1 ~ C5 0.05, E1 ~ live shape 0.29, C5 ~ live shape 0.54.

**Why E1 is interesting.** The 14-day shape of the residual is the crowd part of the hour shape. It survived the A→B sign flip because it adapts: it earned +2.1k in phase A and +2.7k in phase B. Using spread shape instead mixes in solar and wind error noise. That is why the live shape tilt faded while E1 did not. History and r1 are mildly negative, because without a crowd the residual shape does not persist. **This rests on r3-only evidence.** By the within-r3 stability test it is the steadiest signal here: every month positive, 10 or 11 of 11 half-months positive.

Implementation caveat: E1 needs D-2 realised wind, solar, load and thermal at the gate (lag 2 is gate-legal). Check that the bot's brief or history feed has them.

**Why C5 still passes.** Its sign stayed short through spring. In phase B it earns from solar out-turning above forecast, not from the crowd: the residual is now positive at midday. So the recent profit (Feb +10.1k, Apr +8.1k) is partly luck on the solar error. At K 0.03, z is 1.98.

## Bottom line

- The 180 MW midday crowd overbuy was real and large in Nov-Jan: residual -11.5, t -6.6, with history ≈ 0. **It reversed from February.** The midday residual is now +4 overall and +13.5 on sunny days.
- Midday rel is still negative only because of solar forecast errors, which r3 March and April share with 2023-24.
- The live shape tilt has been about -1.9k/d since it went live (t -0.8). BUY_OFF is neutral in r3.
- Do not scale up midday shorts. If anything, replace the static midday logic with an adaptive crowd signal: E1, residual shape, at 1-2 MW/EUR. It is r3-only and needs the user's OK plus a gate-data check.
