# SF60 A6: online expert weighting (Hedge) over Ŝ and simple experts (read-only, nothing deployed)

**Verdict: FAIL, no change.** All 24 configs are negative on history (t −2.1..−7.3) and on live 2025-01..10-24 (t −1.75..−2.5). Ex-top-5 is negative everywhere.

Method (`hedge.py` → `out.txt`, `results.csv`). It reuses the sf60_level loaders and PnL proxy: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02·q².
- Experts, as positions per hour: base (live-config Ŝ), half base, flat, full buy, full sell, per-hour trailing-spread EWMA (hl 7 d, 30 d), and expanding per-hour climatology. All use only days ≤ D−2.
- Weights: softmax(η · discounted Sharpe-like score of each expert's trailing daily proxy PnL, days ≤ D−2, decay hl). η = ∞ means follow-the-leader. Weights are set per day or per 6 h block. mix = share pinned to base. Base is used alone until 10 days of history exist.
- Grid: η {1, 3, ∞} × hl {10, 30} × gran {day, block} × mix {0, 0.5}. Δ is paired daily vs base.

Expert totals (k€): hist base 8173, hr7 2460, hr30 1767, clim 717, buy −958, sell −941. Live base 2362, hr7 900, hr30 776, sell +26, buy −944, clim −372.
Best rows (least bad):
| cfg | hist Δ k€ (t, ex5) | live Δ k€ (t, ex5) |
|---|---|---|
| η∞ hl30 day mix.5 | −211 (−2.10, −294) | −418 (−2.00, −623) |
| η3 hl30 day mix.5 | −347 (−3.64, −406) | −411 (−2.29, −566) |
| η3 hl30 block mix.5 | −728 (−4.15, −850) | −331 (−1.75, −510) |

Live Jul 2025 is the only positive month (+50..+230k), which is the regime flip the angle was meant to exploit. It gives the gain back in Aug–Oct. Base dominates every simple expert over any window long enough to estimate weights. Weight moves are noise-chasing, the same failure as sf60_level.

Not covered: per-strategy Ŝ series for the bot/ v0..v4 variants. No stored series was found, and rebuilding them did not fit the 25-minute budget. They are highly correlated with base (same core), so a pool dominated by one expert is unlikely to change.
Data: /tmp/sfa6 (dashboard range r_*.json through 2025-10-27, VM v2rb_shat.jsonl copied read-only). Not committed.
