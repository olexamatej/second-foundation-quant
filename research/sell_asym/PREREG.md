# sell_asym pre-registration (written 2026-11-29 before any PnL number of the grid below was computed)

Known before writing (diag0, market data only + our realised book): daily mean spread skew per era is within +-0.3
(arch23 -0.26, arch24 -0.29, r1 +0.28, r2 -0.07, r3 +0.12/+0.01/+0.27); tail means are symmetric. So the "sell days are
fat-tailed" premise is NOT supported in the market distribution. The grid is still run as pre-registered.

Book: gate-known target q_live (master v2rs target: 0.641*S + 2*shape14 + 80*z*w, night 40*z, clip 180).
qbar = 24 h mean of q_live (gate-known). Delta = qbar - f(qbar) is subtracted from every hour of q_live.
Re-clear: q_live' feeds the unified centre (r_hat + alpha*q_live' + extras) of the master book (M60 = ew5-nel-8-44,
alpha 0.60, ladder 8..44; also reported vs the previous CUR55 book). Proxy: q' scored as q*(y + K*q_us - K*q), K 0.0195/0.03.

| id | f / change | proxy | re-clear |
|---|---|---|---|
| A1 LCAP20 | qbar' = min(qbar, 20) | yes | yes |
| A2 LCAP0 | qbar' = min(qbar, 0) | yes | yes |
| A3 LSH50 | qbar>0: 0.5*qbar | yes | yes |
| A4 SSH50 | qbar<0: 0.5*qbar (mirror control) | yes | yes |
| A5 SYM50 | 0.5*qbar both sides (control, ~killed C3) | yes | yes |
| A6 BUYCAP90 | hourly buy cap 90 MW (proxy min(q,90); ladder cap_buy 90) | yes | yes |
| A7 BUY75 | buy side x0.75 (proxy q>0 x0.75; ladder buy tranches x0.75) | yes | yes |
| A8 SYMCAP20 | |qbar| capped at 20 both sides (concave clip) | yes | yes |
| A9 RLSH50 | e = 24h mean(centre_h - DA_{D-1,h}); e>0: centre -= 0.5*e | no (no gate R_hat on archive) | yes |
| A10 RLCAP10 | e>10: centre -= (e-10) | no | yes |

Asymmetry claim needs: A1-A3 (or A6/A7) better than the mirror A4 and the symmetric A5. Tiers as in the task.
