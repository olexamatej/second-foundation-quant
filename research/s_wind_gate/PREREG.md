# s_wind_gate PREREG (written 2026-11-29 ~06:20 UTC, before any result)

Problem: big losses on days with wind surplus (realised >> DA view, spread < 0) while we are long 08–15 UTC (e.g. 2028-04-28).
All signals are gate-known on D-1 12:00 (the D provider wind forecasts in the brief, plus the D-1 23:00 row the bot already logs).

Signals (per delivery day D, wind in GW):
- z  = (mean_p f_p(D,00) − mean_p f_p(D-1,23) − 0.3) / 2.3  (exactly bot `wind_jump_z`). z < 0 = wind expected above the DA view.
- dv = mean over 08–15 of (provider-mean − da_view). dv > 0 = providers see more wind than the auction.

Variants (180 MW scale; R2 60 MW days scaled /3 for linear legs, cap level 0 MW unchanged), applied only at hours 08–15, as a
market-order increment over the logged live net q_own, clipped to ±cap:
- V1 JCAP:  if z < −0.5: q = min(q_own, 0)          (cut midday long, no flip)
- V2 JLIN:  q = q_own + clip(+40·z, ±60)            (extra midday jump weight; negative z sells)
- V3 DCAP:  if dv > 0.5: q = min(q_own, 0)
- V4 DLIN:  q = q_own + clip(−30·dv, ±60)

Evaluation: exact curve re-clear (rhat_mm_verify harness via t_summer_solar loader) at k 0.02 (0.028 check) on S26 (2026-05-06..09-30, 60 MW)
and S27 (2027-04-01..09-30, 180 MW); 2028 proxy (linear K 0.0195/0.03): 2028-01..03-19 (trs_hourly q0) and 2028-04-20..05-28 (r3live logged net).
Tier B pass: z(S26,S27) ≥ 2, both summers > 0, ex-top-5 > 0 in both, placebo (19 circular day shifts 5..59) share ≥ real < 10 %.
No threshold or gain is tuned after seeing results; any later variant is labelled post-hoc.
