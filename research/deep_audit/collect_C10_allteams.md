# C10 all-team audit: collector output

Generated 2026-11-29 from data/krejzac (fetched 01:49 UTC refresh). Data collector only; opinions are in the last section.
Our team: **bahnaci.cz**. Days: 542 (rounds 1..542), 2025-01-01..2026-06-26. Phase 20 MW = rounds 1-211 (2025-01-01..2025-07-30, n=211); phase 60 MW = rounds 212-542 (2025-07-31..2026-06-26, n=331). Phase 180 MW: 0 rounds so far.
Phase derivation: overview `cap_mw` is NOT chronological (labels 20 up to 2025-11-30, 60 from 2025-07-31) so it is ignored. Our gross MWh is <=480 (=20MW*24h) for rounds 1-211 and >480 from round 212 on; runs/live/pnl.jsonl submitted_utc agrees (round 106 @21:14 UTC, round 313 @23:50 UTC; 206 rounds 107-312 have no pnl.jsonl row, played in the 21:14-23:50 gap). Caveat: overview `our_pnl_eur` differs from pnl.jsonl pnl_eur by up to 54.9k on a day; all numbers below use the all-team overview/days files.
Leaders (top-5 by total PnL over 542 days): ['Els Quantre Fantàstics', 'fritezovane opice', 'Gaians', 'aLLMighty aLLMonds', '2Good2BeTrue'].



## 1. Per team, per phase

### Phase 20 MW (n=211 days). Rank column = rank by phase total. pnl_per_mwh uses only days with implied_avg_mw (coverage `mw_cov`).

| rank | team | total | eur_day | tstat | implied_mw | mw_cov | pnl_per_mwh | oracle_cap | corr_us | top_style | hit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | bahnaci.cz | 900843.11 | 4269.40 | 4.94 | -2.62 | 0.43 |  | 19.75 |  | Smíšená pozice (45%) | 0.68 |
| 2 | aLLMighty aLLMonds | 872628.35 | 4135.68 | 3.85 | -3.25 | 0.43 |  | 18.36 | 0.57 | Plný prodej (32%) | 0.60 |
| 3 | Mixstars | 857192.27 | 4062.52 | 4.29 | -7.06 | 0.43 |  | 19.05 | 0.61 | Smíšená pozice (35%) | 0.61 |
| 4 | Pastikari | 844198.07 | 4000.94 | 4.88 | -3.14 | 0.43 |  | 18.95 | 0.52 | Smíšená pozice (41%) | 0.63 |
| 5 | Els Quantre Fantàstics | 833909.89 | 3952.18 | 3.98 | -6.16 | 0.43 |  | 18.25 | 0.61 | Plný prodej (29%) | 0.62 |
| 6 | gex | 751536.66 | 3561.79 | 3.87 | -5.15 | 0.43 |  | 17.16 | 0.67 | Smíšená pozice (33%) | 0.58 |
| 7 | 2Good2BeTrue | 703156.57 | 3332.50 | 4.02 | -9.37 | 0.43 |  | 15.60 | 0.45 | Smíšená pozice (43%) | 0.66 |
| 8 | nahé op(i)ce | 702646.95 | 3330.08 | 3.43 | -5.67 | 0.43 |  | 14.52 | 0.55 | Smíšená pozice (35%) | 0.61 |
| 9 | Gaians | 698179.63 | 3308.91 | 3.49 | -7.13 | 0.43 |  | 17.40 | 0.64 | Smíšená pozice (35%) | 0.63 |
| 10 | fritezovane opice | 609701.88 | 2889.58 | 3.31 | -5.61 | 0.43 |  | 11.83 | 0.53 | Smíšená pozice (33%) | 0.55 |
| 11 | Watt Street | 594043.07 | 2815.37 | 3.44 | -4.99 | 0.43 |  | 11.68 | 0.44 | Smíšená pozice (35%) | 0.58 |
| 12 | Meow | 462075.03 | 2189.93 | 2.60 | -4.41 | 0.43 |  | 10.31 | 0.61 | Smíšená pozice (45%) | 0.57 |
| 13 | Bazar | 444198.70 | 2105.21 | 2.47 | -3.98 | 0.43 |  | 11.33 | 0.57 | Smíšená pozice (38%) | 0.56 |
| 14 | Margin Call Me | 425601.63 | 2017.07 | 2.46 | 0.44 | 0.43 | 120.80 | 11.83 | 0.23 | Smíšená pozice (37%) | 0.65 |
| 15 | qs595 | 409418.68 | 1940.37 | 2.70 | -1.29 | 0.43 |  | 7.55 | 0.35 | Smíšená pozice (48%) | 0.57 |
| 16 | Lož nemá nohy | 351942.04 | 1667.97 | 2.10 | -3.83 | 0.43 |  | 9.96 | 0.34 | Smíšená pozice (31%) | 0.51 |
| 17 | Shift Happens | 345758.35 | 1638.67 | 2.08 | -2.76 | 0.43 |  | 8.22 | 0.59 | Smíšená pozice (42%) | 0.62 |
| 18 | U235 | 326762.41 | 1548.64 | 2.73 | 0.63 | 0.43 | 72.68 | 7.11 | 0.35 | Smíšená pozice (49%) | 0.61 |
| 19 | Optimize to Monetize | 313426.54 | 1485.43 | 2.00 | -7.73 | 0.43 |  | 6.95 | 0.15 | Smíšená pozice (45%) | 0.52 |
| 20 | Haminka mnaminka | 284344.08 | 1347.60 | 2.11 | -2.28 | 0.43 |  | 6.23 | 0.45 | Smíšená pozice (35%) | 0.44 |
| 21 | Lambda Mačka | 39059.60 | 185.12 | 0.28 | -3.12 | 0.43 |  | 1.30 | 0.40 | Smíšená pozice (33%) | 0.36 |

### Phase 60 MW (n=331 days). Rank column = rank by phase total. pnl_per_mwh uses only days with implied_avg_mw (coverage `mw_cov`).

| rank | team | total | eur_day | tstat | implied_mw | mw_cov | pnl_per_mwh | oracle_cap | corr_us | top_style | hit |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | fritezovane opice | 1988280.42 | 6006.89 | 2.99 | 0.14 | 0.42 | 2098.11 | 8.48 | 0.51 | Smíšená pozice (40%) | 0.56 |
| 2 | Els Quantre Fantàstics | 1836851.62 | 5549.40 | 2.48 | -0.90 | 0.42 |  | 10.21 | 0.68 | Smíšená pozice (35%) | 0.58 |
| 3 | Gaians | 1548051.27 | 4676.89 | 2.33 | 2.30 | 0.42 | 149.29 | 6.88 | 0.68 | Smíšená pozice (37%) | 0.57 |
| 4 | aLLMighty aLLMonds | 1315819.04 | 3975.28 | 1.56 | -7.17 | 0.42 |  | 9.46 | 0.50 | Smíšená pozice (32%) | 0.55 |
| 5 | 2Good2BeTrue | 1161153.21 | 3508.02 | 3.06 | -8.30 | 0.42 |  | 6.37 | 0.45 | Smíšená pozice (54%) | 0.59 |
| 6 | Optimize to Monetize | 1011875.00 | 3057.02 | 1.88 | -12.46 | 0.42 |  | 7.55 | 0.34 | Smíšená pozice (38%) | 0.44 |
| 7 | Meow | 1002878.48 | 3029.84 | 2.41 | 1.77 | 0.42 | 84.69 | 5.47 | 0.28 | Smíšená pozice (44%) | 0.51 |
| 8 | Lambda Mačka | 976015.28 | 2948.69 | 1.50 | -3.91 | 0.42 |  | 6.97 | 0.59 | Smíšená pozice (42%) | 0.52 |
| 9 | nahé op(i)ce | 971545.69 | 2935.18 | 1.33 | -3.05 | 0.42 |  | 3.85 | 0.58 | Smíšená pozice (30%) | 0.54 |
| 10 | gex | 918150.93 | 2773.87 | 1.38 | 3.53 | 0.42 | 33.47 | 6.65 | 0.52 | Smíšená pozice (36%) | 0.50 |
| 11 | Lož nemá nohy | 892572.01 | 2696.59 | 1.50 | -2.74 | 0.42 |  | 4.82 | 0.56 | Smíšená pozice (42%) | 0.47 |
| 12 | Shift Happens | 792001.89 | 2392.75 | 1.24 | -1.04 | 0.42 |  | 4.02 | 0.41 | Smíšená pozice (33%) | 0.45 |
| 13 | bahnaci.cz | 648570.05 | 1959.43 | 1.04 | -2.09 | 0.42 |  | 3.10 |  | Smíšená pozice (44%) | 0.53 |
| 14 | Bazar | 546637.88 | 1651.47 | 1.03 | 1.81 | 0.42 | 74.16 | 1.07 | 0.65 | Smíšená pozice (47%) | 0.53 |
| 15 | Haminka mnaminka | 494441.39 | 1493.78 | 1.74 | 0.78 | 0.42 | 83.96 | 3.61 | 0.19 | Smíšená pozice (45%) | 0.44 |
| 16 | Margin Call Me | 292937.71 | 885.01 | 0.39 | 2.19 | 0.42 | 6.51 | 2.67 | 0.43 | Smíšená pozice (43%) | 0.51 |
| 17 | Pastikari | 279716.19 | 845.06 | 0.53 | 8.24 | 0.42 | -0.33 | -0.16 | 0.19 | Smíšená pozice (45%) | 0.53 |
| 18 | Mixstars | 248588.63 | 751.02 | 0.37 | -11.02 | 0.42 |  | 3.09 | 0.54 | Smíšená pozice (44%) | 0.52 |
| 19 | qs595 | -67281.95 | -203.27 | -0.13 | -8.46 | 0.42 |  | 1.86 | 0.30 | Smíšená pozice (48%) | 0.53 |
| 20 | U235 | -157201.21 | -474.93 | -0.32 | -6.92 | 0.42 |  | -1.01 | 0.22 | Smíšená pozice (41%) | 0.45 |
| 21 | Watt Street | -253105.84 | -764.67 | -0.35 | -0.66 | 0.42 |  | -0.41 | 0.48 | Smíšená pozice (35%) | 0.48 |

**Our rank**: phase20 = 1/21, phase60 = 13/21.

### Scaling efficiency 20->60 MW. Cap ratio = 3.0x. Oracle EUR/day: phase20 21143, phase60 59816 (ratio 2.83); mean|full_buy| EUR/day 15053 -> 41290 (2.74x). Note: phases are different calendar periods, so ratio mixes size effect with market-regime effect; `pnl_per_oracle` normalises by oracle EUR/day.

| team | eur_day20 | eur_day60 | ratio60_20 | delta_eur_day | mw20 | mw60 | mw_ratio | pnl_per_oracle20_% | pnl_per_oracle60_% |
|---|---|---|---|---|---|---|---|---|---|
| fritezovane opice | 2889.58 | 6006.89 | 2.08 | 3117.31 | -5.61 | 0.14 | -0.03 | 13.67 | 10.04 |
| Lambda Mačka | 185.12 | 2948.69 | 15.93 | 2763.57 | -3.12 | -3.91 | 1.25 | 0.88 | 4.93 |
| Els Quantre Fantàstics | 3952.18 | 5549.40 | 1.40 | 1597.22 | -6.16 | -0.90 | 0.15 | 18.69 | 9.28 |
| Optimize to Monetize | 1485.43 | 3057.02 | 2.06 | 1571.59 | -7.73 | -12.46 | 1.61 | 7.03 | 5.11 |
| Gaians | 3308.91 | 4676.89 | 1.41 | 1367.98 | -7.13 | 2.30 | -0.32 | 15.65 | 7.82 |
| Lož nemá nohy | 1667.97 | 2696.59 | 1.62 | 1028.62 | -3.83 | -2.74 | 0.72 | 7.89 | 4.51 |
| Meow | 2189.93 | 3029.84 | 1.38 | 839.92 | -4.41 | 1.77 | -0.40 | 10.36 | 5.07 |
| Shift Happens | 1638.67 | 2392.75 | 1.46 | 754.09 | -2.76 | -1.04 | 0.37 | 7.75 | 4.00 |
| 2Good2BeTrue | 3332.50 | 3508.02 | 1.05 | 175.52 | -9.37 | -8.30 | 0.89 | 15.76 | 5.86 |
| Haminka mnaminka | 1347.60 | 1493.78 | 1.11 | 146.18 | -2.28 | 0.78 | -0.34 | 6.37 | 2.50 |
| aLLMighty aLLMonds | 4135.68 | 3975.28 | 0.96 | -160.40 | -3.25 | -7.17 | 2.20 | 19.56 | 6.65 |
| nahé op(i)ce | 3330.08 | 2935.18 | 0.88 | -394.90 | -5.67 | -3.05 | 0.54 | 15.75 | 4.91 |
| Bazar | 2105.21 | 1651.47 | 0.78 | -453.73 | -3.98 | 1.81 | -0.45 | 9.96 | 2.76 |
| gex | 3561.79 | 2773.87 | 0.78 | -787.92 | -5.15 | 3.53 | -0.68 | 16.85 | 4.64 |
| Margin Call Me | 2017.07 | 885.01 | 0.44 | -1132.06 | 0.44 | 2.19 | 4.99 | 9.54 | 1.48 |
| U235 | 1548.64 | -474.93 | -0.31 | -2023.57 | 0.63 | -6.92 | -10.92 | 7.32 | -0.79 |
| qs595 | 1940.37 | -203.27 | -0.10 | -2143.64 | -1.29 | -8.46 | 6.54 | 9.18 | -0.34 |
| bahnaci.cz | 4269.40 | 1959.43 | 0.46 | -2309.97 | -2.62 | -2.09 | 0.80 | 20.19 | 3.28 |
| Pastikari | 4000.94 | 845.06 | 0.21 | -3155.87 | -3.14 | 8.24 | -2.63 | 18.92 | 1.41 |
| Mixstars | 4062.52 | 751.02 | 0.18 | -3311.50 | -7.06 | -11.02 | 1.56 | 19.21 | 1.26 |
| Watt Street | 2815.37 | -764.67 | -0.27 | -3580.04 | -4.99 | -0.66 | 0.13 | 13.32 | -1.28 |


