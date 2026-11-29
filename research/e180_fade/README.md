# e180_fade: fading the predicted crowd by hour

Research only. No game API calls, no SSH, `bot/` untouched, no live change proposed.

**Verdict: KILL for all six pre-registered candidates. No live change.**
- The crowd is forecastable at the gate. But almost all of the forecastable part is Ŝ itself, and fading that means shorting our own signal.
- The part of the forecast that is not Ŝ (trailing hourly residual) predicts the DA residual. It does not predict the spread.
- The one r3 gain (deviation fade, t 2.57, 6/6 months positive) comes entirely from hours 09–14. That is the midday-overbought effect, which another workflow is studying. With 09–14 removed it is −196 EUR/d. It also loses in hist (t −2.2) and in r1 (t −5.2).

## Data and proxies
- **krejzac mirror**, refreshed to 2027-04-30. r3 has 159 settled days, including March and April. Per hour it gives the spread `y`, DA, the dashboard's spread components, and our net `n`. Per day it gives every other team's `implied_avg_mw`, which we sum into `field_mw`.
- **Ŝ:**
  - r1/r2: `data/dayside3_field/hourly.parquet`.
  - r3 up to 2027-04-04: `runs/live/shat_final.jsonl` (the gate Ŝ as logged).
  - Archive 2023-07..2024-12: `data/dayside2_size/hist.parquet`.
