# sf180_search — the book for the 180 MW phase (2026-11-29, ~00:40 UTC)

> **UPDATE 00:50 UTC:** `live` below means 00–05 off. The book was full between 00:21 and 00:48 UTC; since 00:48
> the 00–05 drop is live again on the lead's decision (plain drop, at any cap). See the update at the top of
> `REPORT.md`.

Question: what should the 180 MW book look like, given that the 60 MW crowd (other teams on the same signal)
flips the realised spread? Should the 00–05 UTC drop (1051662) stay at 180 MW or widen to other hours, should
hours be halved instead of dropped, and does a crowd-aware cap beat full size?

## Pre-registration (written before any candidate result was seen)
Data: `research/live_impact/out/crowd_table.pkl` (built by `research/scripts/live_impact/crowd_table.py`). It has
60 MW days with S and Ŝ, 2025-07-31..2025-12-21 (138 full days), `own` from round data, and `others` = team net flow
from the released curves minus our own fill.

Proxy (same as `night_block.py` in 1051662): the bot size is q = clip(Ŝ/(2·0.0195), ±cap), and PnL = q·(S_w − K·q),
where S_w = S + K·own − K_c·(w − 1)·others. K is our own self-impact, in {0.0087, 0.0195, 0.028}. K_c = 0.0205 is
the crowd impact per MW of net flow (`research/live_impact/RESULTS.md`, K_real phase60). w is the crowd multiplier
at 180 MW: ×1 means it does not scale (downside), and ×2 and ×3 build in the hypothesis. At 60 MW, w = 1.

Walk-forward: candidates are selected on the earlier half of the days (A = first 69 days, 07-31..10-07) by the
mean paired Δ against the full book at 60 MW and K 0.028 (the only real data). They are reported on the later
half (B = 69 days, 10-08..12-21) at 60 MW and as a 180 MW projection.

Families:
1. **Fixed windows**: hours [a..b] UTC, wrapping past midnight, a ∈ 18..23 ∪ 0..2 and b ∈ 2..8. They get a size
   factor f ∈ {0, 0.25, 0.5}. 00–05 at f = 0 is the live rule (`live`).
2. **Per-hour greedy**: drop every hour whose train-half mean proxy PnL < 0.
3. **Adaptive hour drop (causal)**: on day D, drop hour h if its proxy PnL over the trailing N days (days ≤ D−2)
   is < 0, N ∈ {14, 28, 42}. Optionally combine it with the live 00–05 drop.
4. **Crowd-aware cap**: a gate-legal crowd forecast F̂ = a·Ŝ + b, fitted on the train half and scaled by w.
   It caps |q| at c·cap in hours where |F̂|·w > T, with T a train quantile of |F̂| and c ∈ {0, 0.5}.
   A second variant is a size cap: |q| ≤ Qmax, Qmax ∈ {60, 90, 120} at 180 MW.

Decision rule (result → action):
- **RECOMMEND for 03:00** only if all of these hold: test-half Δ vs `live` > 0 at all three K at 60 MW; all-days
  paired t vs `live` ≥ 2.0; drop-top-5 > 0; 180 MW Δ vs `live` > 0 in the ×2 and ×3 worlds. Report the ×1 downside.
- Otherwise **keep `live` (00–05 off) at 180 MW**. Report the best candidates as HOLD with their t.
- History is not a valid check here: it has no crowd (see `research/sf60_diag/hours/README.md`). The
  extrapolation from the 60 MW proxy to 180 MW is the weakest link and is stated as such.
