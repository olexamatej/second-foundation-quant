# sf_weekend — Sunday/weekend sizing @60 MW: all 4 FAIL (see PREREG.md)
Harness research/sf60_conf/conf.py via wk.py; hist base 7,889,550 (reproduces 7.89M, 550 d); live replay base 2503k, 235 d.

| variant | hist Δ k€ | hist t | hist ex-top5 | live Δ k€ | live t | live ex-top5 | live from 07-31 | verdict |
|---|---|---|---|---|---|---|---|---|
| sun05 | −3.5 | −0.25 | −18.3 | −1.1 | −0.11 | −17.5 | +6.4 | FAIL |
| sun0 | −903.4 | −3.31 | −1155.9 | +153.2 | +0.52 | −306.3 | +225.1 | FAIL |
| wkd05 | +5.9 | +0.27 | −21.2 | −16.1 | −0.79 | −36.1 | +12.8 | FAIL |
| wkd0 | −2192.6 | −5.16 | −2445.1 | −307.6 | −0.80 | −768.1 | +189.3 | FAIL |

History base PnL by day type (k€; mean k€/day):
| year | weekday | Sat | Sun | weekend share of PnL | weekend share of days |
|---|---|---|---|---|---|
| 2023 (184 d) | 1706 (13.1/d) | 312 (11.6/d) | 434 (16.1/d) | 30 % | 29 % |
| 2024 (366 d) | 3991 (15.2/d) | 977 (18.8/d) | 469 (9.0/d) | 27 % | 28 % |

Historically, weekends earned in line with their share of days, and 2023 Sundays were the best day type. Halving is a
wash (±6k on 7.9M). Going flat throws away 0.9–2.2M in history (t −3.3/−5.2). On the live replay, only the post-hoc window
from 07-31 favours cutting; Jan–Jul weekends paid. The Q4 weekend loss looks like recent Ŝ skill decay (weekend corr <0),
not a structural weekend effect. Not deployable as a calendar rule.
