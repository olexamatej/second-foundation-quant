| piece | prod metric | clean-room metric | Δ (%) | paired t | months CR better/worse | winner |
|---|---|---|---|---|---|---|
| Solar level MAE (MW; % of installed) | 927 (4.56%) | 849 (4.18%) | -8.4 | -6.48 | 11/0 | clean room |
| Solar surprise corr vs common ref (equal-weight blend) | 0.287 | 0.328 | +14.4 | +3.56 | 9/2 | clean room |
| Wind level MAE (MW; % of installed) | 1733 (10.04%) | 1738 (10.06%) | +0.2 | +0.36 | 7/4 | tie |
| Wind surprise corr vs common ref (equal-weight blend) | 0.180 | 0.133 | -25.9 | -0.96 | 4/7 | tie |
| Demand level MAE (MW; % of mean demand) | 793 (4.36%) | 752 (4.14%) | -5.2 | -4.22 | 11/0 | clean room |
| Demand surprise corr vs common ref (equal-weight blend) | 0.238 | 0.362 | +52.2 | +5.16 | 10/1 | clean room |
| Thermal shortfall MAE (MW; realised-announced), clean room = nuclear+fossil total | 613 | 638 | +3.9 | +2.61 | 2/9 | production |
| Thermal shortfall corr(pred, realised) | 0.495 | 0.429 | -13.2 | +2.26 | 1/10 | production |
| DA price MAE (EUR/MWh; % of mean |DA|) | 21.59 (32.4%) | 3.44 (5.2%) | -84.1 | -26.85 | 11/0 | clean room |
| DA price RMSE (EUR/MWh) | 27.26 | 6.87 | -74.8 | -15.35 | 11/0 | clean room |
| Spread forecast MSE skill vs 0 (%) | -6.51 | -0.24 | +6.3 | -3.81 | 10/1 | clean room |
| Spread corr(pred, realised) | 0.085 | 0.148 | +74.6 | -3.81 | 10/1 | clean room |
| Spread sign hit rate | 0.521 | 0.547 | +5.0 | +2.63 | 10/1 | clean room |
| Frictionless PnL, 60 MW sign (EUR/day) | 4537 | 7660 | +68.8 | +1.74 | 8/3 | tie |
| Frictionless PnL, own sizing, 60 MW cap (EUR/day) | 4567 | 7790 | +70.6 | +1.79 | 8/3 | tie |
| Frictionless PnL, 180 MW sign (EUR/day) | 13610 | 22979 | +68.8 | +1.74 | 8/3 | tie |
| 50/50 blend vs prod S: frictionless 60 MW sign PnL (EUR/day) | 4537 | 6533 | +44.0 | +1.88 | 7/4 | tie |
| [struct-only] Prod s_struct vs cr spread_a: MSE skill vs 0 (%) | -0.32 | -0.24 | +0.1 | -0.06 | 6/5 | tie |
| [struct-only] Frictionless PnL, 60 MW sign (EUR/day) | 8884 | 7660 | -13.8 | -0.71 | 4/7 | tie |
| [struct-only] 50/50 blend (prod s_struct + cr_a) vs prod s_struct, 60 MW sign PnL | 8884 | 8995 | +1.2 | +0.10 | 6/5 | tie |
| [internal] prod s_struct vs prod final S-hat (after ridge+drift), 60 MW sign PnL | 4537 | 8884 | +95.8 | +2.99 | 9/2 | n/a (prod struct-only vs prod final; 'clean room' col = s_struct) |
