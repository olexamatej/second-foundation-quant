# runaway_solar_load: does Meow's (and EQF's) edge come from predictable solar/load errors?  Verdict: KILL

Data: the shared VM dataset `data/lead180_runaway/` (r3, 2026-11-23..2027-09-18, 300 days). Nothing was read from krejzac,
no game API was called, and nothing in bot/ changed. Scripts: `step1.py` (exposure), `pred.py` (predictors, which caches
hourly solar/load tables into `data/runaway_solar_load/`), `step2.py` (explanation and increment; output in `out_step2.txt`
and `out_incr.csv`). Runaway window = 05-15+ (127 d); "pre" = 11-23..05-14 (173 d).

## Step 1: exposure (ex post, not tradable)
Correlation of team day PnL with the day sum of each VM spread component:

| window | team | c_wind | c_solar | c_load | OOS R2 (expanding, solar+load) |
|---|---|---:|---:|---:|---:|
| pre | EQF | -0.13 | **-0.27** | +0.03 | -0.00 |
| pre | Meow | -0.09 | -0.13 | +0.10 | -0.09 |
| run | EQF | -0.24 | **+0.35** | -0.05 | 0.12 |
| run | Meow | -0.09 | **+0.44** | +0.14 | 0.23 |
| run | us | -0.02 | +0.28 | +0.05 | 0.02 |

In the runaway window both leaders carry a solar-component exposure (before it, the sign was the opposite). It is
mostly **midday long exposure**: Meow's day PnL corr with the sum of the 09-16 h spread is +0.42 (other hours +0.11), and
EQF's is +0.27 (other hours -0.12). Monthly mean c_solar flips sign (Apr -291, May +178, Jun -82, Aug +328, Sep -318), so
the leaders gain no persistent solar bias.

## Is the solar/load error predictable at gate? (`pred.py`, corr with day-mean actual - da_view)
| predictor (gate-legal) | solar pre | solar run | load pre | load run |
|---|---:|---:|---:|---:|
| mean provider - DA view | -0.10 | +0.07 | +0.00 | -0.04 |
| lowest trailing-MAE provider (lag 2, 14 d) - view | -0.16 | +0.11 | +0.16 | +0.18 |
| trailing error, lag 2, 7 d | +0.08 | +0.17 | +0.35 | -0.08 |
| trailing error, lag 2, 28 d | +0.13 | -0.25 | +0.40 | +0.07 |

Solar has no stable predictor, because the signs flip between windows. The load trailing bias works pre (0.35-0.40) but
dies in the runaway window. Predicted components (provider deviation x spread_per_mw, day sum) correlate with rival PnL
at |r| <= 0.19 in both windows (run: Meow ps_mean +0.19, ps_best -0.05, pl_best -0.04). So **predicted solar/load error
does not explain the leaders' PnL**.

## Step 2: pre-registered increment (one try, 3 points), on our live settled book `our_net`
dq_h = clip(g * pred_h, +-40 MW), pred_h = (lowest-MAE provider - DA view)_h * spread_per_mw_h; netted, cap 180;
delta = dq*s - K*dq*(q+dq). This is r3 only: the hist panel has no live book or spread_per_mw, so no t_hist, so not Tier A.

| arm | K | mean EUR/d (t) | H1 / H2 | newest 60 (t) | ex-top-5 | worst day |
|---|---|---:|---:|---:|---:|---:|
| load g=2 | 0.0195 | -129 (-0.13) | +841 / -1098 | -423 (-0.28) | -1067 | -67.5k |
| load g=4 | 0.0195 | -118 (-0.09) | +1383 / -1618 | -1288 (-0.58) | -1170 | -72.6k |
| solar g=2 | 0.0195 | -1507 (-1.49) | -629 / -2385 | -4455 (-1.86) | -2330 | -68.6k |
| load g=2 | 0.03 | -194 (-0.20) | | -417 | -1130 | -67.7k |
| load g=4 | 0.03 | -255 (-0.19) | | -1330 | -1306 | -72.7k |
| solar g=2 | 0.03 | -1579 (-1.56) | | -4500 | -2399 | -68.6k |

Monthly values are in `out_step2.txt`. All arms are negative and fail both tiers.

## Conclusion
The solar/load angle does not explain the runaway. The leaders' runaway-window solar correlation is a midday-long exposure
that happened to pay, not a forecast-error prediction we could reproduce at gate. Our own book already carries the same
exposure (corr +0.28). Next angles: day selection/hour allocation (EQF), midday sizing.
