# SF60 refit: retrain the v2r stack with live 2025 rows appended (read-only, nothing deployed)

**Verdict: FAIL, no change.** No variant reaches paired t ≥ 2. Ex-top-5 is ≤ 0 for both weights, and Jan–Jun is negative.

Data: `fetch.py` makes GET-only `get_round_data` calls (outlook, market, realised fundamentals) for 2025-01-01..10-03 and writes to /tmp/sfrefit. This is enough for a **full** refit of the imbalance ridges, c, the final ridge and the γ overlay. It covers no-extras only, because the live forecast/notice feeds are not in the cache.
Method (`refit.py`): walk-forward per live day D. Training rows have delivery < D−1 12:00 (gate-legal). Live rows are weighted w by repetition. Base is the same pipeline trained on history only. Both arms get the v2rb drift shift (K 0.5, hl 10, cap 15), computed on their own Ŝ.
PnL uses the sf60_level proxy: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02·q².
Base (no extras) vs logged live Ŝ_v2r: corr 0.83.

| arm | span | Δ k€ | t | ex-top-5 |
|---|---|---|---|---|
| w1 | all 276 d | +257 | 1.23 | −27 |
| w1 | Jan–Jun | −20 | −0.18 | −147 |
| w1 | Jul–Oct | +277 | 1.57 | +4 |
| w3 | all | +133 | 0.41 | −256 |
| w3 | Jan–Jun | −80 | −0.39 | −299 |
| w3 | Jul–Oct | +213 | 0.84 | −144 |

The gain sits in Aug (+159k, w1), which is the same regime-chasing pattern seen in sf60_level. A higher live weight is worse.
Caveats: this is a proxy, not the engine; arms are no-extras, unlike live; history cannot test this.
