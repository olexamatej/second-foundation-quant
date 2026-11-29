# SF60 diag, angle C: own and crowd impact at 60 MW, sizing at 180 MW

Run: `.venv/bin/python research/live_impact/run.py` (fetches curves and refreshes `out/hours.csv`), then
`.venv/bin/python -I research/sf60_diag/impact/analyze.py /tmp/sf60/pnl.jsonl > research/sf60_diag/impact/out.txt`.
Data: 211 days at 20 MW, 38 days at 60 MW (2025-07-31..09-06; curves cover 35 of them). Full output is in `out.txt`.

## Measured impact (live curves, `research/live_impact/RESULTS.md`, phase60 row)
- DA price-taker K at 180 MW: **+0.0098 ± 0.0007** (R = 1.14 vs history 0.0086). The DA shift from our actual orders is +0.0091 ± 0.0007/MW,
  which costs +0.46 EUR/MWh at our mean |q| of 50 MW.
- Spread vs total net flow (= K_DA + K_real, day fixed effects, day-clustered SE): **−0.0222 ± 0.0027** (95 % CI 0.017–0.028).
  The bot's total is 0.0087 + 0.0195 = 0.028, at the upper edge of that CI. K_real alone is −0.0137 ± 0.0030, versus −0.0195 in the bot.
- Our own flow coefficient by itself is unidentified (±0.027) because our within-day flow sd is only 16 MW.

## The 60 MW collapse is a regime change, not impact
| sample | EUR/day | edge EUR/MWh | hit rate |
|---|---:|---:|---:|
| 20 MW, all 211 days | 4 269 | 12.6 | 60 % |
| **20 MW, July 2025 (same season)** | **−87** | **−0.25** | 50 % |
| 60 MW, 38 days | 4 086 | 3.65 (day mean 2.6 ± 5.7) | 47 % |

Edge had already gone to zero at 20 MW in July. Our own impact at 50 MW is about 1.1–1.4 EUR/MWh (K 0.022–0.028), well short of
the 9 EUR/MWh drop from the 20 MW average.

## The crowd trades our side but does not erode our edge
Other teams' filled flow lands on our side in 83 % of hours (corr +0.70). Its mean is 142 MW at 20 MW and 367 MW at 60 MW.
Our edge *rises* with that same-side crowd (slope +0.033 ± 0.015 EUR/MWh per MW at 60 MW; edge by crowd quartile −10, −6, +3, +22).
Agreement with the crowd behaves like signal confirmation, not erosion. The "crowd ×2/×3" rows in `out.txt` apply the −0.016 spread
slope on others causally. Given this sign they are a pessimistic stress test, not a forecast.

## 180 MW grid (EUR/day over the 38 live 60 MW days; q180 = min(180, 3·m·|q60|), gross edge = net edge + K·|q60|)
| K \ m | 0.25 | 0.5 | 0.75 | 1.0 | m* |
|---|---:|---:|---:|---:|---:|
| 0.0087 | 3 165 | 5 731 | 7 698 | 9 066 | 1.45 |
| 0.020 | 3 294 | 5 212 | 5 754 | 4 919 | 0.72 |
| 0.028 (bot) | 3 386 | 4 845 | 4 377 | 1 983 | 0.56 |
| **0.0222 (measured)** | 3 319 | 5 111 | **5 375** | 4 111 | **0.67** (CI 0.57–0.83) |

Paired over days at K 0.0222, m 0.5 minus m 1.0 = +1 000 ± 9 650 EUR/day: no statistical power. The surface is flat for
m 0.5–0.75 and falls at m 1.0. The 0.0087 row ignores the realised-side impact, which the live data reject.

## Verdict
For 180 MW, size at about **0.6–0.75 of a linear 3× scale-up**. In the bot's terms, size with the total K ≈ 0.025–0.028:
q = min(cap, |Ŝ|/(2·0.028)) instead of |Ŝ|/(2·0.0195), or cap the per-product total at about 120–135 MW. At the measured K,
the current K_REAL = 0.0195 sizes about 1.15–1.4× above optimal. That is mildly over-sized, and the cost is mostly downside variance.
Confidence: medium on K (CI ±25 %), low on the edge level (2.6 ± 5.7 EUR/MWh per day). The rank loss comes from the signal regime,
not from sizing.
