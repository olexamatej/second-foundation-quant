```
curve days 2025-01-01..2025-02-17 (48), with outlook (cap estimate + resid): 43; max team step 130.0 MW (limit 20 on all days)

## others_lim: mean -20.1 sd 74.6 MW, days 48
hour profile (MW): 00:-44 01:-44 02:-49 03:-45 04:-51 05:-27 06:+23 07:+32 08:+28 09:+9 10:-12 11:-20 12:-18 13:-13 14:-0 15:+16 16:+5 17:+7 18:-7 19:-25 20:-47 21:-56 22:-75 23:-72
stability: corr(first half, second half) +0.95; corr(odd, even days) +0.93; hour-mean share of var 0.17; day-mean share 0.49
first half: -8 -11 -19 -21 -28 +4 +34 +49 +46 +35 +17 +7 +8 +17 +21 +44 +29 +20 +14 +1 -14 -26 -30 -31
second half: -80 -77 -79 -68 -73 -58 +12 +14 +10 -16 -40 -46 -43 -43 -22 -11 -20 -7 -27 -52 -81 -86 -119 -112
F̂ (expanding hour mean ≤ D−2): corr(F̂, F) +0.44, OOS R² vs level-only +0.15, n 1104

## others: mean +31.5 sd 91.6 MW, days 43
hour profile (MW): 00:-8 01:-6 02:-9 03:-1 04:-13 05:+26 06:+96 07:+116 08:+109 09:+79 10:+32 11:+33 12:+34 13:+31 14:+50 15:+86 16:+82 17:+66 18:+50 19:+25 20:-7 21:-25 22:-44 23:-47
stability: corr(first half, second half) +0.90; corr(odd, even days) +0.97; hour-mean share of var 0.27; day-mean share 0.43
first half: +21 +23 +6 +4 +3 +33 +82 +108 +105 +87 +62 +60 +60 +68 +63 +97 +83 +62 +57 +25 +2 -10 -13 -16
second half: -36 -33 -24 -6 -27 +19 +109 +125 +112 +71 +4 +7 +7 -5 +37 +76 +80 +70 +42 +26 -17 -40 -75 -79
F̂ (expanding hour mean ≤ D−2): corr(F̂, F) +0.47, OOS R² vs level-only +0.22, n 972

## residual (realised − DA − fundamentals) on crowd flow, cluster-by-day SE, 90% CI
resid ~ others      pooled: -0.0049 ± 0.0095  90% CI [-0.0205, +0.0107]  n 1020 G 43
resid ~ others      day-FE: +0.0032 ± 0.0078  90% CI [-0.0096, +0.0159]  n 1020 G 43
resid ~ others_lim  pooled: -0.0041 ± 0.0098  90% CI [-0.0202, +0.0121]  n 1020 G 43
resid ~ others_lim  day-FE: +0.0127 ± 0.0102  90% CI [-0.0041, +0.0294]  n 1020 G 43
resid ~ buy_cap_est pooled: -0.0073 ± 0.0174  90% CI [-0.0359, +0.0214]  n 1020 G 43
resid ~ buy_cap_est day-FE: -0.0094 ± 0.0145  90% CI [-0.0333, +0.0144]  n 1020 G 43
resid ~ own_fill    pooled: -0.0251 ± 0.0672  90% CI [-0.1356, +0.0854]  n 1020 G 43
resid ~ own_fill    day-FE: +0.0478 ± 0.0596  90% CI [-0.0502, +0.1458]  n 1020 G 43
resid ~ in-sample hour profile of others: -0.0172 ± 0.0109 (n 1020, G 43) — hour-level identification only
```
