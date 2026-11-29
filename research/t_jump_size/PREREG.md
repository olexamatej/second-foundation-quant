# t_jump_size: pre-registration (written before any re-clear result was seen)

Family: sizing of the midnight wind-jump leg. Baseline = live 80/40 (q += 80·z·w(h) for 06-23, 40·z for 00-05).
z = (mean_i jump_i − 300)/2300, jump_i = fc_i(D,00) − fc_i(D−1,23), 4 providers.

Configs (max 4, fixed now):
1. J100 : 100/50 (×1.25 of live leg).
2. J120 : 120/60 (×1.5).
3. CONVEX : z·|z|^0.5, scaled by constant c so mean |leg| equals 80/40 mean |leg|; c fitted on R2 days only, then frozen.
4. AGREE : z·(1.25 if all 4 provider jumps share sign of mean jump else 0.85), scaled to 80/40 mean |leg| (c from R2 only).

Evaluation: increment over our actual logged net/book (team.net_energy_mwh / runs/live/pnl.jsonl), candidate book =
actual + (leg_cand − leg_80/40), clipped to cap. Exact curve re-clear (own book stripped from released curves) for all
curve days; linear proxy K 0.0195 / 0.03 elsewhere. R2 (60 MW) leg scaled ×1/3 (cap ratio).
Report per config: €/d, t, era split, newest 60, ex-top-5, worst day, max DD, month signs, combined z,
plus risk view: mean − λ·var, P(day < −150k), CVaR5.
Placebo (circular day shift of z) for anything that passes.
