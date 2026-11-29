# sf60_conf pre-registration (written 2026-11-28, before any result)

Multiplier m on the v2rs book quantity: q' = min(60, m·|Ŝ|/(2·K0)), same tranche layout as v2rs. Base m = 1.
Gate-legal: day D uses only settled hours of days ≤ D−2 (conservative, same rule as sf60_level / _v2rb_core.shift).
Residual r = spread − Ŝ.

| variant | rule |
|---|---|
| confd  | σ̂_D = std(r) over all hours of days D−31..D−2 (≥ 10 d); ref = median σ̂ of the previous 365 days (≥ 20 values); m = clip(ref/σ̂_D, 0.25, 2) all hours |
| confh  | same, σ̂ per hour-of-day (same hour, days D−31..D−2, ≥ 10 values); ref = median of that hour's σ̂ history |
| coh0.3 | c = |Σ_h Ŝ_h| / Σ_h |Ŝ_h|; m = 0.5 if c < 0.3 else 1 |
| coh0.5 | m = 0.5 if c < 0.5 else 1 |
| cohlin | m = 0.5 + 0.5·c |
| asym0.5 / asym0.75 | if mean spread over days D−11..D−2 > 0: SELL hours m = f, BUY hours 1; else 1 |

Evaluation at 60 MW, paired daily Δ vs base:
1. history 550 d, gate engine research/leaders60/bt.py settle (clear_book + self-impact, kreal 0.0195); base must reproduce 7 889 550.
2. live 2025-01..09 replay, analytic proxy as sf60_level (logged Ŝ_v2r + v2rb shift, dashboard spreads, pnl = q·spread − K q², K 0.02).
PASS = history paired t ≥ 2 AND live Δ ≥ 0 AND history Δ ex-top-5 days > 0. 7 variants → a lone t≈2 is weak.
