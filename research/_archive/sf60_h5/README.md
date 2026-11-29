# SF60 H5: time-varying coefficients on Ŝ (RLS with forgetting factor). Read-only; nothing was deployed.

**Verdict: FAIL, no change.** No arm reaches paired t ≥ 2 on history with a meaningful size. No arm improves live hourly corr or sign-hit. Every live ex-top-5 result is negative. The bt.py gate engine was **not** run, because nothing survived the proxy screen.

## Method
- Panel (`panel.py`): hourly Ŝ and spread. History rows use rec_* Ŝ (2023-07..2024-12, 550 d). Live rows use the VM's logged Ŝ (/tmp/sfa4_shat.jsonl) and /tmp/sfrefit spreads (2025-01-01..10-26, 228 d). Fundamentals: wind/inst, solar/inst and load z, each a mean over forecasters from the outlook.
- Model (`tvc.py`): the residual r = spread − Ŝ is regressed on x by an exponentially forgotten ridge (RLS with forgetting factor λ = 0.5^(1/hl) per day; the ridge α pulls δ toward 0, i.e. toward base Ŝ). x has 5 hour-block intercepts (00–05, 06–07, 08–14, 15–19, 20–23), 5 Ŝ×block slopes (the drift in the Ŝ loading), and wind, solar and load. Ŝ' = Ŝ + clip(δ_D·x, ±40).
- Gate-legal: δ for day D uses only hours with delivery_start ≤ D−1 10:00 UTC. The state runs continuously from history into live, and no live information is used before its gate.
- Grid: hl ∈ {5, 10, 20, 30, 45, 60} d × α ∈ {10, 50, 200, 1000}. `subsets.py` reruns the grid with intercepts only, slopes only, fundamentals only, and intercepts + slopes.
- PnL proxy (sf60_refit/a4): q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02q². Δ is daily and paired against base Ŝ.

## Results (full table: grid.csv, subsets.csv)
Base forecast quality: hist hourly corr 0.293, hourly sign-hit 59.4%, daily corr 0.359, daily sign-hit 60.0%. Live: 0.123 / 53.8% / 0.171 / 56.1%.

| arm (best by history) | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 | live hourly corr |
|---|---|---|---|---|---|---|---|
| full x, hl30 α200 | +177 | 0.61 | −206 | +40 | 0.18 | −269 | 0.124 |
| full x, hl5 α10 (fast) | −662 | −1.09 | −1186 | −342 | −0.73 | −842 | 0.087 |
| intercepts, hl45 α50 | +376 | 1.18 | −1 | +11 | 0.06 | −241 | 0.12 |
| intercepts, hl5 α1000 | +63 | 1.48 | +1 | +16 | 0.52 | −36 | 0.12 |
| icpt+slope, hl5 α1000 | +62 | 1.46 | +1 | +16 | 0.50 | −37 | 0.12 |
| slopes only, hl60 α1000 | +6 | 2.18 | +3 | −5 | −1.13 | −9 | 0.12 |
| fundamentals, hl45 α1000 | −11 | −0.12 | −127 | +69 | 0.92 | −40 | 0.12 |

## Why it fails
- With low α the coefficients chase noise. Faster forgetting and weaker shrinkage are strictly worse in both samples, and hourly corr falls (live 0.123 → 0.087).
- The only history t ≥ 2 arm (Ŝ slopes, hl60, α1000) is worth +6k, and live it flips to t −1.1. The 08–14 regime flips (Jul–Sep vs Oct) last about as long as the half-lives the filter needs to learn them. By the time δ has adapted, the regime has turned, which matches sf60_level and sf60_refit.
- Caveat: history Ŝ is in-sample for the v2 core, so history residuals are smaller and less structured than live ones.
