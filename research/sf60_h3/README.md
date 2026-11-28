# SF60 H3: day-level direction model (read-only, nothing deployed)

**Verdict: FAIL, no change.** No arm reaches history t ≥ 2. Live ex-top-5 is negative for every arm.

Idea: the leaders win on days when the whole day moves one way, so we model the daily mean residual
(res = mean spread − mean Ŝ) from day-level, gate-legal features and set Ŝ' = Ŝ + β·pred.
This equals Ŝ's hourly shape (demeaned) plus a new day level. β is the OOF slope, clipped to [0, 1].
- `feat.py`: wind/solar/load/thermal_announced/net-load day means, their change vs D−1, wind dispersion, and Sat/Sun/Mon flags.
  History only: gas/CO2/coal front quote level and change (trade ≤ D−2), and thermal_notices MW overlapping D, published ≤ gate.
  Live rd_*.json has no commodity_quotes or thermal_notices, so the ridge_all arm is history-only.
- `model.py`: ridge with blocked monthly OOF on history (549 d). Live = fit on all of history, predicted on 2025 (228 d).
- `bt_h3.py`: leaders60 gate engine at 60 MW (base 7.89M). `live_proxy.py`: sf60_a4 proxy on the logged live Ŝ.

Univariate corr with res: almost everything is |r| < 0.07. The only stable feature is **d_wind** (forecast wind ↑ vs D−1 → realised above DA beyond Ŝ),
at +0.115 on history and +0.117 live. d_net is −0.10 on history and −0.02 live.

Daily sign-hit (mean Ŝ' vs mean spread):
| arm | hist OOF | live all | live Jul–Oct | live Jul–Oct, top-half abs(S) days |
|---|---|---|---|---|
| base Ŝ | 0.599 | 0.561 | 0.500 | 0.441 |
| ridge_live λ1 | 0.601 | 0.566 | 0.508 | 0.458 |
| dwind (β0.9) | 0.588 | 0.592 | 0.534 | 0.475 |
| dwind+dnet λ1 | 0.603 | 0.583 | 0.508 | 0.458 |
| ridge_all (hist only) | 0.599 | – | – | – |

PnL (paired daily Δ vs base):
| arm | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 | live Jul+ Δ |
|---|---|---|---|---|---|---|---|
| dwind ×1 | +283 | 1.51 | +111 | +10 | 0.08 | −123 | +37 |
| dwind ×2 | +368 | 1.08 | +51 | +145 | 0.59 | −175 | +136 |
| dwind+dnet ×1 | +293 | 1.91 | +151 | −41 | −0.44 | −145 | −45 |
| dwind+dnet ×2 | +356 | 1.28 | +116 | −44 | −0.22 | −271 | −47 |
| ridge_live ×1 | +106 | 1.15 | +17 | −69 | −0.85 | −159 | −80 |
| ridge_live ×2 | +160 | 0.89 | +5 | −107 | −0.62 | −326 | −90 |

Why it fails: day-level fundamentals hold almost no information about the day level beyond what v2 already uses.
The day-level miss is not where these features can see. d_wind lifts live Jul–Oct sign-hit 0.50 → 0.53, but
that is 4 days out of 118, and the PnL comes from a few big days (ex5 < 0).
Caveat: history Ŝ is in-sample for v2. The live proxy is not the gate engine.
Outputs: hist_stats.txt, live_stats.txt, bt.log. Panels, shifts.json and out/ are not committed (regenerable).
