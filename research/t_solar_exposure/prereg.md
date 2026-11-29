# Pre-registered configs (written before any PnL of the candidates was computed)
Thresholds were set from the solar feature distribution only (common.py output, monthly means).
All act on midday hours 08-15 UTC only. Gate-legal: features use realised data ending D-2.
- A  `midcap`: if sol_q90_21 (21-day q90 of daily midday q90 realised solar, to D-2) > 18000 MW -> q = 0.5 * q_live.
- B  `shape_shrink`: if se_vol_21 (21-day sd of daily-mean midday solar error, to D-2) > 3.0 GW -> remove half the
     shape tilt: dq = -0.5 * 2 MW/EUR * sh14.
- C  `shape7_sunny`: if sol_q90_21 > 18000 MW -> use a 7-day hour shape instead of 14: dq = 2 * (sh7 - sh14).
Evaluation: increments over team.net_energy_mwh. Curve re-clear (released curves 2026-05-06..2027-12-19, k 0.02),
linear proxy K 0.0195 / 0.03 on all days. No other configs.
