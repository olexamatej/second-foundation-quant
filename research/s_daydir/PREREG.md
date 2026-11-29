# s_daydir pre-registration (written before any OOS look)
Targets: Yd = sum over 24h of spread on day D; Ym = sum over 10-15 UTC.
Features (all gate-legal at D-1 12:00): for wind/solar/load: provider-mean day mean (GW), provider std (day mean),
da_view − provider mean (day mean); solar midday (10-15) provider mean and da_view−pm; residual load = load−wind−solar (provider means);
D-1 DA level (24h mean) and D-1 shape (10-15 mean − day mean); b3/b7 = mean midday solar err (real−da_view) over D-4..D-2 / D-8..D-2;
wind b3 (day-mean wind err D-4..D-2); weekend dummy; sin/cos doy. Thermal skipped (only in r3b, no history before 2027-09).
Model: ridge alpha=10 on train-standardised features, expanding window from 2025-07-31, retrain monthly with cutoff = month start − 2 days.
OOS: summer 2026 (Apr–Sep 2026), summer 2027 (Apr–Sep 2027), Mar 2028. Metrics: Spearman IC, sign hit rate, t of IC.
Gate to leg test: IC > 0 with t ≥ 2 in BOTH summers for that target.
Legs (only if gate passes): q_h = clip(g·pred_per_hour, ±60) increment over live book, g ∈ {2, 4} MW per €/MWh;
D-leg on all 24h (pred = Yd/24), M-leg on 10-15 (pred = Ym/6). Curve re-clear where curves exist; placebo = circular day shift of pred.