## 2. Style clustering, winners per phase/regime, correlations

### 2a. inferred_style share of team-days by phase (all 21 teams pooled) and mean EUR/team-day by style

| phase | style | count | mean | sum | share_% |
|---|---|---|---|---|---|
| 20 | Blízko Oracle | 224 | 22288.2 | 4992551.6 | 5.1 |
| 20 | Částečný prodej | 366 | 9636.1 | 3526797.2 | 8.3 |
| 20 | Plný prodej | 535 | 6143.9 | 3286962.8 | 12.1 |
| 20 | Smíšená pozice | 1658 | 1801.2 | 2986439.9 | 37.4 |
| 20 | Selektivní timing (blízko Oracle) | 132 | 12936.4 | 1707608.8 | 3.0 |
| 20 | Částečný nákup | 229 | 7334.1 | 1679498.8 | 5.2 |
| 20 | Identické s námi | 84 | 10305.0 | 865623.9 | 1.9 |
| 20 | Poloviční prodej | 52 | 3803.9 | 197802.3 | 1.2 |
| 20 | Hodinový bias | 32 | 3569.3 | 114218.1 | 0.7 |
| 20 | Neobchodoval / 0 EUR | 293 | 0.0 | 0.0 | 6.6 |
| 20 | Poloviční nákup | 46 | -458.0 | -21066.6 | 1.0 |
| 20 | Plný nákup | 155 | -517.0 | -80127.9 | 3.5 |
| 20 | Proti směru (nákup) | 151 | -5182.2 | -782514.8 | 3.4 |
| 20 | Proti směru (prodej) | 139 | -5841.1 | -811910.3 | 3.1 |
| 20 | Opačný směr trhu | 335 | -17585.9 | -5891260.1 | 7.6 |
| 60 | Blízko Oracle | 296 | 61234.8 | 18125512.9 | 4.3 |
| 60 | Částečný nákup | 495 | 24523.3 | 12139036.4 | 7.1 |
| 60 | Částečný prodej | 472 | 25498.9 | 12035479.3 | 6.8 |
| 60 | Smíšená pozice | 2833 | 2833.0 | 8025804.5 | 40.8 |
| 60 | Selektivní timing (blízko Oracle) | 221 | 32406.8 | 7161911.7 | 3.2 |
| 60 | Plný prodej | 384 | 11655.9 | 4475866.3 | 5.5 |
| 60 | Plný nákup | 253 | 4272.6 | 1080958.5 | 3.6 |
| 60 | Hodinový bias | 43 | 5980.6 | 257166.3 | 0.6 |
| 60 | Poloviční nákup | 52 | 1722.9 | 89588.7 | 0.7 |
| 60 | Neobchodoval / 0 EUR | 377 | 0.0 | 0.0 | 5.4 |
| 60 | Poloviční prodej | 85 | -1726.0 | -146706.1 | 1.2 |
| 60 | Identické s námi | 20 | -8127.2 | -162544.2 | 0.3 |
| 60 | Proti směru (nákup) | 260 | -15189.6 | -3949294.7 | 3.7 |
| 60 | Proti směru (prodej) | 392 | -16569.1 | -6495067.7 | 5.6 |
| 60 | Opačný směr trhu | 768 | -47121.4 | -36189214.3 | 11.0 |

### 2b. Style x regime: mean EUR per team-day (count in parentheses omitted; regime from overview daily)

| style /  | 20 / mixed | 20 / one_sided_buy | 20 / one_sided_sell | 60 / mixed | 60 / one_sided_buy | 60 / one_sided_sell |
|---|---|---|---|---|---|---|
| Blízko Oracle | 12433 | 21800 | 22867 | 56014 | 57620 | 64390 |
| Hodinový bias | 5399 | 12652 | -11612 | 9155 | 28963 | -25240 |
| Identické s námi | 8729 | -8141 | 17747 | 14108 | 81847 | -49947 |
| Neobchodoval / 0 EUR | 0 | 0 | 0 | 0 | 0 | 0 |
| Opačný směr trhu | -12103 | -20963 | -17077 | -33764 | -60106 | -49505 |
| Plný nákup | 841 | 24353 | -20349 | 2523 | 65753 | -58072 |
| Plný prodej | 3775 | -27108 | 24120 | 9143 | -79984 | 79284 |
| Poloviční nákup | -163 | 14971 | -13208 | -686 | 37333 | -37461 |
| Poloviční prodej | 2966 | -14746 | 13332 | 4342 | -40788 | 37223 |
| Proti směru (nákup) |  |  | -5182 |  |  | -15190 |
| Proti směru (prodej) |  | -5841 |  |  | -16569 |  |
| Selektivní timing (blízko Oracle) | 12936 |  |  | 32407 |  |  |
| Smíšená pozice | 1801 |  |  | 2833 |  |  |
| Částečný nákup |  | 7334 |  |  | 24523 |  |
| Částečný prodej |  |  | 9636 |  |  | 25499 |

### 2c. Who wins each day (day_rank==1) - style of the daily winner by phase / regime

| style | 20 | 60 |
|---|---|---|
| Smíšená pozice | 46 | 101 |
| Selektivní timing (blízko Oracle) | 51 | 54 |
| Blízko Oracle | 22 | 50 |
| Plný prodej | 47 | 41 |
| Plný nákup | 17 | 36 |
| Částečný nákup | 13 | 22 |
| Částečný prodej | 4 | 17 |
| Poloviční prodej | 0 | 5 |
| Hodinový bias | 2 | 3 |
| Poloviční nákup | 1 | 2 |
| Identické s námi | 7 | 0 |
| Proti směru (prodej) | 1 | 0 |

| style | mixed | one_sided_buy | one_sided_sell |
|---|---|---|---|
| Blízko Oracle | 4 | 33 | 35 |
| Hodinový bias | 5 | 0 | 0 |
| Identické s námi | 3 | 1 | 3 |
| Plný nákup | 16 | 37 | 0 |
| Plný prodej | 30 | 0 | 58 |
| Poloviční nákup | 1 | 2 | 0 |
| Poloviční prodej | 3 | 0 | 2 |
| Proti směru (prodej) | 0 | 1 | 0 |
| Selektivní timing (blízko Oracle) | 105 | 0 | 0 |
| Smíšená pozice | 147 | 0 | 0 |
| Částečný nákup | 0 | 35 | 0 |
| Částečný prodej | 0 | 0 | 21 |

### 2d. Per-team style fingerprint (% of 542 days). Columns = inferred_style

| team | Blízko Oracle | Hodinový bias | Identické s námi | Neobchodoval / 0 EUR | Opačný směr trhu | Plný nákup | Plný prodej | Poloviční nákup | Poloviční prodej | Proti směru (nákup) | Proti směru (prodej) | Selektivní timing (blízko Oracle) | Smíšená pozice | Částečný nákup | Částečný prodej |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Els Quantre Fantàstics | 5 | 1 | 2 | 1 | 11 | 5 | 18 | 2 | 1 | 2 | 4 | 5 | 31 | 6 | 6 |
| fritezovane opice | 6 | 0 | 1 | 3 | 11 | 4 | 11 | 1 | 1 | 3 | 4 | 4 | 37 | 6 | 7 |
| Gaians | 7 | 1 | 1 | 2 | 11 | 3 | 11 | 0 | 0 | 2 | 5 | 5 | 36 | 6 | 7 |
| aLLMighty aLLMonds | 6 | 0 | 2 | 1 | 10 | 13 | 24 | 0 | 1 | 2 | 3 | 3 | 29 | 3 | 3 |
| 2Good2BeTrue | 4 | 0 | 1 | 0 | 5 | 1 | 5 | 1 | 1 | 5 | 7 | 2 | 50 | 8 | 10 |
| nahé op(i)ce | 6 | 1 | 2 | 1 | 12 | 6 | 16 | 1 | 1 | 2 | 4 | 5 | 32 | 6 | 4 |
| gex | 6 | 1 | 2 | 10 | 10 | 5 | 9 | 1 | 1 | 2 | 4 | 4 | 35 | 5 | 6 |
| bahnaci.cz | 5 | 1 | 0 | 1 | 12 | 2 | 3 | 2 | 1 | 4 | 6 | 4 | 44 | 6 | 9 |
| Meow | 4 | 2 | 0 | 3 | 8 | 2 | 2 | 2 | 2 | 5 | 7 | 3 | 45 | 8 | 8 |
| Optimize to Monetize | 7 | 1 | 0 | 16 | 8 | 1 | 4 | 1 | 1 | 3 | 6 | 1 | 41 | 2 | 8 |
| Lož nemá nohy | 4 | 1 | 1 | 13 | 7 | 3 | 9 | 0 | 1 | 4 | 6 | 2 | 38 | 6 | 6 |
| Shift Happens | 5 | 0 | 1 | 9 | 11 | 4 | 6 | 0 | 1 | 5 | 4 | 4 | 37 | 6 | 6 |
| Pastikari | 4 | 1 | 0 | 5 | 10 | 1 | 3 | 1 | 1 | 4 | 4 | 4 | 43 | 9 | 9 |
| Mixstars | 6 | 1 | 1 | 1 | 12 | 3 | 10 | 1 | 1 | 3 | 5 | 3 | 40 | 5 | 7 |
| Lambda Mačka | 4 | 0 | 1 | 13 | 8 | 4 | 6 | 1 | 2 | 4 | 4 | 2 | 39 | 5 | 7 |
| Bazar | 2 | 1 | 1 | 6 | 10 | 4 | 4 | 1 | 1 | 5 | 4 | 2 | 44 | 8 | 9 |
| Haminka mnaminka | 2 | 0 | 0 | 23 | 4 | 1 | 1 | 0 | 1 | 6 | 4 | 1 | 41 | 7 | 8 |
| Margin Call Me | 4 | 1 | 1 | 0 | 13 | 7 | 9 | 1 | 1 | 3 | 3 | 3 | 41 | 7 | 7 |
| qs595 | 3 | 1 | 0 | 2 | 10 | 2 | 3 | 1 | 1 | 5 | 5 | 2 | 48 | 8 | 11 |
| Watt Street | 5 | 1 | 1 | 7 | 11 | 4 | 13 | 1 | 0 | 2 | 4 | 4 | 35 | 5 | 7 |
| U235 | 1 | 1 | 0 | 7 | 8 | 1 | 3 | 2 | 5 | 5 | 5 | 1 | 44 | 8 | 8 |

### 2e. Correlation of daily PnL

#### Phase 20: team correlation summary; mean pairwise corr overall 0.41

| team | corr_us | avg_corr_to_other_20 | eur_day | corr_leaders_mean |
|---|---|---|---|---|
| bahnaci.cz | 1.00 | 0.48 | 4269.40 | 0.56 |
| aLLMighty aLLMonds | 0.57 | 0.44 | 4135.68 | 0.54 |
| Mixstars | 0.61 | 0.47 | 4062.52 | 0.59 |
| Pastikari | 0.52 | 0.38 | 4000.94 | 0.44 |
| Els Quantre Fantàstics | 0.61 | 0.48 | 3952.18 | 0.64 |
| gex | 0.67 | 0.52 | 3561.79 | 0.62 |
| 2Good2BeTrue | 0.45 | 0.39 | 3332.50 | 0.46 |
| nahé op(i)ce | 0.55 | 0.49 | 3330.08 | 0.56 |
| Gaians | 0.64 | 0.52 | 3308.91 | 0.60 |
| fritezovane opice | 0.53 | 0.49 | 2889.58 | 0.59 |
| Watt Street | 0.44 | 0.42 | 2815.37 | 0.49 |
| Meow | 0.61 | 0.48 | 2189.93 | 0.61 |
| Bazar | 0.57 | 0.45 | 2105.21 | 0.52 |
| Margin Call Me | 0.23 | 0.21 | 2017.07 | 0.13 |
| qs595 | 0.35 | 0.30 | 1940.37 | 0.33 |
| Lož nemá nohy | 0.34 | 0.31 | 1667.97 | 0.28 |
| Shift Happens | 0.59 | 0.46 | 1638.67 | 0.51 |
| U235 | 0.35 | 0.27 | 1548.64 | 0.26 |
| Optimize to Monetize | 0.15 | 0.25 | 1485.43 | 0.27 |
| Haminka mnaminka | 0.45 | 0.38 | 1347.60 | 0.45 |
| Lambda Mačka | 0.40 | 0.36 | 185.12 | 0.42 |

