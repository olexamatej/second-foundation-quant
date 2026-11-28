# sf180_levers/consensus: shrink Ŝ only when it disagrees with a cheap consensus prior

Lever for the 180 MW phase. Diagnosis (research/leaders60/REPORT.md, research/sf60_diag/*): the gap to the leaders
comes from ~6 trend days on which Ŝ bet heavily against the day's trend. Size cuts, night cuts, drift/bias overlays
and lag-1 overlays are already KILLED on history; this tests only a *conditional* shrink. `bot/` is not touched.

## Pre-registration (written 2026-11-29 before any result was computed)
Base = A = live v2rs book (`v2rs0.0195_20_0.5`, q = min(cap, |Ŝ|/2·0.0195), +20 € on half). Variant `<P>_<m>`:
q_h → m·q_h if prior_h ≠ 0 and sign(Ŝ_h) ≠ sign(prior_h); otherwise q_h unchanged. Prices are unchanged
(the ladder is rebuilt for the smaller q, same as R/N in rollback). m ∈ {0, 0.5}.
Priors (gate = D−1 12:00 UTC; spread s = realised − DA):
- `hb` dashboard hourly bias: +1 for UTC 06–16, −1 for UTC 20–23, 0 otherwise (no shrink at 0).
- `dr` long-run drift: sign of the mean hourly spread over the 90 days of hours delivered before the gate.
- `l1` lag-1: sign of Σ s over D−1 00–11 UTC (dashboard lag-1 definition; the 11:00 hour ends at the gate).
Six variants: hb_0, hb_0.5, dr_0, dr_0.5, l1_0, l1_0.5.

Evidence: history 550 d (2023-07..2024-12) at 180 MW/10 on `research/sizing/evaluate.py` (same as
`sf60_diag/rollback/hist180.py`), K = 0.0087/0.02/0.028; live replay on `research/shadow_eval` (via the
`sf60_diag/rollback/live.py` tap), p180 projection, K = 0.0087/0.0195/0.028, plus the actual 60 MW days.

Decision rule (SHIP needs all of these for one variant, else KILL):
1. history Δ > 0 at all three K, and drop-top-5 Δ > 0 at all three K;
2. combined t = (t_hist(K 0.02) + t_live_p180(K 0.0195))/√2 ≥ 2.5;
3. live p180 Δ ≥ 0 at all three K;
4. months +/− reported (no threshold).
AGENTS.md's stricter gate wants live t ≥ 2.5 on its own; report it, and flag SHIP as "brief-gate only" if live t < 2.5.
Six variants are tested: also report whether combined t clears the Bonferroni level for 6 tests (≈ 2.64, one-sided
α 0.025/6). If several pass, take the one with the largest minimum history Δ over K.
