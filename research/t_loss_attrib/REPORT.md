# t_loss_attrib: why the live book loses since 2028-02-15 (research only, nothing applied)

Data: r3_live.csv (to 03-01 12h; 03-01/03-02 dropped as partial), bot.out (per-day shape, jz, errors), shat_final.jsonl
(post-tilt S_hat per product), mirror /teams (05:38). The book was the same code in both windows (last bot/ commit 2a9c2b4, 04:37).

## PnL by window (EUR/d)
pre 01-15..02-14 (n31) +20.2k; 02-01..02-14 +28.2k; post 02-15..02-29 (n15) -37.9k (t -1.9).

## Leg attribution (proxy: leg MW from logs x spread, scaled by fitted slope q_net~q_target 1.36 post / 1.60 pre)
| leg | pre 02-01..14 | post 02-15..29 |
|---|---|---|
| S_hat residual (q_target - shape - jump) | +21.4k | +0.3k |
| shape14x2 | +1.9k | -8.0k |
| wind jump (day 80z + night 40z) | +1.4k | -15.2k |
| R_hat MM core + extras (actual - sum of target legs) | +2.7k | -13.0k |
| actual | +28.2k | -36.3k |
Lower bound for the scale (0.6 instead of the slope): shape -3.3k, jump -6.3k.

## By hour (post, EUR/d)
00-05 night jump book -10.1k (every hour negative); 13-14 -12.0k together; 09-10 -3.5k; 15 -2.6k; 17-23 roughly 0 to +.
Midday block 10-16 went from +5.9k/d to -22.9k/d.

## Operational finding: game API 429s
bot.out marks "book without feeds" (no forecasts/notices -> v2 no-extras model, thermal without notices) or
"data: 429" (stale round data). Post window: 5 of 15 days, back to back 02-22..02-26: -73.5k/d, other 10 days -20.1k/d.
Over all 120 logged days: error days -13k/d (n14) vs ok +22.5k/d (n106), Welch t -1.47, and the 8 pre-window error days
were +37.7k/d. So this is plausible, not proven; roughly a third of the post loss sits on those days.

## Regime checks
- Solar/midday: post midday (10-15) spread +7.0 EUR, positive on 40% of days; DA solar view 11.2 GW, error +83 MW. Not one-signed.
  In 2026 and 2027 the 10-16 spread flipped from negative in Jan to positive in Feb-Mar; in 2028 it was already positive in Jan (+10.8).
- Shape lag: corr(shape14 tilt, realised hour deviation) by month Sep..Feb: -0.09 -0.02 -0.08 +0.10 -0.07 -0.12. The tilt has had no
  predictive power for 6 months; it loses in Feb, but no flip by the hour.
- Crowd: /teams daily covers only 02-28..03-05. 03-05: we -62k, rank 20, 19 teams beat us, "one_sided_sell", wind, wrong-side
  cost 211k. 7-day window: we are rank 1 (+452k, 6/7 days +), so no lasting crowd squeeze is visible. No pre-window rival data.
- Year earlier, same window: 2027 02-15..03-15 (180 MW, the book of that time) +2.3k/d (t 0.7); 2026 (60 MW) +6.7k/d raw (+20k scaled).
  Neither had a drawdown, so no seasonal precedent.

## Fix candidates (pre-registered, increments over the live net, linear proxy)
| config | R2a | R2b | R3 | newest 60 | post 02-15 | R3 ex5 | z | verdict |
|---|---|---|---|---|---|---|---|---|
| shape 7 d x2 | -2.1k | -1.5k (t-2.3) | -0.1k | -0.9k | -1.0k | -0.6k | -1.71 | KILL |
| shape 28 d x2 | -2.6k | -0.1k | -0.4k | +1.6k | +4.6k (t2.6) | -0.7k | -0.97 | KILL |
| shape 14 d x1 | -2.7k | -0.4k | -0.4k | +1.3k (t2.1) | +3.1k (t2.4) | -0.7k | -1.93 | KILL (recent-window flip) |
(K 0.0195; K 0.03 the same to within 0.2k.)