#### Phase 60: team correlation summary; mean pairwise corr overall 0.37

| team | corr_us | avg_corr_to_other_20 | eur_day | corr_leaders_mean |
|---|---|---|---|---|
| fritezovane opice | 0.51 | 0.46 | 6006.89 | 0.59 |
| Els Quantre Fantàstics | 0.68 | 0.52 | 5549.40 | 0.67 |
| Gaians | 0.68 | 0.49 | 4676.89 | 0.59 |
| aLLMighty aLLMonds | 0.50 | 0.43 | 3975.28 | 0.55 |
| 2Good2BeTrue | 0.45 | 0.37 | 3508.02 | 0.48 |
| Optimize to Monetize | 0.34 | 0.30 | 3057.02 | 0.41 |
| Meow | 0.28 | 0.22 | 3029.84 | 0.31 |
| Lambda Mačka | 0.59 | 0.45 | 2948.69 | 0.52 |
| nahé op(i)ce | 0.58 | 0.48 | 2935.18 | 0.61 |
| gex | 0.52 | 0.46 | 2773.87 | 0.59 |
| Lož nemá nohy | 0.56 | 0.45 | 2696.59 | 0.59 |
| Shift Happens | 0.41 | 0.32 | 2392.75 | 0.41 |
| bahnaci.cz | 1.00 | 0.46 | 1959.43 | 0.57 |
| Bazar | 0.65 | 0.35 | 1651.47 | 0.41 |
| Haminka mnaminka | 0.19 | 0.11 | 1493.78 | 0.08 |
| Margin Call Me | 0.43 | 0.37 | 885.01 | 0.40 |
| Pastikari | 0.19 | 0.12 | 845.06 | 0.15 |
| Mixstars | 0.54 | 0.43 | 751.02 | 0.51 |
| qs595 | 0.30 | 0.31 | -203.27 | 0.39 |
| U235 | 0.22 | 0.25 | -474.93 | 0.33 |
| Watt Street | 0.48 | 0.39 | -764.67 | 0.49 |

#### Leader x leader x us correlation matrix, phase 60

| team | Els Quantre Fantàstics | fritezovane opice | Gaians | aLLMighty aLLMonds | 2Good2BeTrue | bahnaci.cz |
|---|---|---|---|---|---|---|
| Els Quantre Fantàstics | 1.00 | 0.66 | 0.73 | 0.77 | 0.53 | 0.68 |
| fritezovane opice | 0.66 | 1.00 | 0.63 | 0.56 | 0.51 | 0.51 |
| Gaians | 0.73 | 0.63 | 1.00 | 0.49 | 0.50 | 0.68 |
| aLLMighty aLLMonds | 0.77 | 0.56 | 0.49 | 1.00 | 0.39 | 0.50 |
| 2Good2BeTrue | 0.53 | 0.51 | 0.50 | 0.39 | 1.00 | 0.45 |
| bahnaci.cz | 0.68 | 0.51 | 0.68 | 0.50 | 0.45 | 1.00 |

#### same, phase 20

| team | Els Quantre Fantàstics | fritezovane opice | Gaians | aLLMighty aLLMonds | 2Good2BeTrue | bahnaci.cz |
|---|---|---|---|---|---|---|
| Els Quantre Fantàstics | 1.00 | 0.61 | 0.72 | 0.73 | 0.50 | 0.61 |
| fritezovane opice | 0.61 | 1.00 | 0.65 | 0.56 | 0.56 | 0.53 |
| Gaians | 0.72 | 0.65 | 1.00 | 0.55 | 0.47 | 0.64 |
| aLLMighty aLLMonds | 0.73 | 0.56 | 0.55 | 1.00 | 0.33 | 0.57 |
| 2Good2BeTrue | 0.50 | 0.56 | 0.47 | 0.33 | 1.00 | 0.45 |
| bahnaci.cz | 0.61 | 0.53 | 0.64 | 0.57 | 0.45 | 1.00 |

### 2f. Contrarian screen: teams with lowest mean corr to the rest, with their PnL (phase 60 and full sample)

| team | avg_corr_rest | corr_us | total_all | eur_day60 | rank_total |
|---|---|---|---|---|---|
| Haminka mnaminka | 0.14 | 0.21 | 778785.47 | 1493.78 | 17.00 |
| Pastikari | 0.15 | 0.22 | 1123914.26 | 845.06 | 13.00 |
| Meow | 0.25 | 0.31 | 1464953.51 | 3029.84 | 9.00 |
| U235 | 0.25 | 0.23 | 169561.20 | -474.93 | 21.00 |
| Optimize to Monetize | 0.30 | 0.33 | 1325301.54 | 3057.02 | 10.00 |
| qs595 | 0.31 | 0.31 | 342136.73 | -203.27 | 19.00 |
| Shift Happens | 0.33 | 0.42 | 1137760.24 | 2392.75 | 12.00 |
| Margin Call Me | 0.36 | 0.42 | 718539.35 | 885.01 | 18.00 |

### 2g. Hierarchical clustering (average linkage on 1-corr, phase 60, 4 clusters)

| team | cluster60 | total60 | corr_us60 |
|---|---|---|---|
| fritezovane opice | 1 | 1988280.42 | 0.51 |
| Els Quantre Fantàstics | 1 | 1836851.62 | 0.68 |
| Gaians | 1 | 1548051.27 | 0.68 |
| aLLMighty aLLMonds | 1 | 1315819.04 | 0.50 |
| 2Good2BeTrue | 1 | 1161153.21 | 0.45 |
| Optimize to Monetize | 1 | 1011875.00 | 0.34 |
| Lambda Mačka | 1 | 976015.28 | 0.59 |
| nahé op(i)ce | 1 | 971545.69 | 0.58 |
| gex | 1 | 918150.93 | 0.52 |
| Lož nemá nohy | 1 | 892572.01 | 0.56 |
| Shift Happens | 1 | 792001.89 | 0.41 |
| bahnaci.cz | 1 | 648570.05 | 1.00 |
| Bazar | 1 | 546637.88 | 0.65 |
| Margin Call Me | 1 | 292937.71 | 0.43 |
| Mixstars | 1 | 248588.63 | 0.54 |
| qs595 | 1 | -67281.95 | 0.30 |
| U235 | 1 | -157201.21 | 0.22 |
| Watt Street | 1 | -253105.84 | 0.48 |
| Meow | 2 | 1002878.48 | 0.28 |
| Haminka mnaminka | 3 | 494441.39 | 0.19 |
| Pastikari | 4 | 279716.19 | 0.19 |

Cluster mean EUR/day phase 60: {1: 2462.0, 2: 3030.0, 3: 1494.0, 4: 845.0}

Phase 60 eigenvalue share (PC1..PC3): [43.0, 7.0, 7.0]% -> degree of crowding.


## 3. Our PnL vs median and vs leaders

Regime values: {'mixed': 314, 'one_sided_sell': 119, 'one_sided_buy': 109}; dominant_driver values: {'wind': 337, 'solar': 111, 'load': 65, 'residual': 19, 'thermal': 10}

### EUR/day by regime x phase (gap = us - X; negative = we are behind). gap_lead5_total_k is the cumulative EUR (thousands) attributable to that bucket.

| regime | phase | n | us | med | lead5 | lead3 | best | oracle | gap_med | gap_lead5 | gap_lead5_total_k |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mixed | 20 | 121 | 3483 | 2309 | 2584 | 2873 | 10879 | 17728 | 1174 | 899 | 109 |
| mixed | 60 | 193 | 2538 | 2777 | 3443 | 3561 | 27102 | 50976 | -239 | -905 | -175 |
| one_sided_buy | 20 | 37 | 2080 | -4840 | -4629 | -5754 | 20444 | 26707 | 6920 | 6709 | 248 |
| one_sided_buy | 60 | 72 | -2643 | -1813 | 223 | 5106 | 58244 | 72712 | -830 | -2866 | -206 |
| one_sided_sell | 20 | 53 | 7593 | 9696 | 11361 | 10929 | 22892 | 25054 | -2103 | -3768 | -200 |
| one_sided_sell | 60 | 66 | 6120 | 8699 | 13478 | 11153 | 60377 | 71599 | -2580 | -7358 | -486 |

### EUR/day by dominant_driver x phase (gap = us - X; negative = we are behind). gap_lead5_total_k is the cumulative EUR (thousands) attributable to that bucket.

| dominant_driver | phase | n | us | med | lead5 | lead3 | best | oracle | gap_med | gap_lead5 | gap_lead5_total_k |
|---|---|---|---|---|---|---|---|---|---|---|---|
| load | 20 | 31 | 6417 | 3207 | 3665 | 4027 | 12578 | 17318 | 3210 | 2752 | 85 |
| load | 60 | 34 | 3652 | 3598 | 6709 | 6478 | 39535 | 51787 | 54 | -3057 | -104 |
| residual | 60 | 19 | -7819 | -9549 | -10720 | -12447 | 18910 | 44334 | 1730 | 2901 | 55 |
| solar | 20 | 52 | 2721 | 1739 | 2579 | 2468 | 14509 | 19298 | 982 | 142 | 7 |
| solar | 60 | 59 | 2725 | 2671 | 3404 | 5106 | 40799 | 64451 | 54 | -679 | -40 |
| thermal | 20 | 4 | 6813 | -1442 | -853 | 279 | 17195 | 22085 | 8255 | 7666 | 31 |
| thermal | 60 | 6 | 17264 | 16931 | 13786 | 18811 | 34578 | 44064 | 333 | 3477 | 21 |
| wind | 20 | 124 | 4299 | 3468 | 4026 | 3707 | 16717 | 22842 | 831 | 274 | 34 |
| wind | 60 | 213 | 2176 | 3660 | 5925 | 6541 | 42681 | 61638 | -1484 | -3749 | -799 |

### Total gap decomposition (cumulative, EUR k): us minus mean-of-top5-leaders

Phase 20: us 901k, med 614k, lead5 744k, lead3 714k, best-of-day sum 3286k, oracle 4461k

Phase 60: us 703k, med 980k, lead5 1570k, lead3 1791k, best-of-day sum 13409k, oracle 19799k

### by dirday

| dirday | phase | n | us | med | lead5 | lead3 | best | oracle | gap_med | gap_lead5 | gap_lead5_total_k |
|---|---|---|---|---|---|---|---|---|---|---|---|
| buy_right | 20 | 96 | 3323 | -1410 | -1191 | -1458 | 14335 | 20840 | 4733 | 4513 | 433 |
| buy_right | 60 | 184 | 55 | 426 | 1738 | 4312 | 39351 | 58557 | -371 | -1683 | -310 |
| sell_right | 20 | 115 | 5060 | 6518 | 7459 | 7426 | 16608 | 21396 | -1458 | -2399 | -276 |
| sell_right | 60 | 147 | 4717 | 6131 | 8505 | 6787 | 41963 | 61392 | -1414 | -3788 | -557 |

### by size

| size | phase | n | us | med | lead5 | lead3 | best | oracle | gap_med | gap_lead5 | gap_lead5_total_k |
|---|---|---|---|---|---|---|---|---|---|---|---|
| small /fb/ | 20 | 107 | 2283 | 1609 | 1658 | 1667 | 9402 | 16159 | 674 | 625 | 67 |
| small /fb/ | 60 | 74 | 1206 | 539 | 1120 | 885 | 19807 | 39210 | 667 | 86 | 6 |
| mid | 20 | 88 | 5621 | 3557 | 5018 | 4838 | 19723 | 24095 | 2063 | 603 | 53 |
| mid | 60 | 92 | 673 | 2414 | 3796 | 3796 | 28424 | 45822 | -1741 | -3123 | -287 |
| large | 20 | 16 | 10122 | 8057 | 7785 | 6859 | 34028 | 38232 | 2065 | 2337 | 37 |
| large | 60 | 165 | 3348 | 4350 | 6897 | 8341 | 56535 | 76860 | -1002 | -3549 | -586 |

### Our net side vs market-day sign (full_buy_eur>0 => net long right) by phase

