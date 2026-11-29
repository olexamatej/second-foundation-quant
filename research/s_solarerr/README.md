# s_solarerr: beat da_view as a forecast of realised solar (summer), then trade the predicted error

Research only, nothing deployed. Data: mirror CSVs via `t_solar_hunt/panel.parquet` and the released curves. No game API calls.
The 3 configs were pre-registered in the `sig.py` docstring before any result. Leg for all three: dq_h = clip(−40·ê_GW·cap/180, ±40·cap/180), h 7–17, |q0+dq| ≤ cap, added on top of team.net_energy_mwh. All fits use days ≤ D−2.

- M1 STACK_RG: walk-forward ridge of e = sa − sd on the 4 provider deviations, separate for each hour block (6–9/10–14/15–19) × 3×3 regime (clear-sky-index tercile × relative-dispersion tercile), trailing 120 d, refit weekly.
- M2 B3_COND: 0.5·b3_h (mean e over D−4..D−2), applied only when D's (ci, dispersion) tercile matches the modal tercile of D−4..D−2.
- M3 SHIFT: median peak-timing shift and width warp of sd vs sa over D−15..D−2, applied level-neutral to D's sd.

## Forecast skill (MAE of e, h 6–19, sd > 0.3 GW; t = daily paired)
| | S26 (R2) | S27 (R3) | Mar-28 |
|---|---|---|---|
| M1 | +2.1 % t0.92, IC +0.21 | **−4.5 % t−2.05**, IC +0.06 | +2.6 % |
| M2 | +1.4 % t2.31, IC +0.15 | −0.5 % t−1.09, IC 0.00 | +2.9 % |
| M3 | −0.9 % t−3.76 | −0.5 % t−1.73 | −0.7 % |
M3: the median fitted shift is 0.0 h with width 1.00 in both summers. The providers have no peak timing or width bias.

## Increment over the live book (€/d)
| cfg | re-clear R2 | re-clear R3 | S26 | S27 | N60 | ex5 R3 | z_comb RC / proxy | placebo rank | verdict |
|---|---|---|---|---|---|---|---|---|---|
| M1 | +112 t0.97 | −1425 t−2.12 | −57 | −626 | −3444 | −2058 | −0.81 / −0.80 | 18/20 | KILL |
| M2 | +71 t2.16 | +118 t0.53 | +158 t2.23 | +112 t0.29 | −333 | −252 | 1.90 / 1.77 | 3/20 | KILL (z < 2, Tier A fails) |
| M3 | −97 t−2.66 | +179 t0.88 | −167 t−2.28 | +309 t0.79 | −83 | −116 | −1.26 / −1.37 | 4/20 | KILL |
