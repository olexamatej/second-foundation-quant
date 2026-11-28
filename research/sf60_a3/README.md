# sf60_a3: DA level/shape, D̂ and DA-curve slope as spread predictors — KILL

Run 2026-11-28 ~23:45–00:10 UTC. Read-only. Inputs: history = `runs/research/sizing/rec_*.parquet` (Ŝ, D̂+shift, 550 d
2023-07..2024-12) + history prices/curves. Live = dashboard `market/range` (no key, 2025-01..10, 220 days with realised)
+ VM copies of `v2rb_shat.jsonl` / `v2rd_dhat.jsonl` (in /tmp/a3, not committed). Scripts: `analyze.py` (correlations, curve
impact, filters → `out.txt`), `tilt.py` / `tilt2.py` (Ŝ- and MW-space D̂-shape tilts), partial regression → `partial_out.txt`.
All evaluations here use a proxy: pos = clip(Ŝ/2K, ±60), PnL = pos·spread, no impact and no ladder. Nothing was close
enough to justify the full clear_book run.

## Findings
1. **DA level/shape (actual DA, not gate-legal) does not predict the spread on history**: within-day corr +0.01 (t 0.9).
   2025 H1 +0.06, Jul–Oct −0.055 (t −1.5). The only strong relation is the DA surprise `DA − D̂` (corr −0.15..−0.18, t −12
   on history; −0.12 in live H1, ≈0 in Jul–Oct). That is mechanical (spread = realised − DA) and not known at the gate.
2. **D̂ shape (gate-legal)**: raw within-day corr with the spread is +0.08 on history (t 4.9) and +0.11 in live H1, but
   **controlling for Ŝ it is zero on history** (β −0.010, day-cluster t −0.45; 2024 alone t 0.16). Ŝ already contains it.
   Live Jul–Oct β|Ŝ = −0.127 (t −2.4, **live only**): high-D̂ hours have a lower spread. This is the known midday sign flip
   (low-D̂ solar hours with a positive spread), so it is not a new signal.
3. **Curve slope / impact** (price move from adding 60 MW at market, computed from that hour's DA curves, so not
   gate-legal): corr with |spread| is +0.075 and with the sign it is ≈0 (t −1.7 / +0.35). It carries no usable sign or size information.
4. **D̂ price gates** (buy only when D̂ < X, sell only when D̂ > Y, X/Y ∈ 60..120, or relative to the day mean ±0..20):
   **every variant loses on history**, by −1.4M to −5.4M (t −4.5 to −10.8). Best live-2025 variant: "buy only D̂<100", +128k
   (t 0.69, ex-top5 −123k). Jul–Oct "sell only D̂>60" gives +263k (t 1.2), but it is −1.39M on history.
5. **D̂-shape tilts**: Ŝ' = Ŝ + κ·dh_dev gives Δ ≤ +15k on history (t 0.17) and turns negative at κ ≥ 0.1. A MW tilt in
   either direction is a disguised size cut: −0.6..−4.6M on history (t −6) and −0.2..−1.4M live (`tilt*_out.txt`).

## Verdict: FAIL. No candidate module.
The DA price, D̂ and curve slope add nothing beyond Ŝ on history. The 2025 Jul–Oct live-only effect is the midday flip
that is already known.