| phase | side_ok | n | us_mean | lead5_mean | med |
|---|---|---|---|---|---|
| 20 | right | 131 | 10740 | 7706 | 6893 |
| 20 | wrong | 80 | -6325 | -3324 | -3610 |
| 60 | flat | 1 | 70 | 24998 | 16706 |
| 60 | right | 169 | 22738 | 16488 | 14444 |
| 60 | wrong | 161 | -19499 | -7711 | -9180 |

### 3d. Hour block (UTC hour of delivery): our PnL vs oracle and full-buy, EUR/day by phase (only our own hourly data are in the files; leaders have only daily PnL)

| phase | block | our_pnl | oracle | fb | our_abs_mwh | mean_spread | abs_spread | capture_% |
|---|---|---|---|---|---|---|---|---|
| 20 | 00-05 | 696.3 | 3819.2 | -780.7 | 85.7 | -6.5 | 31.8 | 18.2 |
| 20 | 06-09 | 669.4 | 3460.4 | -138.5 | 59.4 | -1.7 | 43.3 | 19.3 |
| 20 | 10-15 | 1459.5 | 6819.7 | -278.6 | 93.2 | -2.3 | 56.8 | 21.4 |
| 20 | 16-19 | 658.5 | 3648.8 | -198.0 | 51.2 | -2.5 | 45.6 | 18.0 |
| 20 | 20-23 | 785.8 | 3394.7 | -650.8 | 50.7 | -8.1 | 42.4 | 23.1 |
| 60 | 00-05 | -1213.6 | 11007.9 | -349.8 | 162.0 | -0.5 | 32.6 | -11.0 |
| 60 | 06-09 | 490.4 | 10083.0 | -175.0 | 191.6 | 0.3 | 44.3 | 4.9 |
| 60 | 10-15 | 2292.1 | 19913.3 | 2114.9 | 270.3 | 6.2 | 57.9 | 11.5 |
| 60 | 16-19 | 756.8 | 9896.9 | 179.5 | 174.3 | 1.3 | 43.7 | 7.6 |
| 60 | 20-23 | -366.2 | 9103.0 | -416.1 | 173.1 | -1.5 | 40.1 | -4.0 |

### Our hourly net MWh and PnL by UTC hour (phase 60), plus average spread (EUR/MWh) and fraction positive

| hour | our_net_mwh_day | our_pnl_day | spread | spread_pos | oracle_day |
|---|---|---|---|---|---|
| 0 | -11.09 | -374.72 | 1.54 | 0.51 | 1787.81 |
| 1 | -7.85 | -283.97 | -0.51 | 0.47 | 1875.07 |
| 2 | -7.87 | -513.24 | -0.18 | 0.48 | 1833.13 |
| 3 | -8.00 | -322.64 | -1.63 | 0.47 | 1811.01 |
| 4 | -7.42 | -238.44 | -1.08 | 0.49 | 1822.63 |
| 5 | -1.53 | -370.50 | -0.86 | 0.52 | 1878.30 |
| 6 | 20.67 | 109.72 | -0.11 | 0.50 | 2166.99 |
| 7 | 24.23 | 89.38 | -1.97 | 0.48 | 2349.16 |
| 8 | 10.48 | 117.01 | 0.31 | 0.50 | 2617.74 |
| 9 | 2.02 | 181.80 | 3.08 | 0.49 | 2949.10 |
| 10 | -7.43 | 218.79 | 7.00 | 0.52 | 3420.45 |
| 11 | -7.07 | 306.61 | 9.32 | 0.53 | 3720.94 |
| 12 | -7.04 | 276.00 | 7.67 | 0.53 | 3382.63 |
| 13 | -1.57 | 480.48 | 6.11 | 0.50 | 3302.47 |
| 14 | -2.04 | 669.90 | 4.88 | 0.51 | 3183.65 |
| 15 | 0.89 | 375.44 | 1.97 | 0.53 | 2903.15 |
| 16 | 1.40 | 300.49 | 4.08 | 0.52 | 2561.76 |
| 17 | 12.23 | 302.48 | 0.98 | 0.50 | 2478.32 |
| 18 | 11.95 | 195.96 | -0.30 | 0.50 | 2490.16 |
| 19 | 4.18 | -30.48 | 0.46 | 0.52 | 2366.61 |
| 20 | 0.80 | -70.79 | -2.68 | 0.48 | 2242.27 |
| 21 | -2.68 | -88.70 | -1.59 | 0.47 | 2155.35 |
| 22 | -10.09 | -94.31 | -1.31 | 0.50 | 2297.06 |
| 23 | -14.36 | -118.05 | -0.28 | 0.49 | 2408.34 |

### Spread components by driver: mean spread contribution EUR/MWh and our PnL EUR/hour grouped by hourly dominant_driver (hourly)

| phase | drv | hours | our_pnl_k | oracle_k | our_abs_mwh | capture_% |
|---|---|---|---|---|---|---|
| 20 | load | 1057 | 190.4 | 657.8 | 14442.3 | 28.9 |
| 20 | residual | 325 | 45.4 | 236.8 | 4528.5 | 19.2 |
| 20 | solar | 1043 | 262.6 | 1171.2 | 15837.7 | 22.4 |
| 20 | thermal | 214 | -2.6 | 101.8 | 2938.4 | -2.6 |
| 20 | wind | 2425 | 405.1 | 2293.6 | 34035.6 | 17.7 |
| 60 | load | 1305 | 175.9 | 2617.0 | 50291.3 | 6.7 |
| 60 | residual | 1199 | -525.7 | 1818.5 | 51055.9 | -28.9 |
| 60 | solar | 1425 | 458.2 | 5221.3 | 63468.9 | 8.8 |
| 60 | thermal | 333 | 94.3 | 454.1 | 13052.6 | 20.8 |
| 60 | wind | 3682 | 445.9 | 9750.4 | 143642.2 | 4.6 |


## 4. Oracle headroom and trivial benchmarks

| phase | n | oracle_day | us_day | lead5_day | best_day | med_day | full_buy_day | full_sell_day | hourly_bias_day | us_cap_of_oracle_pct | lead5_cap_pct | best_cap_pct | full_sell_total_k | full_sell_t |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | 211 | 21142.8 | 4269.4 | 3523.8 | 15573.8 | 2910.7 | -2046.7 | 2046.7 | 144.1 | 20.2 | 16.7 | 73.7 | 431.9 | 1.6 |
| 60 | 331 | 59816.0 | 2125.3 | 4743.3 | 40510.8 | 2959.8 | 1171.5 | -1171.5 | 2433.2 | 3.6 | 7.9 | 67.7 | -387.8 | -0.4 |

`hourly_bias_eur` is defined by the overview (a per-hour-of-day fixed side book, in-sample hindsight? see Collector notes). Static books computed by us below from hourly spreads at the full phase cap (spread * cap per hour; cap 20 MW in phase 20, 60 MW in phase 60; full fills assumed):

| phase | always_buy_day | always_sell_day | static_tod_insample_day | static_tod_walkfwd_expanding_day | static_tod_walkfwd_28d_day | static_tod_1sthalf_to_2ndhalf_day | us_day | lead5_day | med_day |
|---|---|---|---|---|---|---|---|---|---|
| 20 | -2047 | 2047 | 2332 | 1485 | 3851 | 2335 | 4269 | 3524 | 2911 |
| 60 | 2094 | -2094 | 3594 | 1582 | 18 | -3603 | 2125 | 4743 | 2960 |

Time-of-day mean spread (EUR/MWh) by phase, hourly (for static-book intuition):

| phase | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 | 22 | 23 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | -5.3 | -6.9 | -7.2 | -6.3 | -6.6 | -6.8 | 0.6 | -1.4 | -3.5 | -2.7 | 3.6 | 2.5 | -0.4 | -8.3 | -4.1 | -7.3 | -4.5 | 0.4 | -1.3 | -4.5 | -7.6 | -9.5 | -8.7 | -6.8 |
| 60 | 1.5 | -0.5 | -0.2 | -1.6 | -1.1 | -0.9 | -0.1 | -2.0 | 0.3 | 3.1 | 7.0 | 9.3 | 7.7 | 6.1 | 4.9 | 2.0 | 4.1 | 1.0 | -0.3 | 0.5 | -2.7 | -1.6 | -1.3 | -0.3 |

Share of days where always-sell beats us / beats lead5 / beats median; and where we are below oracle-ratio:

Phase 20: always_sell > us on 51% of days; always_sell > lead5 on 51%; always_sell sum 432k vs us 901k vs lead5 744k

Phase 60: always_sell > us on 45% of days; always_sell > lead5 on 46%; always_sell sum -388k vs us 703k vs lead5 1570k

Scale check: mean |full_buy_eur| per day phase20 = 15053, phase60 = 41290; hour-level fb from H: p20 15053 p60 41472

full_buy_eur / sum(hourly full_buy) ratio: median 1.00, p5 1.00, p95 1.00 (1.0 = overview benchmark uses same cap as hourly rows)


## 5. Drawdowns

### 5a. Max peak-to-trough drawdown (EUR) per team per phase

| team /  | max_dd / 20 | max_dd / 60 | pnl_total / 20 | pnl_total / 60 | rankdd60 /  |
|---|---|---|---|---|---|
| fritezovane opice | -107147 | -387569 | 609702 | 1988280 | 8 |
| Els Quantre Fantàstics | -86810 | -299269 | 833910 | 1836852 | 5 |
| Gaians | -124308 | -316938 | 698180 | 1548051 | 7 |
| aLLMighty aLLMonds | -84908 | -570839 | 872628 | 1315819 | 17 |
| 2Good2BeTrue | -68372 | -177219 | 703157 | 1161153 | 1 |
| Optimize to Monetize | -96799 | -280377 | 313427 | 1011875 | 4 |
| Meow | -95896 | -200643 | 462075 | 1002878 | 2 |
| Lambda Mačka | -122683 | -400100 | 39060 | 976015 | 11 |
| nahé op(i)ce | -142835 | -498657 | 702647 | 971546 | 15 |
| gex | -98851 | -842740 | 751537 | 918151 | 18 |
| Lož nemá nohy | -96344 | -313080 | 351942 | 892572 | 6 |
| Shift Happens | -94500 | -395050 | 345758 | 792002 | 10 |
| bahnaci.cz | -80668 | -405908 | 900843 | 648570 | 12 |
| Bazar | -162176 | -490580 | 444199 | 546638 | 13 |
| Haminka mnaminka | -95204 | -254599 | 284344 | 494441 | 3 |
| Margin Call Me | -164812 | -494822 | 425602 | 292938 | 14 |
| Pastikari | -65324 | -500437 | 844198 | 279716 | 16 |
| Mixstars | -74758 | -912984 | 857192 | 248589 | 20 |
| qs595 | -81589 | -853350 | 409419 | -67282 | 19 |
| U235 | -72628 | -394316 | 326762 | -157201 | 9 |
| Watt Street | -68180 | -963802 | 594043 | -253106 | 21 |

Our max drawdown rows: [{'team': 'bahnaci.cz', 'phase': 20, 'max_dd': -80667.70379331638, 'peak': datetime.date(2025, 7, 12), 'trough': datetime.date(2025, 7, 24), 'days': 12, 'pnl_total': 900843.1119538564}, {'team': 'bahnaci.cz', 'phase': 60, 'max_dd': -405908.2163094616, 'peak': datetime.date(2025, 8, 15), 'trough': datetime.date(2025, 11, 23), 'days': 100, 'pnl_total': 648570.0469187788}]

### 5b. Our worst 14-day rolling windows (non-overlapping, per phase) and what each team did in the same window

#### Phase 20 window 2025-07-11..2025-07-24: ours -45448 EUR; regimes {'one_sided_sell': 5, 'one_sided_buy': 5, 'mixed': 4}; mkt full_sell -38863

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| Margin Call Me | 34359.2 | 10.6 | 0.2 | 6.0 | Smíšená pozice |
| Haminka mnaminka | 28177.6 | 10.3 | 0.4 | 4.2 | Částečný prodej |
| 2Good2BeTrue | 25536.7 | 7.9 | 0.5 | -5.5 | Částečný prodej |
| Watt Street | 23414.4 | 11.4 | 0.4 | 5.7 | Identické s námi |
| qs595 | 17744.0 | 9.1 | 0.4 | 3.3 | Smíšená pozice |
| U235 | 12893.4 | 8.5 | 0.4 | 10.5 | Opačný směr trhu |
| Pastikari | 5013.0 | 9.9 | 0.5 | 2.3 | Opačný směr trhu |
| aLLMighty aLLMonds | 4772.4 | 10.7 | 0.6 | 8.8 | Plný nákup |
| Els Quantre Fantàstics | -11805.8 | 10.2 | 0.6 | 6.3 | Smíšená pozice |
| Bazar | -24005.2 | 11.2 | 0.6 | 3.1 | Smíšená pozice |
| Mixstars | -24812.8 | 10.6 | 0.6 | -4.1 | Smíšená pozice |
| fritezovane opice | -26087.1 | 10.9 | 0.5 | 6.4 | Smíšená pozice |
| Meow | -30170.4 | 12.7 | 0.6 | 2.3 | Smíšená pozice |
| Lož nemá nohy | -32041.1 | 9.7 | 0.3 | -1.1 | Smíšená pozice |
| Shift Happens | -34499.6 | 12.6 | 0.6 | 1.8 | Částečný nákup |
| bahnaci.cz | -45447.8 | 11.6 | 1.0 | -4.0 | Smíšená pozice |
| Optimize to Monetize | -46484.8 | 12.3 | 0.2 | -13.9 | Opačný směr trhu |
| Lambda Mačka | -48184.6 | 10.3 | 0.4 | -0.8 | Smíšená pozice |
| gex | -52273.9 | 14.1 | 0.7 | 2.2 | Opačný směr trhu |
| nahé op(i)ce | -61992.7 | 12.9 | 0.5 | 4.7 | Opačný směr trhu |
| Gaians | -67618.5 | 13.4 | 0.6 | -3.2 | Proti směru (prodej) |

