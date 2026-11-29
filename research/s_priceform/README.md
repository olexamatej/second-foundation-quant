# s_priceform: solar edge from price formation (summer 2026 @60 MW, summer 2027 @180 MW). Verdict: all KILL

Pre-registration: PREREG.md (written before results). Scripts: build.py (frame plus exact re-clear of dq ∈ {±0.5u, ±u}
added as market orders on the released curves, u = cap/6), diag.py, legs.py. The increment is measured over the actual
live net (team.net_energy_mwh), with realised impact k = 0.0195 and 0.03 (the results barely differ).

## Legs (re-clear, k=0.0195, €/d)
| leg | S26 mean (t) | S26 ex5 | S27 mean (t) | S27 ex5 | S27 worst | newest60 | comb z | verdict |
|---|---|---|---|---|---|---|---|---|
| L1 MIDLONG (09-15 long if RL<p30 & flat D-1 curve) | −251 (−2.25) | −399 | −158 (−0.58) | −494 | −17.4k | −334 | −2.0 | KILL |
| L2 PFREG (cross-season OLS on sol, sol², RL, logE1) | +259 (+1.22) | +32 | +680 (+0.65) | −339 | −48.9k | +593 | +1.32 | KILL |
| L3 RAMP 17-20 (solar drop, RL, logE1) | −1 (−0.01) | −80 | +412 (+1.56) | +139 | −17.6k | +679 | +1.10 | KILL |
No placebo was run because nothing passed. Spring 2028 could not be tested because there are no curves after 2027-12-19.

## Diagnostics
- (1) The gate-known solar LEVEL, RL and curve slope explain almost nothing of the spread (per-block R² 0.01–0.08, |t|<2 for
  solar level in all blocks). DA already prices the forecast level. The only stable term is RL in S26 (t 2–4), and it flips sign in
  S27 midday.
- Convexity is real but comes from the realised error. Midday spread slope is −15.4 per GW of surplus vs −18.6 per GW of shortfall (S26), and
  −12.8 vs −17.9 (S27). It is not gate-predictable, because we do not know the error's sign.
- (2) Midday by solar tercile: high-solar hours are right-skewed (skew 0.7) with DA<0 shares of 16% and 28%. The mean spread there is
  −14 (S26) and +5.7 (S27), so the sign flips between seasons and there is no static edge. On a steep SAME-day curve, the midday spread
  is +12.5 / +14.2 in both seasons, but D-1 vs D elasticity correlation is 0.1. Lagged, it gives +44 (t 0.27) and +767 (t 1.3),
  which is exploratory only and KILL.
- (3) Evening 17-20 mean spread is −5.6 (S26) and −0.5 (S27), with no monotone pattern by solar-drop tercile. The ramp is not
  systematically mispriced.
