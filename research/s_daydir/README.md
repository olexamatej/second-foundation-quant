# s_daydir: MCM-style whole-day direction (research only)
Prereg: PREREG.md (features, ridge α=10, monthly expanding WF, gate IC t≥2 both summers, g∈{2,4}). Scripts: feat.py → wf.py → proxy.py/proxy2.py → reclear_dd.py.

OOS signal (Spearman IC, t): Yd S26 +0.156 (2.1), S27 +0.167 (2.3), winter 26/27 +0.03, Q1-26 −0.03, Mar-28 +0.07 (n17).
Ym S26 +0.18 (2.5), S27 +0.07 (0.9) → fails the gate → KILL. Hit rate on Yd is only 52–56%; corr(pred, live daily net) is 0.25–0.30, so the signal partly overlaps the live book.

D-leg dq_h = clip(q0 + clip(2·pd/24, ±60), ±cap) − q0, all 24 h (R2 scaled ×3):
| view | S26 (60 MW ×3) | S27 (180) | combined z |
|---|---|---|---|
| curve re-clear | +6.4k t1.83 ex5 +2.2k mo5+/1- | +2.3k t1.55 ex5 +0.4k mo4+/2- | **2.39** |
| re-clear placebo (shift 37 d) | +0.6k t0.16 | −1.3k t−0.73 | −0.4 |
| proxy K .0195 | +4.6k t1.55 | +2.5k t1.85 | 2.40 |
| proxy K .03 | +4.6k t1.53 | +2.4k t1.78 | 2.34 |
Full-year OOS proxy: R2 2026 +0.6k t0.24, R3 +0.6k t0.91 (z 0.82); new60 +0.2k t0.14; Mar-28 −0.5k (n19). Placebos (shift 37/91/183) are all ≤ 0 on summers.
g4 (proxy, uncapped-increment version) is no better than g2 and has fatter tails. Verdict: D-leg season-gated Apr–Sep = marginal PASS_B (summer z 2.39 re-clear); Ym = KILL; the leg out of season = KILL.