Teams positive in window: 8/21; median -24813; best 34359

#### Phase 20 window 2025-03-07..2025-03-20: ours -41077 EUR; regimes {'mixed': 9, 'one_sided_sell': 4, 'one_sided_buy': 1}; mkt full_sell 108525

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| 2Good2BeTrue | 56004.2 | 10.1 | 0.5 | -11.5 | Smíšená pozice |
| Els Quantre Fantàstics | 55941.8 | 9.0 | 0.6 | -11.9 | Smíšená pozice |
| Margin Call Me | 29487.5 | 10.9 | 0.2 | -1.2 | Smíšená pozice |
| fritezovane opice | 26727.5 | 10.1 | 0.5 | -4.3 | Smíšená pozice |
| Haminka mnaminka | 22575.8 | 10.3 | 0.4 | -5.5 | Smíšená pozice |
| aLLMighty aLLMonds | 7732.4 | 10.6 | 0.6 | -6.9 | Smíšená pozice |
| Lambda Mačka | 1446.5 | 9.9 | 0.4 | 0.2 | Smíšená pozice |
| Gaians | -1353.4 | 10.1 | 0.6 | -4.9 | Smíšená pozice |
| gex | -4059.3 | 9.7 | 0.7 | -6.5 | Smíšená pozice |
| U235 | -6367.2 | 9.4 | 0.4 | 1.6 | Smíšená pozice |
| Optimize to Monetize | -9366.0 | 11.4 | 0.2 | -4.6 | Smíšená pozice |
| qs595 | -10214.0 | 11.1 | 0.4 | -7.8 | Smíšená pozice |
| Pastikari | -10936.4 | 11.8 | 0.5 | -3.0 | Opačný směr trhu |
| Bazar | -14431.8 | 11.6 | 0.6 | -2.0 | Smíšená pozice |
| nahé op(i)ce | -21006.6 | 12.1 | 0.5 | -3.2 | Smíšená pozice |
| Mixstars | -22910.4 | 11.9 | 0.6 | -2.0 | Smíšená pozice |
| Watt Street | -34201.2 | 12.0 | 0.4 | 2.8 | Smíšená pozice |
| Shift Happens | -36758.5 | 13.2 | 0.6 | -0.4 | Smíšená pozice |
| Meow | -40826.6 | 11.2 | 0.6 | 4.9 | Smíšená pozice |
| bahnaci.cz | -41077.0 | 12.6 | 1.0 | 3.5 | Smíšená pozice |
| Lož nemá nohy | -78524.1 | 12.0 | 0.3 | 10.0 | Smíšená pozice |

Teams positive in window: 7/21; median -9366; best 56004

#### Phase 20 window 2025-05-06..2025-05-19: ours -2915 EUR; regimes {'mixed': 8, 'one_sided_sell': 5, 'one_sided_buy': 1}; mkt full_sell 84358

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| Optimize to Monetize | 92924.3 | 8.1 | 0.2 | -16.5 | Smíšená pozice |
| Watt Street | 87666.6 | 10.5 | 0.4 | -20.0 | Plný prodej |
| aLLMighty aLLMonds | 72342.8 | 8.0 | 0.6 | -18.9 | Plný prodej |
| fritezovane opice | 67362.1 | 9.1 | 0.5 | -18.2 | Plný prodej |
| Pastikari | 61625.3 | 9.9 | 0.5 | -12.3 | Smíšená pozice |
| 2Good2BeTrue | 60295.5 | 7.9 | 0.5 | -17.4 | Plný prodej |
| Els Quantre Fantàstics | 38333.4 | 7.9 | 0.6 | -19.0 | Plný prodej |
| gex | 37168.6 | 9.7 | 0.7 | -15.3 | Smíšená pozice |
| nahé op(i)ce | 34822.6 | 9.0 | 0.5 | -15.0 | Smíšená pozice |
| Mixstars | 28023.3 | 11.8 | 0.6 | -17.8 | Smíšená pozice |
| Meow | 26823.8 | 10.1 | 0.6 | -13.0 | Smíšená pozice |
| Gaians | 2102.1 | 11.2 | 0.6 | -9.6 | Smíšená pozice |
| Haminka mnaminka | 1932.0 | 12.6 | 0.4 | 2.6 | Smíšená pozice |
| Bazar | 124.4 | 13.0 | 0.6 | -9.0 | Smíšená pozice |
| bahnaci.cz | -2915.0 | 12.7 | 1.0 | -10.2 | Smíšená pozice |
| Margin Call Me | -7249.1 | 12.5 | 0.2 | -9.0 | Opačný směr trhu |
| U235 | -26627.2 | 13.6 | 0.4 | -4.0 | Smíšená pozice |
| qs595 | -30474.1 | 12.9 | 0.4 | -4.1 | Smíšená pozice |
| Lambda Mačka | -46912.1 | 14.4 | 0.4 | -3.4 | Smíšená pozice |
| Lož nemá nohy | -48732.6 | 12.4 | 0.3 | -1.5 | Smíšená pozice |
| Shift Happens | -68220.4 | 13.8 | 0.6 | -0.9 | Opačný směr trhu |

Teams positive in window: 14/21; median 26824; best 92924

#### Phase 60 window 2026-01-27..2026-02-09: ours -288058 EUR; regimes {'mixed': 10, 'one_sided_sell': 3, 'one_sided_buy': 1}; mkt full_sell 305108

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| 2Good2BeTrue | 36028.1 | 8.9 | 0.4 | -11.1 | Smíšená pozice |
| qs595 | 3542.2 | 9.4 | 0.3 | -3.4 | Smíšená pozice |
| Haminka mnaminka | -43751.2 | 9.8 | 0.2 | 0.9 | Smíšená pozice |
| Optimize to Monetize | -45160.8 | 10.8 | 0.3 | -12.9 | Smíšená pozice |
| Bazar | -71929.9 | 8.8 | 0.6 | -4.7 | Smíšená pozice |
| U235 | -94110.6 | 10.8 | 0.2 | -10.2 | Smíšená pozice |
| Pastikari | -105944.5 | 10.4 | 0.2 | 21.5 | Smíšená pozice |
| Meow | -113301.3 | 9.9 | 0.3 | -8.6 | Neobchodoval / 0 EUR |
| Shift Happens | -115272.2 | 11.1 | 0.4 | -21.0 | Smíšená pozice |
| fritezovane opice | -183098.4 | 10.7 | 0.5 | -10.2 | Smíšená pozice |
| Margin Call Me | -186823.2 | 12.4 | 0.4 | -14.3 | Smíšená pozice |
| Gaians | -195684.2 | 9.5 | 0.7 | 4.7 | Smíšená pozice |
| Watt Street | -226073.1 | 12.2 | 0.5 | -29.6 | Opačný směr trhu |
| Lož nemá nohy | -246299.4 | 11.6 | 0.6 | 10.1 | Smíšená pozice |
| Lambda Mačka | -247961.2 | 12.9 | 0.6 | -9.5 | Smíšená pozice |
| Mixstars | -265402.3 | 12.9 | 0.5 | -9.8 | Smíšená pozice |
| gex | -283498.4 | 12.2 | 0.5 | -10.3 | Smíšená pozice |
| bahnaci.cz | -288058.5 | 12.0 | 1.0 | -4.0 | Smíšená pozice |
| aLLMighty aLLMonds | -289157.9 | 12.1 | 0.5 | -15.3 | Smíšená pozice |
| nahé op(i)ce | -289840.9 | 12.6 | 0.6 | -14.4 | Opačný směr trhu |
| Els Quantre Fantàstics | -299268.9 | 10.2 | 0.7 | 0.9 | Smíšená pozice |

Teams positive in window: 2/21; median -186823; best 36028

#### Phase 60 window 2025-10-08..2025-10-21: ours -180691 EUR; regimes {'mixed': 8, 'one_sided_sell': 3, 'one_sided_buy': 3}; mkt full_sell 46733

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| aLLMighty aLLMonds | 75604.9 | 6.9 | 0.5 | 32.8 | Smíšená pozice |
| Optimize to Monetize | 34033.0 | 8.9 | 0.3 | 9.0 | Neobchodoval / 0 EUR |
| Lambda Mačka | 22159.7 | 8.5 | 0.6 | 6.6 | Smíšená pozice |
| qs595 | 6804.2 | 9.5 | 0.3 | -6.2 | Smíšená pozice |
| Haminka mnaminka | 6776.4 | 10.6 | 0.2 | 2.5 | Smíšená pozice |
| 2Good2BeTrue | 3250.7 | 10.5 | 0.4 | -3.7 | Smíšená pozice |
| Shift Happens | -23671.4 | 10.8 | 0.4 | 7.6 | Neobchodoval / 0 EUR |
| gex | -39374.6 | 10.1 | 0.5 | 15.4 | Opačný směr trhu |
| Meow | -52127.9 | 11.0 | 0.3 | -4.8 | Smíšená pozice |
| Watt Street | -63314.4 | 11.4 | 0.5 | 25.5 | Smíšená pozice |
| Mixstars | -81738.6 | 10.8 | 0.5 | -21.9 | Smíšená pozice |
| Gaians | -101568.4 | 11.6 | 0.7 | -6.1 | Smíšená pozice |
| Els Quantre Fantàstics | -108595.0 | 11.9 | 0.7 | 27.1 | Smíšená pozice |
| Lož nemá nohy | -122289.8 | 12.6 | 0.6 | 15.4 | Opačný směr trhu |
| U235 | -127877.4 | 11.9 | 0.2 | -10.6 | Smíšená pozice |
| fritezovane opice | -133983.5 | 12.9 | 0.5 | 16.5 | Smíšená pozice |
| Pastikari | -139926.3 | 11.6 | 0.2 | 14.5 | Smíšená pozice |
| bahnaci.cz | -180690.9 | 13.1 | 1.0 | 1.6 | Smíšená pozice |
| Bazar | -182472.8 | 10.7 | 0.6 | -7.5 | Opačný směr trhu |
| Margin Call Me | -186350.3 | 12.4 | 0.4 | -14.2 | Smíšená pozice |
| nahé op(i)ce | -216377.4 | 13.5 | 0.6 | 12.0 | Opačný směr trhu |

Teams positive in window: 6/21; median -81739; best 75605

#### Phase 60 window 2025-08-18..2025-08-31: ours -164393 EUR; regimes {'mixed': 7, 'one_sided_buy': 4, 'one_sided_sell': 3}; mkt full_sell 21273

| team | pnl | med_day_rank | corr_us_whole_phase | mw | style |
|---|---|---|---|---|---|
| Lambda Mačka | 165284.5 | 8.2 | 0.6 | 17.3 | Smíšená pozice |
| aLLMighty aLLMonds | 165001.9 | 8.8 | 0.5 | 20.3 | Smíšená pozice |
| Els Quantre Fantàstics | 25973.1 | 9.9 | 0.7 | 23.9 | Smíšená pozice |
| Gaians | 20090.5 | 11.3 | 0.7 | 19.0 | Smíšená pozice |
| gex | 17937.3 | 11.6 | 0.5 | 20.5 | Smíšená pozice |
| Optimize to Monetize | -148.9 | 9.1 | 0.3 | -7.8 | Smíšená pozice |
| qs595 | -16282.6 | 10.7 | 0.3 | 15.5 | Smíšená pozice |
| fritezovane opice | -21743.9 | 11.4 | 0.5 | 12.8 | Smíšená pozice |
| Mixstars | -29872.8 | 10.9 | 0.5 | 2.1 | Smíšená pozice |
| 2Good2BeTrue | -33116.4 | 9.4 | 0.4 | -1.5 | Smíšená pozice |
| Lož nemá nohy | -39292.9 | 11.6 | 0.6 | -0.2 | Smíšená pozice |
| Meow | -41869.7 | 11.6 | 0.3 | 13.7 | Smíšená pozice |
| Bazar | -46374.6 | 9.6 | 0.6 | 9.1 | Smíšená pozice |
| Haminka mnaminka | -74775.8 | 11.1 | 0.2 | 1.3 | Neobchodoval / 0 EUR |
| nahé op(i)ce | -80424.0 | 11.1 | 0.6 | 8.5 | Smíšená pozice |
| U235 | -94486.5 | 11.1 | 0.2 | 11.1 | Neobchodoval / 0 EUR |
| Shift Happens | -98856.1 | 11.0 | 0.4 | 4.4 | Smíšená pozice |
| Margin Call Me | -102312.4 | 13.6 | 0.4 | 27.8 | Smíšená pozice |
| Watt Street | -142545.6 | 14.1 | 0.5 | 35.7 | Opačný směr trhu |
| Pastikari | -150108.5 | 12.8 | 0.2 | 29.3 | Smíšená pozice |
| bahnaci.cz | -164393.2 | 12.2 | 1.0 | 10.1 | Smíšená pozice |