- **Decoded crowd** (other teams' filled DA MW per hour, from the released curves): r1/r2 only, because the curves stop on 2026-12-02. I used it only to validate the forecast, never as an input.
- **History 2023-24** (`prices_hourly`): the residual is recomputed with the dashboard constants. There are no teams in history, so it works as a placebo era.
- **Hourly crowd proxy:** `res` = spread − fundamental components.
  - On r1/r2, corr(res, decoded crowd) = −0.50 / −0.69, with a slope of −3.1 to −3.2 EUR/MWh per 100 MW.
  - So `crowd ≈ −res / 0.036`, and a fade of size `c·pred_res` equals `−c·0.036·pred_crowd`.

## Pre-registered candidates
All candidates were fixed before any PnL was computed (header of `fade.py`).
- Common settings:
  - c = 2 MW per EUR/MWh, the same scale as the live shape tilt.
  - Hours 00–05 off.
  - Every input lagged at least 2 days.
  - All fits are walk-forward, with targets ≤ D−2.

| name | prediction for day D, hour h |
|---|---|
| F_stat | static per-hour fade: trailing 28-day mean residual of hour h |
| F_dev | the same, demeaned by day (the shape of the crowd pressure) |
| F_lvl | trailing 7-day mean of the day-mean residual, flat over 06–23 |
| F_fld | q = −0.1 · mean(field_mw over D−8..D−2), flat over 06–23 |
| F_S | walk-forward OLS res ~ Ŝ_h over 60 days. This is the crowd predicted from our Ŝ |
| F_all | walk-forward OLS res ~ Ŝ_h + res_{D−2,h} + hour + day-of-week dummies |
| SHAPE (ref) | the live tilt: 2 × trailing-14 shape of y. Comparison only, not a candidate |

**Increment** = q·y − K·q·(n+q), with K = 0.0195 for own impact. n is our logged net, and the combined book is clipped to the era cap. History uses n = 0 and cap 180.
- The sensitivities (c 1/4, window 14/56, K 0.03) were not used for selection.
- Caveat: this is a linear proxy with no re-clear and no crowd response to our extra MW.

## 1. Can we forecast the field's hourly net? Yes, and the forecast is mostly Ŝ
Correlations over hours 06–23, walk-forward (`out_fade.txt`):

| predictor | r1 corr with decoded crowd | r2 corr with decoded crowd | r3 corr with residual | r3 corr with spread y |
|---|---|---|---|---|
| F_S (Ŝ only) | −0.69 | −0.69 | +0.53 | +0.01 |
| F_all (+ lagged residual, hour, day of week) | −0.71 | −0.69 | +0.52 | +0.00 |
| F_stat (trailing hourly residual) | −0.30 | −0.29 | +0.33 | +0.10 |
| F_dev | −0.25 | −0.21 | +0.17 | +0.07 |

- Lagged field net, hour of day and day of week add almost nothing on top of Ŝ: −0.709 against −0.692.
- The predicted residual barely predicts y. The fundamental part offsets it: in r2, F_stat has corr +0.33 with the residual but −0.03 with y.

## 2. Increment over the live book, EUR/day (t), K 0.0195

| cand | hist | r1 | r2 | r3 (n days) | r3 halves t | r3 ex-top-5 | r3 worst day | r3 months (k€/d) Nov..Apr | verdict |
|---|---|---|---|---|---|---|---|---|---|
| F_stat | +11 (0.09) | −1184 (−4.10) | −749 (−1.40) | +3334 (1.82, 159) | 1.56 / 0.99 | +201k | −60k | +8.6 −0.2 +6.8 +1.9 +6.3 +0.2 | KILL |
| F_dev | −117 (−2.21) | −638 (−5.21) | −292 (−1.01) | +1481 (2.57, 159) | 2.55 / 1.04 | +115k | −21k | +2.6 +1.3 +1.3 +3.5 +0.8 +0.4 | KILL |
| F_lvl | +426 (2.45) | −1249 (−3.76) | −372 (−0.60) | +1259 (0.73, 159) | 0.75 / 0.24 | −115k | −64k | +9.5 +1.8 +1.1 −2.8 +2.5 +1.2 | KILL |
| F_fld | n/a | −1583 (−3.31) | −34 (−0.05) | +5289 (1.29, 111) | 0.65 / 1.31 | −44k | −138k | +13.8 +6.7 +0.1 +1.4 +14.8 −1.6 | KILL |
| F_S | +361 (3.85) | −1345 (−3.33) | −2647 (−2.92) | +162 (0.06, 133) | 0.33 / −0.25 | −348k | −135k | +23.5 −6.2 +3.0 +5.9 −9.2 +13.5 | KILL |
| F_all | +226 (1.50) | −1472 (−3.21) | −2651 (−2.82) | −132 (−0.04, 133) | 0.71 / −0.68 | −415k | −153k | +25.2 −5.5 +4.6 +7.1 −14.1 +11.3 | KILL |
| SHAPE (ref) | +520 (1.58) | −836 (−1.47) | −251 (−0.49) | +1683 (1.81, 159) | 2.93 / 0.24 | +95k | −36k | +0.4 +4.3 +1.4 +3.8 +0.6 −1.2 | (live) |

- **F_lvl and F_S meet the Tier B arithmetic but are KILL.**
  - F_lvl: z 2.25. It loses in r1 at t −3.8 and its r3 ex-top-5 is negative.
  - F_S: z 2.76, but the r3 part is t 0.06. In history its sign comes from Ŝ, not from any crowd, because history has no teams. It loses at t ≈ −3 in both r1 and r2.
  - Fading Ŝ-predicted crowd is the same as cutting or reversing β. It matches `lead180_size`: the optimal β at r3 is about 0, and Ŝ still pays in r1/r2.
- **K 0.03** (`out_fade_K003.txt`) leaves every number within a few percent. No verdict changes.
- **Sensitivity** (c 1/4, N 14/56):
  - F_dev N14 reaches r3 t 3.50, but hist is t −1.53 and r1 is t −5.0.
  - F_stat N14 reaches z 2.40, but r1 is t −3.7 and r2 is t −1.6.
  - None of these are picks.

## 3. Is the fade the same thing as the shape tilt?
Partly, and only in r3.
- Corr(F_dev, SHAPE) over 06–23: r3 +0.37, r2 −0.08, hist +0.15.
- Stacked on top of SHAPE, F_dev still adds +1403 EUR/d (t 2.44) in r3, so in r3 it is not just the tilt.
- But its r3 gain sits only in 09–14 (`out_extra.txt`):

| r3 block | F_stat | F_dev | SHAPE |
|---|---|---|---|
| 06–08 | −202 (−0.62) | −76 (−0.51) | +180 (0.59) |
| 09–14 | **+2355 (1.99)** | **+1678 (2.64)** | +458 (0.53) |
| 15–18 | +474 (1.04) | −112 (−0.67) | +455 (1.24) |
| 19–23 | +707 (2.04) | −8 (−0.03) | +591 (1.37) |

- With 09–14 removed, F_dev is −196/d (t −0.52, 2/6 months positive) and F_stat is +979 (t 1.12, ex-top-5 +15k). Both are KILL.
- The fade's r3 edge is therefore the midday-overbought pattern. It is not a general hour-by-hour crowd fade. That pattern belongs to the midday workflow (`lead180_reverse`), and it is r3-only: F_dev is negative in hist and r1. Proposing it from this angle would break the no-recent-window rule.

## Fix search (after the first pass, labelled post-hoc)
These variants were tried after the first results, to look for a fix rather than only kill:
- stacked on SHAPE
- midday removed
- windows N14/N56
- sizes c 1 and c 4

None gives a same-sign result in hist, r1 and r2 with r3 ex-top-5 > 0. The structural reason: the crowd's hourly pressure we can see at the gate is (a) a multiple of Ŝ, which fundamentals still reward, or (b) a residual pattern that the fundamental part of the spread cancels outside midday.

## Files
- `build.py`: builds the panel into `data/e180_fade/` (live.parquet, hist.parquet, days.parquet).
- `fade.py [K]`: the forecast-quality and pre-registered increment tables (`out_fade.txt`, `out_fade_K003.txt`).
- `extra.py`: post-hoc stacking, midday removal and block attribution (`out_extra.txt`).

Run with `.venv/bin/python -I research/e180_fade/<script>.py`.
