# s_priceform pre-registration (written before any result was seen, 2026-11-29)

Increments over the live book (team.net_energy_mwh), exact re-clear on released curves (extra market order added to the
actual curve), realised impact k=0.0195 (and 0.03). Seasons: summer 2026 (2026-05-06..09-30, 60 MW), summer 2027
(2027-04-01..09-30, 180 MW). Size unit u = cap/6 (10 MW at 60, 30 MW at 180). All features gate-legal: da_view
forecasts for D, D-1 curve elasticity (released with D-1 DA), trailing windows end at D-1 (forecast) / D-2 (realised).

- L1 MIDLONG: h 09-15 UTC, dq = +u if resid-load fcst RL=load-wind-solar (da_view) < trailing-28d 30th pct of RL same
  hour AND D-1 elasticity E (net MW within cp±5 EUR) > trailing-28d median E same hour (flat curve). Else 0.
- L2 PFREG: h 06-20, per 3h block OLS of spread on [solar GW, solar GW^2, RL GW, log E], fit on the OTHER summer
  (cross-season), dq = clip(u*pred/10, +-u).
- L3 RAMP: h 17-20, OLS of spread on [solar(15h)-solar(h) GW, RL GW, log E] per hour, fit on the other summer,
  dq = clip(u*pred/10, +-u).
Pass per brief tiers; placebo (circular day shift of dq within season) for any pass.