Teams positive in window: 5/21; median -39293; best 165284

### 5c. Conditional performance: mean team PnL on days when we lost > EUR 5k (phase 60), and on our worst-decile days; plus fraction of those days the team made money

#### Phase 20: our worst-decile threshold -10902 EUR (n=22 days)

| team | mean_pnl_on_our_worst10%days | pos_frac | overall_mean | corr_us |
|---|---|---|---|---|
| Optimize to Monetize | 1008.73 | 0.45 | 1485.43 | 0.15 |
| qs595 | -3584.54 | 0.41 | 1940.37 | 0.35 |
| 2Good2BeTrue | -4249.37 | 0.41 | 3332.50 | 0.45 |
| U235 | -4987.91 | 0.27 | 1548.64 | 0.35 |
| Watt Street | -5118.69 | 0.41 | 2815.37 | 0.44 |
| Margin Call Me | -5781.64 | 0.45 | 2017.07 | 0.23 |
| Haminka mnaminka | -6500.79 | 0.27 | 1347.60 | 0.45 |
| Lož nemá nohy | -7011.36 | 0.18 | 1667.97 | 0.34 |
| Lambda Mačka | -9313.92 | 0.14 | 185.12 | 0.40 |
| Pastikari | -9432.71 | 0.23 | 4000.94 | 0.52 |
| Shift Happens | -10034.89 | 0.23 | 1638.67 | 0.59 |
| fritezovane opice | -10791.20 | 0.27 | 2889.58 | 0.53 |
| Meow | -12311.27 | 0.14 | 2189.93 | 0.61 |
| nahé op(i)ce | -12713.29 | 0.14 | 3330.08 | 0.55 |
| Mixstars | -13063.12 | 0.14 | 4062.52 | 0.61 |
| gex | -13717.41 | 0.14 | 3561.79 | 0.67 |
| aLLMighty aLLMonds | -15335.78 | 0.18 | 4135.68 | 0.57 |
| Els Quantre Fantàstics | -16950.40 | 0.14 | 3952.18 | 0.61 |
| Bazar | -17088.24 | 0.09 | 2105.21 | 0.57 |
| Gaians | -18864.56 | 0.05 | 3308.91 | 0.64 |
| bahnaci.cz | -19323.89 | 0.00 | 4269.40 | 1.00 |

#### Phase 60: our worst-decile threshold -38093 EUR (n=34 days)

| team | mean_pnl_on_our_worst10%days | pos_frac | overall_mean | corr_us |
|---|---|---|---|---|
| 2Good2BeTrue | -4575.59 | 0.38 | 3508.02 | 0.45 |
| Haminka mnaminka | -4717.65 | 0.35 | 1493.78 | 0.19 |
| Optimize to Monetize | -7554.96 | 0.26 | 3057.02 | 0.34 |
| Meow | -8279.28 | 0.29 | 3029.84 | 0.28 |
| U235 | -13090.35 | 0.26 | -474.93 | 0.22 |
| qs595 | -13149.81 | 0.44 | -203.27 | 0.30 |
| Shift Happens | -15972.01 | 0.29 | 2392.75 | 0.41 |
| Pastikari | -18222.76 | 0.35 | 845.06 | 0.19 |
| fritezovane opice | -21625.73 | 0.26 | 6006.89 | 0.51 |
| Lož nemá nohy | -26236.69 | 0.24 | 2696.59 | 0.56 |
| Mixstars | -28565.63 | 0.21 | 751.02 | 0.54 |
| gex | -29868.75 | 0.24 | 2773.87 | 0.52 |
| aLLMighty aLLMonds | -30572.70 | 0.32 | 3975.28 | 0.50 |
| Bazar | -33130.75 | 0.12 | 1651.47 | 0.65 |
| Gaians | -35367.33 | 0.18 | 4676.89 | 0.68 |
| nahé op(i)ce | -36523.75 | 0.18 | 2935.18 | 0.58 |
| Els Quantre Fantàstics | -38165.55 | 0.21 | 5549.40 | 0.68 |
| Lambda Mačka | -40124.34 | 0.12 | 2948.69 | 0.59 |
| Margin Call Me | -40498.55 | 0.18 | 885.01 | 0.43 |
| Watt Street | -47696.64 | 0.09 | -764.67 | 0.48 |
| bahnaci.cz | -57110.52 | 0.00 | 1959.43 | 1.00 |

### 5d. Regress team daily PnL on ours (phase 60): beta, and daily downside-beta (days we lose)

| team | beta | beta_when_we_lose | mean_when_we_lose | total60 |
|---|---|---|---|---|
| Haminka mnaminka | 0.09 | 0.07 | -1102.22 | 494441.39 |
| 2Good2BeTrue | 0.27 | 0.19 | -2539.53 | 1161153.21 |
| Meow | 0.18 | -0.02 | -4143.55 | 1002878.48 |
| Pastikari | 0.16 | 0.32 | -4180.87 | 279716.19 |
| Optimize to Monetize | 0.30 | 0.21 | -4367.20 | 1011875.00 |
| qs595 | 0.25 | 0.38 | -5414.72 | -67281.95 |
| U235 | 0.18 | 0.05 | -6983.20 | -157201.21 |
| fritezovane opice | 0.55 | 0.33 | -8204.75 | 1988280.42 |
| Shift Happens | 0.42 | 0.08 | -8693.76 | 792001.89 |
| Lož nemá nohy | 0.54 | 0.72 | -9043.41 | 892572.01 |
| gex | 0.55 | 0.80 | -10366.63 | 918150.93 |
| Margin Call Me | 0.53 | 0.68 | -11198.45 | 292937.71 |
| aLLMighty aLLMonds | 0.68 | 0.81 | -11746.65 | 1315819.04 |
| Bazar | 0.56 | 0.69 | -12010.38 | 546637.88 |
| Lambda Mačka | 0.62 | 0.91 | -12100.08 | 976015.28 |
| Watt Street | 0.56 | 0.92 | -13038.83 | -253105.84 |
| Gaians | 0.73 | 0.82 | -13656.83 | 1548051.27 |
| nahé op(i)ce | 0.69 | 0.79 | -13937.58 | 971545.69 |
| Mixstars | 0.58 | 0.60 | -14194.67 | 248588.63 |
| Els Quantre Fantàstics | 0.81 | 0.92 | -14831.79 | 1836851.62 |


## 6. Day-rank and PnL distribution

### Phase 20: rank & tail stats (rank 1 best of 21; bot3 = rank>=19). Sorted by mean day rank.

| team | mean_rank | top3_pct | top1_pct | bot3_pct | bot1_pct | skew | kurt | p05 | p95 | worst | best | loss_days_pct | worst5_sum | mean | std | sharpe_day | cvar5 | upside_to_down |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Els Quantre Fantàstics | 8.98 | 28.44 | 16.59 | 13.27 | 3.32 | -0.28 | 0.73 | -18295.24 | 29275.77 | -43671.73 | 38971.19 | 35.07 | -183641.44 | 3952.18 | 14432.41 | 0.27 | -29811.77 | 1.60 |
| aLLMighty aLLMonds | 9.67 | 28.44 | 9.00 | 18.96 | 5.21 | -0.14 | 0.38 | -21175.98 | 30211.04 | -43674.88 | 47203.50 | 38.86 | -183644.58 | 4135.68 | 15599.54 | 0.27 | -30820.82 | 1.43 |
| Gaians | 9.78 | 18.96 | 4.27 | 7.58 | 1.90 | -0.35 | 1.31 | -22617.34 | 26918.67 | -43674.88 | 38971.19 | 33.18 | -183768.28 | 3308.91 | 13786.67 | 0.24 | -30217.28 | 1.19 |
| bahnaci.cz | 9.91 | 16.59 | 4.27 | 7.11 | 1.42 | -0.05 | 0.64 | -17781.00 | 25685.64 | -29843.13 | 38971.19 | 32.23 | -137335.27 | 4269.40 | 12548.07 | 0.34 | -24617.06 | 1.44 |
| nahé op(i)ce | 10.26 | 16.59 | 5.21 | 15.17 | 6.64 | -0.07 | 0.33 | -19231.70 | 27324.36 | -43674.88 | 39197.68 | 38.86 | -158652.85 | 3330.08 | 14085.22 | 0.24 | -26635.69 | 1.42 |
| gex | 10.27 | 11.37 | 4.74 | 6.64 | 3.32 | -0.26 | 1.34 | -19442.29 | 24920.72 | -43940.49 | 39169.46 | 33.18 | -175695.40 | 3561.79 | 13371.86 | 0.27 | -28651.91 | 1.28 |
| 2Good2BeTrue | 10.29 | 13.27 | 4.27 | 9.48 | 2.37 | 0.00 | 0.88 | -17598.15 | 24551.99 | -34345.79 | 38971.19 | 33.65 | -142316.09 | 3332.50 | 12049.77 | 0.28 | -24588.26 | 1.40 |
| Mixstars | 10.32 | 12.32 | 2.84 | 13.27 | 3.79 | -0.30 | 0.91 | -23592.78 | 27191.44 | -43674.88 | 38971.19 | 36.49 | -167799.32 | 4062.52 | 13761.44 | 0.30 | -29461.54 | 1.15 |
| fritezovane opice | 10.36 | 19.43 | 4.27 | 12.32 | 2.84 | 0.02 | 1.05 | -18370.81 | 24745.32 | -33086.36 | 38971.19 | 38.86 | -158297.24 | 2889.58 | 12669.27 | 0.23 | -26757.59 | 1.35 |
| Pastikari | 10.38 | 18.48 | 4.74 | 17.06 | 6.64 | -0.18 | 0.97 | -16073.50 | 23178.66 | -34141.79 | 38971.19 | 35.07 | -146485.12 | 4000.94 | 11915.16 | 0.34 | -24402.99 | 1.44 |
| Margin Call Me | 11.08 | 16.59 | 7.11 | 16.59 | 9.00 | -0.70 | 1.34 | -23085.03 | 17465.34 | -38464.61 | 38971.19 | 34.60 | -164383.94 | 2017.07 | 11912.81 | 0.17 | -28930.53 | 0.76 |
| Lož nemá nohy | 11.23 | 15.17 | 6.64 | 15.17 | 7.11 | -0.06 | 1.77 | -18047.62 | 19378.22 | -37489.58 | 38971.19 | 33.18 | -156422.85 | 1667.97 | 11545.88 | 0.14 | -25826.56 | 1.07 |
| Meow | 11.34 | 10.90 | 2.84 | 10.90 | 3.79 | 0.01 | 1.07 | -17500.00 | 22682.25 | -40886.58 | 36753.78 | 42.65 | -155422.12 | 2189.93 | 12248.25 | 0.18 | -25104.22 | 1.30 |
| Shift Happens | 11.46 | 10.43 | 2.84 | 14.22 | 1.90 | 0.12 | 1.45 | -15824.73 | 20878.83 | -39639.24 | 37790.72 | 37.91 | -147204.94 | 1638.67 | 11468.14 | 0.14 | -23086.72 | 1.32 |
| U235 | 11.56 | 10.43 | 2.84 | 14.22 | 4.27 | 0.00 | 3.23 | -12282.36 | 14463.20 | -32022.77 | 34450.71 | 34.60 | -110463.12 | 1548.64 | 8233.96 | 0.19 | -18256.83 | 1.18 |
| Watt Street | 11.89 | 9.48 | 1.90 | 18.01 | 8.53 | 0.06 | 1.74 | -14811.20 | 26655.99 | -43674.88 | 36755.48 | 34.12 | -152555.13 | 2815.37 | 11902.66 | 0.24 | -23660.61 | 1.80 |
| Bazar | 12.02 | 9.48 | 4.27 | 18.01 | 6.16 | -0.25 | 1.04 | -20084.64 | 20554.42 | -34611.32 | 38971.19 | 33.65 | -154426.90 | 2105.21 | 12372.31 | 0.17 | -27675.91 | 1.02 |
| qs595 | 12.12 | 10.90 | 3.79 | 16.11 | 5.69 | 0.13 | 1.15 | -18244.77 | 20194.76 | -24971.64 | 38971.19 | 38.86 | -118799.29 | 1940.37 | 10448.84 | 0.19 | -21539.47 | 1.11 |
| Optimize to Monetize | 12.18 | 9.95 | 3.79 | 15.17 | 4.74 | 0.18 | 1.92 | -16977.35 | 22331.32 | -33402.02 | 33253.06 | 36.97 | -145545.32 | 1485.43 | 10800.28 | 0.14 | -24028.10 | 1.32 |
| Haminka mnaminka | 12.73 | 7.11 | 1.90 | 20.85 | 5.21 | -0.36 | 4.29 | -12836.09 | 16587.06 | -43671.73 | 36765.02 | 27.01 | -146497.19 | 1347.60 | 9265.40 | 0.15 | -22073.08 | 1.29 |
| Lambda Mačka | 13.15 | 5.69 | 1.90 | 19.91 | 6.16 | 0.13 | 3.37 | -16247.90 | 15643.34 | -32889.46 | 38971.19 | 36.97 | -142198.00 | 185.12 | 9722.60 | 0.02 | -24347.31 | 0.96 |

