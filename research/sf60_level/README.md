# SF60 level: trailing live-level correction of Ŝ on top of v2rs (read-only, nothing deployed)

## Pre-registration (written 23:30 UTC 28.11., before any result)
Candidate: Ŝ' = Ŝ_live + w·L(D), all 24 hours, where L(D) = clip(EWMA_hl of daily mean X over days ≤ D−2, ±30),
≥ 5 days needed (else L = 0). X = residual (realised spread − Ŝ_live, Ŝ_live = Ŝ after v2rb drift shift) or
raw realised spread. D−1 is not used (same leak-free rule as `_v2rb_core.shift`; gate = D−1 12:00 UTC).
Grid (12): src ∈ {resid, raw} × hl ∈ {3, 7, 14} d × w ∈ {0.5, 1}. No other variants.
Evaluation, 60 MW, paired per day vs the live config (Ŝ_live):
 (1) history 2023-07..2024-12 (550 d), base Ŝ = v2rs walk-forward store `research/hour_block/out/h_*.parquet` (variant base);
 (2) live 2025-01..09, Ŝ_live = logged Ŝ_v2r (VM runs/live/v2rb_shat.jsonl) + recomputed v2rb shift (K 0.5, hl 10, cap 15);
     spreads from dashboard `api/market/range?source=live`.
PnL proxy (both arms identical): q = sgn(Ŝ)·min(60, |Ŝ|/(2·0.0195)) (= full v2 q; history base fills are 96 % corr with it),
pnl = q·spread − K·q², K ∈ {0.0087, 0.02, 0.028} self-impact.
**Decision rule:** PASS for a config only if history paired t ≥ 2 at all three K AND live replay Δ ≥ 0 at all K AND
history Δ ex-top-5 days > 0. Multiple-testing: 12 configs, so a lone t≈2 is weak; report it as such.
If none passes → no change. Nothing tuned on Aug only.

## Result (`level.py` → `out.txt`, `results.csv`; 23:40 UTC)
**Verdict: FAIL, no change.** No config meets the rule. History Δ is negative for all 12 configs at every K
(resid: −31..−556k, t −0.24..−1.15; raw: −498..−1443k, t −1.8..−3.3). Live 2025-01..09 (235 d) is ≈ 0 or negative.
Only the 60 MW window from 07-31 (≈ 55 d, picked after the loss) is positive: best resid hl3 w1 +281k (t 2.16),
and its ex-top-5 is just +33k. Pre-07-31 live the same config gives −217k.

Δ vs live config, 60 MW, K 0.02 (k EUR, paired daily t, ex-top-5):
| config | hist 550 d | live all 235 d | live 07-31+ | live pre-07-31 |
|---|---|---|---|---|
| resid hl3 w0.5 | −122 (−0.41) | −179 (−0.77) | +124 (1.71), ex5 −8 | −280 |
| resid hl3 w1 | −546 (−1.13) | +46 (0.12) | +281 (2.16), ex5 +33 | −217 |
| resid hl7 w0.5 | −54 (−0.28) | −127 (−0.68) | +39 (0.69) | −157 |
| resid hl14 w0.5 | −35 (−0.26) | −82 (−0.62) | +7 (0.13) | −91 |
| raw hl7 w1 | −1336 (−3.29) | −1 (0.00) | +121 (0.95) | −52 |
| raw hl14 w0.5 | −505 (−2.19) | +11 (0.05) | +99 (0.95) | +37 |
K dependence is negligible (≤ 1 %). Every row for every K is in `out.txt`.

Reading: the v2rb drift shift (k 0.5, hl 10) already captures the persistent part of the level. Adding a faster
trailing level just chases the day-to-day level noise, which mean-reverts on history (raw-spread level is strongly
harmful, t −3.3). The Aug-2025 regime is the one window where chasing helped, and it does not survive ex-top-5 or
the earlier live months.

Caveats: this uses an analytic proxy (full v2 q, q·spread − K·q²), not the `_v2_backtest` engine. Live spreads
include our own impact. I ran out of time for the engine run. The sign result is uniform across 12 configs and 3 K,
so the engine would not flip a −1M history Δ.