### Phase 60: rank & tail stats (rank 1 best of 21; bot3 = rank>=19). Sorted by mean day rank.

| team | mean_rank | top3_pct | top1_pct | bot3_pct | bot1_pct | skew | kurt | p05 | p95 | worst | best | loss_days_pct | worst5_sum | mean | std | sharpe_day | cvar5 | upside_to_down |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Els Quantre Fantàstics | 9.80 | 22.05 | 8.76 | 8.76 | 2.11 | -0.07 | 2.76 | -57051.07 | 65965.83 | -165061.67 | 198946.36 | 41.99 | -635356.97 | 5549.40 | 40669.94 | 0.14 | -86038.26 | 1.16 |
| aLLMighty aLLMonds | 10.16 | 25.98 | 10.27 | 17.82 | 7.85 | -0.29 | 1.65 | -80128.92 | 75561.57 | -174176.49 | 198946.36 | 45.02 | -699994.16 | 3975.28 | 46339.83 | 0.09 | -108364.04 | 0.94 |
| fritezovane opice | 10.25 | 14.80 | 3.93 | 11.78 | 3.93 | 0.44 | 1.60 | -51663.70 | 68112.07 | -85359.45 | 181570.27 | 42.60 | -410662.47 | 6006.89 | 36513.59 | 0.16 | -67979.81 | 1.32 |
| Gaians | 10.40 | 16.92 | 4.53 | 13.90 | 4.23 | 0.14 | 1.52 | -53535.48 | 61052.33 | -134206.00 | 157637.33 | 43.20 | -487067.26 | 4676.89 | 36557.29 | 0.13 | -73900.81 | 1.14 |
| gex | 10.61 | 13.60 | 3.32 | 11.18 | 3.02 | -0.18 | 1.58 | -56116.61 | 62630.82 | -154844.30 | 119108.92 | 39.27 | -550870.11 | 2773.87 | 36449.90 | 0.08 | -80484.78 | 1.12 |
| nahé op(i)ce | 10.76 | 17.52 | 4.83 | 16.62 | 6.34 | 0.04 | 2.18 | -61102.29 | 65908.57 | -151220.57 | 198946.36 | 44.41 | -577606.28 | 2935.18 | 40282.77 | 0.07 | -88113.68 | 1.08 |
| Lož nemá nohy | 10.80 | 10.88 | 3.63 | 6.34 | 2.11 | 0.37 | 6.89 | -48237.10 | 50590.70 | -161127.26 | 198946.36 | 41.39 | -562343.93 | 2696.59 | 32791.07 | 0.08 | -72470.90 | 1.05 |
| 2Good2BeTrue | 10.82 | 6.95 | 1.21 | 7.55 | 1.81 | 0.96 | 7.01 | -27461.77 | 36089.17 | -85071.91 | 133079.34 | 41.09 | -289614.37 | 3508.02 | 20878.21 | 0.17 | -39931.46 | 1.31 |
| Lambda Mačka | 10.88 | 11.48 | 4.83 | 11.78 | 3.32 | -0.39 | 2.65 | -52924.16 | 58416.06 | -137989.01 | 131723.14 | 43.20 | -613628.36 | 2948.69 | 35876.71 | 0.08 | -88931.74 | 1.10 |
| Optimize to Monetize | 10.92 | 11.78 | 2.72 | 11.78 | 3.93 | 0.50 | 4.39 | -41994.48 | 53625.87 | -103159.44 | 158851.57 | 36.56 | -459474.23 | 3057.02 | 29623.28 | 0.10 | -66087.47 | 1.28 |
| Mixstars | 11.05 | 13.90 | 3.63 | 15.71 | 3.63 | -0.09 | 1.89 | -60693.12 | 59043.05 | -141249.30 | 150192.35 | 48.34 | -561793.77 | 751.02 | 36643.22 | 0.02 | -83889.81 | 0.97 |
| Meow | 11.09 | 13.60 | 5.14 | 13.29 | 3.93 | 0.21 | 0.91 | -32690.63 | 42718.71 | -74885.54 | 79124.19 | 45.02 | -295359.48 | 3029.84 | 22836.18 | 0.13 | -42937.02 | 1.31 |
| bahnaci.cz | 11.10 | 13.29 | 4.83 | 11.78 | 4.23 | 0.01 | 1.73 | -50237.77 | 61140.03 | -135202.24 | 138585.42 | 45.92 | -516112.46 | 1959.43 | 34162.64 | 0.06 | -72300.02 | 1.22 |
| Shift Happens | 11.22 | 14.80 | 5.74 | 17.52 | 5.74 | 0.57 | 3.92 | -53378.00 | 64810.95 | -128920.03 | 198946.36 | 39.88 | -492106.09 | 2392.75 | 35029.89 | 0.07 | -71336.11 | 1.21 |
| Margin Call Me | 11.38 | 18.73 | 7.55 | 22.36 | 9.67 | -0.05 | 1.12 | -67106.94 | 72878.56 | -149675.89 | 137884.21 | 48.94 | -633566.37 | 885.01 | 41756.98 | 0.02 | -92013.85 | 1.09 |
| Pastikari | 11.45 | 16.31 | 6.34 | 16.92 | 7.55 | -0.16 | 1.48 | -48547.89 | 45123.62 | -98422.83 | 92595.20 | 40.48 | -422702.50 | 845.06 | 28972.54 | 0.03 | -68927.98 | 0.93 |
| Haminka mnaminka | 11.47 | 9.06 | 1.51 | 16.62 | 3.32 | 0.52 | 8.07 | -18798.95 | 26651.97 | -74739.89 | 93971.63 | 36.56 | -275487.17 | 1493.78 | 15656.50 | 0.10 | -36172.00 | 1.42 |
| Bazar | 11.51 | 12.39 | 3.93 | 12.99 | 4.53 | 0.07 | 4.15 | -43910.59 | 51156.12 | -151220.57 | 119343.54 | 44.11 | -457283.45 | 1651.47 | 29288.17 | 0.06 | -65135.55 | 1.17 |
| Watt Street | 11.73 | 15.41 | 5.44 | 22.96 | 7.25 | 0.01 | 2.98 | -65072.26 | 61608.25 | -162813.52 | 198946.36 | 45.32 | -617544.91 | -764.67 | 39572.44 | -0.02 | -93867.84 | 0.95 |
| qs595 | 11.75 | 10.27 | 3.32 | 16.01 | 7.25 | -0.83 | 2.96 | -44910.99 | 39942.06 | -109000.84 | 84360.64 | 46.83 | -529640.38 | -203.27 | 28110.13 | -0.01 | -75668.16 | 0.89 |
| U235 | 11.83 | 10.27 | 4.53 | 16.31 | 4.23 | 0.12 | 2.64 | -52295.02 | 43901.09 | -93070.72 | 134840.94 | 46.53 | -389947.01 | -474.93 | 27057.63 | -0.02 | -63620.19 | 0.84 |

### Our day-rank histogram (count of days at each rank), by phase

| index | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 21 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | 9 | 15 | 11 | 11 | 11 | 13 | 12 | 12 | 10 | 18 | 9 | 10 | 3 | 7 | 10 | 16 | 9 | 10 | 6 | 6 | 3 |
| 60 | 16 | 12 | 16 | 15 | 13 | 19 | 10 | 15 | 8 | 14 | 29 | 20 | 19 | 20 | 23 | 14 | 13 | 16 | 13 | 12 | 14 |

### Ranks of the top-5 leaders vs us by phase: share of days in rank buckets 1-3 / 4-10 / 11-18 / 19-21

| team | phase | 1-3 | 4-10 | 11-18 | 19-21 |
|---|---|---|---|---|---|
| Els Quantre Fantàstics | 20 | 28 | 32 | 26 | 13 |
| Els Quantre Fantàstics | 60 | 22 | 32 | 37 | 9 |
| fritezovane opice | 20 | 19 | 33 | 36 | 12 |
| fritezovane opice | 60 | 15 | 39 | 34 | 12 |
| Gaians | 20 | 19 | 37 | 36 | 8 |
| Gaians | 60 | 17 | 34 | 35 | 14 |
| aLLMighty aLLMonds | 20 | 28 | 30 | 22 | 19 |
| aLLMighty aLLMonds | 60 | 26 | 28 | 28 | 18 |
| 2Good2BeTrue | 20 | 13 | 39 | 38 | 9 |
| 2Good2BeTrue | 60 | 7 | 44 | 42 | 8 |
| bahnaci.cz | 20 | 17 | 41 | 35 | 7 |
| bahnaci.cz | 60 | 13 | 28 | 47 | 12 |

### Concentration: fraction of phase total PnL earned in best 10% of days / lost in worst 10%

| team | phase | total | best10pct_sum | worst10pct_sum | frac_of_total_from_best10 |
|---|---|---|---|---|---|
| Els Quantre Fantàstics | 20 | 833909.89 | 616138.45 | -488034.18 | 0.74 |
| Els Quantre Fantàstics | 60 | 1836851.62 | 2549045.72 | -2297399.63 | 1.39 |
| fritezovane opice | 20 | 609701.88 | 556465.97 | -428643.37 | 0.91 |
| fritezovane opice | 60 | 1988280.42 | 2499337.93 | -1868850.84 | 1.26 |
| Gaians | 20 | 698179.63 | 583125.88 | -526280.01 | 0.84 |
| Gaians | 60 | 1548051.27 | 2365823.49 | -1995910.05 | 1.53 |
| aLLMighty aLLMonds | 20 | 872628.35 | 669228.51 | -520169.90 | 0.77 |
| aLLMighty aLLMonds | 60 | 1315819.04 | 2736516.02 | -2860950.49 | 2.08 |
| 2Good2BeTrue | 20 | 703156.57 | 549024.02 | -405859.58 | 0.78 |
| 2Good2BeTrue | 60 | 1161153.21 | 1447694.39 | -1044691.79 | 1.25 |
| bahnaci.cz | 20 | 900843.11 | 572903.10 | -414223.51 | 0.64 |
| bahnaci.cz | 60 | 648570.05 | 2164966.17 | -1948150.75 | 3.34 |

Days we ranked #1: 25, top3: 79, bottom3: 54, bottom1: 17 (of 542); overview days_we_won=32

### Monthly roll-up (EUR): us vs median vs lead5 vs full_sell vs oracle

| month | phase | n | us | med | lead5 | best | full_sell | oracle | rank |
|---|---|---|---|---|---|---|---|---|---|
| 2025-01 | 20 | 31 | 207357 | 30876 | 26614 | 487634 | -260662 | 682530 | 7 |
| 2025-02 | 20 | 28 | 128521 | 48632 | 141880 | 470951 | -43 | 588184 | 9 |
| 2025-03 | 20 | 31 | 76740 | 86638 | 137603 | 556489 | 210785 | 743030 | 11 |
| 2025-04 | 20 | 30 | 197310 | 175017 | 180861 | 380693 | 170151 | 560170 | 9 |
| 2025-05 | 20 | 31 | 120691 | 129779 | 148216 | 499412 | 159201 | 643892 | 12 |
| 2025-06 | 20 | 30 | 172848 | 141234 | 140604 | 443706 | 127576 | 591655 | 11 |
| 2025-07 | 60 | 31 | -46407 | -11267 | -54155 | 476736 | -6716 | 703112 | 10 |
| 2025-08 | 60 | 31 | 136048 | 279372 | 362678 | 1366148 | -467738 | 2051672 | 11 |
| 2025-09 | 60 | 30 | -516 | 21372 | 83234 | 968321 | -137437 | 1589608 | 11 |
| 2025-10 | 60 | 31 | -165165 | -87113 | -46540 | 1084958 | -3052 | 1808416 | 12 |
| 2025-11 | 60 | 30 | 140670 | 111617 | 151336 | 1216838 | -72199 | 630196 | 11 |
| 2025-12 | 60 | 31 | 207016 | 312838 | 360811 | 1064608 | -410295 | 1646467 | 13 |
| 2026-01 | 60 | 31 | -44902 | -84136 | -26347 | 1609496 | 339142 | 2245648 | 11 |
| 2026-02 | 60 | 28 | -134825 | -74633 | -51065 | 969998 | 95811 | 1752191 | 10 |
| 2026-03 | 60 | 31 | 264609 | 68826 | -3818 | 1287387 | -221285 | 2085697 | 11 |
| 2026-04 | 60 | 30 | 100720 | 27810 | 118492 | 1160972 | 162089 | 2036411 | 10 |
| 2026-05 | 60 | 31 | 269153 | 390673 | 616515 | 1671167 | 274046 | 2346132 | 12 |
| 2026-06 | 60 | 26 | -25550 | 26304 | 26627 | 979628 | 84726 | 1555227 | 10 |

## 7. Side-accuracy proxy and market-direction persistence (script: /tmp/audit_c10/extra.py)

`pnl_sign_matches_mkt_pct` = % of non-zero-PnL days where sign(team pnl) == sign(full_buy_eur). It is a proxy only; mixed days can be positive with the wrong net side.

#### Phase 20

| team | pnl_sign_matches_mkt_pct | eur_day_buy_right_days | eur_day_sell_right_days |
|---|---|---|---|
| U235 | 59.9 | 2006 | 1167 |
| Shift Happens | 49.3 | -608 | 3514 |
| bahnaci.cz | 48.3 | 3323 | 5060 |
| qs595 | 48.0 | 1861 | 2006 |
| Margin Call Me | 46.9 | 2665 | 1476 |
| Meow | 46.4 | -696 | 4599 |
| aLLMighty aLLMonds | 43.8 | 1758 | 6120 |
| nahé op(i)ce | 41.9 | -517 | 6541 |
| Bazar | 41.1 | -811 | 4540 |
| Lambda Mačka | 40.9 | -2304 | 2263 |
| Haminka mnaminka | 39.6 | -584 | 2960 |
| gex | 38.0 | 1 | 6534 |
| Pastikari | 36.4 | 1674 | 5943 |
| Els Quantre Fantàstics | 36.1 | -402 | 7587 |
| fritezovane opice | 35.4 | -2045 | 7009 |
| Gaians | 34.7 | -1928 | 7681 |
| Lož nemá nohy | 34.5 | -1185 | 4050 |
| Watt Street | 31.4 | -1603 | 6504 |
| 2Good2BeTrue | 30.8 | -3336 | 8899 |
| Mixstars | 29.1 | -1496 | 8703 |
| Optimize to Monetize | 16.0 | -4055 | 6111 |

#### Phase 60

| team | pnl_sign_matches_mkt_pct | eur_day_buy_right_days | eur_day_sell_right_days |
|---|---|---|---|
| Pastikari | 62.3 | 6593 | -6349 |
| Haminka mnaminka | 56.9 | 3049 | -452 |
| Margin Call Me | 55.0 | 1719 | -159 |
| Bazar | 53.3 | 2117 | 1069 |
| fritezovane opice | 52.5 | 5044 | 7212 |
| gex | 52.4 | 2704 | 2862 |
| Shift Happens | 51.4 | 1113 | 3995 |
| Gaians | 51.1 | 4341 | 5097 |
| Els Quantre Fantàstics | 50.5 | 3550 | 8052 |
| Meow | 49.5 | 5324 | 159 |
| bahnaci.cz | 49.4 | -243 | 4717 |
| Watt Street | 49.4 | -1672 | 371 |
| qs595 | 49.2 | -4716 | 5445 |
| Lambda Mačka | 47.6 | 159 | 6440 |
| nahé op(i)ce | 47.5 | -1275 | 8205 |
| Lož nemá nohy | 46.9 | -494 | 6691 |
| aLLMighty aLLMonds | 43.8 | -2163 | 11659 |
| 2Good2BeTrue | 40.9 | -2080 | 10502 |
| Mixstars | 39.9 | -8146 | 11887 |
| U235 | 37.5 | -4634 | 4731 |
| Optimize to Monetize | 34.6 | -5191 | 13381 |

Phase 20: share days buy-right 45%; market-direction lag-1 autocorr (sign full_buy) +0.21; corr(our_net_mwh, full_buy) +0.24; our mean |net MWh|/day 260, gross 340

Phase 60: share days buy-right 56%; market-direction lag-1 autocorr (sign full_buy) +0.09; corr(our_net_mwh, full_buy) +0.05; our mean |net MWh|/day 670, gross 985

#### Phase 60 split into thirds: EUR/day us / median / lead5 / full_sell
- third 1 2025-07-31..2025-11-18: us -38 / med 2471 / lead5 4246 / full_sell -5835; rank 11.2
- third 2 2025-11-19..2026-03-08: us 2587 / med 3041 / lead5 4336 / full_sell 1133; rank 11.4
- third 3 2026-03-09..2026-06-26: us 3846 / med 3372 / lead5 5652 / full_sell 1230; rank 10.7

## Scripts and reproducibility
- /tmp/audit_c10/load.py (loader: overview + days/*.json into panels P/R/MW, hourly H)
- /tmp/audit_c10/analyze.py (sections 1-6, writes /tmp/audit_c10/body.md)
- /tmp/audit_c10/extra.py (section 7, writes /tmp/audit_c10/extra.md)
- Run: `cd /tmp/audit_c10 && /home/dev/projects/personal/second-foundation-quant/.venv/bin/python analyze.py` (python only, no repo writes besides this md)
- Refresh run once at the start: `research/krejzac/fetch.py` -> 542 days on disk, 19 fetched, latest 2026-06-26.

## Data caveats (read before using numbers)
1. Phase assignment is by round number (1-211 = 20 MW, 212-542 = 60 MW), inferred from our own gross MWh (<=480 until round 211) plus pnl.jsonl timestamps. The overview `cap_mw` field is not chronological and is not used. No round has run at 180 MW yet. All 21 teams are assumed to face the same caps.
2. The two phases cover different calendar days, so a 20->60 comparison mixes size effect with market regime. Market oracle/day rose 2.83x and mean |full_buy| rose 2.74x against a 3.0x cap ratio.
3. `implied_avg_mw` is a signed net average and exists on only ~42% of team-days. It is near zero for many teams, so PnL/MWh is unstable and mostly blank (pnl_per_mwh shown only when computable). Use `pnl_per_oracle_%` instead.
4. `inferred_style` is a per-day label derived from the realised day (e.g. "Plný prodej" = whatever matched full-sell that day), so "winning style per day" is partly tautological. Per-team fingerprints are more informative.
5. Leaders have only daily PnL in the files. Hour-block and driver gaps are exact for us only. Gap-to-leaders by driver, regime and direction is at day level.
6. Overview `our_pnl_eur` and the days-file team PnL for us differ slightly (phase-60 mean 2125 vs 1959 EUR/day; totals about 55k apart; pnl.jsonl differs from overview by up to 54.9k on a single day). Phase tables use the days-file figures, and sections 3-4 use the overview figures for `us`.
7. "Leaders" = top-5 by total over 542 days (Els Quantre Fantàstics, fritezovane opice, Gaians, aLLMighty aLLMonds, 2Good2BeTrue). This is leaders-by-hindsight, not by phase-20 rank.
8. Section 5c shows pos_frac = 0.00 for us on our own worst decile, which holds by construction.

## Collector notes (opinions; max 10 bullets)
- **Rank flips between phases.** We are #1 of 21 at 20 MW (900k, 4269 EUR/day, t=4.9) and #13 at 60 MW (649k, 1959 EUR/day, t=1.0). The other 20 teams moved 20->60 by anywhere from -3.6k to +3.1k EUR/day (ours is -2.3k). Leaders gained (fritezovane opice 2.9k→6.0k, Els 4.0k→5.5k, Gaians 3.3k→4.7k). Pastikari (-3.2k), Mixstars (-3.3k) and Watt Street (-3.6k) fell as we did.
- **Our side call has no measurable skill at 60 MW.** Net side matches the market-day sign on 169 of 330 days (51%), against 131 of 211 (62%) at 20 MW. corr(our_net_mwh, full_buy) is +0.05 at 60 MW vs +0.24 at 20 MW. Our payoff is asymmetric but not helpful: +22.7k EUR when right and -19.5k when wrong, against lead5's +16.5k and -7.7k. We take more variance than the leaders per call, with a lower hit rate.
- **We lose most on sell-right days.** At 60 MW we make 4717 EUR/day on sell-right days against lead5's 8505, and 55 EUR/day on buy-right days against lead5's 1738. The sell-right gap is -3.8k EUR/day (-557k in total) and the buy-right gap is -1.7k EUR/day (-310k). By driver, wind-dominated days hold -799k of the roughly -867k total gap to lead5, and large-|full_buy| days hold -586k.
- **Hour block.** At 60 MW we lose money in 00-05 UTC (-1214 EUR/day) and 20-23 UTC (-366), and earn only in 10-15 UTC (+2292). Oracle capture is -11% to +12% by block, against 18-23% at 20 MW. By hourly driver, residual-driven hours cost us -526k EUR at 60 MW (capture -29%). Wind and solar hours capture only 4.6% and 8.8%. All of this is our own data only.
- **Leaders are not diversified from each other, and neither are we.** At 60 MW the five leaders correlate 0.39-0.77 pairwise, and our correlation to them is 0.45-0.68. PC1 explains 43% of 60 MW PnL variance and the mean pairwise correlation is 0.37. The only teams with low correlation to the crowd (Haminka mnaminka, Pastikari, Meow; mean 0.14-0.25) have mixed results: Meow (+3.0k EUR/day, 1.0M) and Optimize to Monetize (+3.1k EUR/day) are positive, Haminka is +1.5k and Pastikari +0.8k. No low-correlation team out-earns the leaders.
- **Drawdowns are shared.** In our worst 60 MW 14-day windows (2026-01-27..02-09: -288k; 2025-10-08..21: -181k; 2025-08-18..31: -164k) the field median was -187k, -82k and -39k. In the first, only 2 of 21 teams were positive. 2Good2BeTrue was positive in the first (+36k, net short -11 MW, a low-variance style) and mildly positive in the 2025-10 window (+3k). aLLMighty aLLMonds (+76k) and Lambda Mačka (+22k) were net long in 2025-10. In 2025-08, Lambda Mačka (+165k) and aLLMighty aLLMonds (+165k) were positive while we were not (-164k). Nobody is reliably positive when we lose: the lowest mean PnL on our worst-decile days is -4.6k (2Good2BeTrue), and the leaders lose -22k to -38k.
- **Trivial books vs us.** At 20 MW, always-sell earned 432k (t=1.6) against our 901k. At 60 MW it lost 388k against our 703k, so the market was not simply short-biased. A static time-of-day book had in-sample 3.6k EUR/day at 60 MW but walk-forward 18 to 1.6k EUR/day and -3.6k on a first-half→second-half split, so there is no stable static pattern to exploit. We beat every trivial walk-forward book at 20 MW (4269 vs ≤3851) and lose to the in-sample static book at 60 MW (2125 vs 3594; in-sample only, so not achievable).
- **Headroom is huge, capture is tiny.** Oracle averages 21.1k EUR/day at 20 MW and 59.8k at 60 MW. We capture 20.2% then 3.6%, lead5 16.7% then 7.9%, and best-of-day 73.7% then 67.7%. Per-team capture of oracle at 60 MW ranges from -1% (Watt Street) to 10% (Els). Nobody comes close to 20%+ at 60 MW.
- **Tail shape.** At 60 MW our daily PnL has std 34.2k, skew 0.01 and CVaR5 -72k (worst day -135k). Leaders look similar: Els std 40.7k, fritezovane opice 36.5k, Gaians 36.6k. Our upside/downside ratio (p95/-p05) is 1.22, against 1.32 for fritezovane opice and 1.31 for 2Good2BeTrue. Our best 10% of days sum to 2.16M against a worst 10% of -1.95M, so the 60 MW total is the small residual of two large offsetting tails (3.3x the total). No fat-left-tail anomaly, but the Sharpe-per-day is 0.06 vs 0.16-0.17 for the best (fritezovane opice, 2Good2BeTrue). We are top-3 on 13% of days and bottom-3 on 12% at 60 MW, against 17% and 7% at 20 MW, so mean rank is flat ~10-11 and the edge is not in rank.
- **Possible interpretations (untested here).** The 20 MW lead may have been partly regime luck, since the market was sell-right on 55% of days at 20 MW and the lag-1 market autocorrelation was +0.21 vs +0.09 at 60 MW. That makes a persistence-following strategy pay at 20 MW and less at 60 MW. The winners at 60 MW are mixed-position teams with no single obvious style. Lower-variance books (2Good2BeTrue, Meow, Haminka) are not top earners but also have the lowest drawdowns. The question for the judges is whether the 60 MW gap is skill decay or one bad regime stretch: our EUR/day by thirds at 60 MW was -38, 2587 and 3846 vs lead5 4246, 4336 and 5652, so the gap to lead5 narrowed from 4.3k to 1.8k EUR/day.
