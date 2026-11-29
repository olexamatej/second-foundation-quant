# SF60 refit2: retrain the FULL live model with live 2025 rows (research only, nothing deployed)

**Verdict: FAIL, no change.** No arm reaches paired daily t ≥ 2 against the logged live Ŝ. Ex-top-5 is about 0 or negative. Jul+ hourly sign hit moves only from 0.481 to 0.49–0.50.

## Data (GET-only)
- `fetch_feeds.py`: for each live day D it makes the same reads the bot does at gate (bot/run.fetch_feeds): forecasts [D, D+1) and outage notices [D−1, D+1). 245 days take about 2 min with 3 threads and 429 backoff. Output goes to /tmp/sfrefit2.
- Round data (outlook, market, realised fundamentals) comes from the /tmp/sfrefit cache (research/sf60_refit/fetch.py).
- `livedata.py` rebuilds each day's gate brief (`products`, `outlook`, `_forecasts`, `_notices`).
- Commodity quotes are not needed. The live v2 model reads `gas/coal/co2` only if those columns are joined, and they never are. The extras are solar/wind/load_rev and returning_outage_mw only.

## Sanity (`sanity.py`)
The frozen live model was run through the bot's own `strategy_v2r.predict` on the rebuilt briefs, with spreads masked to before the gate. Against the logged /tmp/sfvm/v2rb_shat.jsonl it gives **corr 1.0000, max |Δ| 6e-13, 171 days / 4104 h**. The rebuilt rows match exactly.

## Walk-forward (`walk.py STEP W`)
- Live training rows: `strategy_v2.day_frame` on each rebuilt brief, plus released outcomes, for 2025-01-01..09-01 (5856 rows, no NaN extras).
- These rows are appended to `core.history_frame()`. `training_arrays` is truncated to delivery < cutoff (block start D−1 12:00), and live rows are repeated W times.
- `v2r.predict` then fits exactly as it does live (cutoff = t_end), using v2 with extras, then the v2r γ overlay.
- STEP is the refit cadence in days. STEP 0 is the frozen control, and it reproduces the logged Ŝ (corr 1.0000).
- Fit time per new cutoff is 0.1–1.3 s on the 23k rows.

## Result (`eval.py` → out.txt)
- Proxy, same as sf60_refit/vs_live.py: q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02q².
- Δ = arm − live, over 171 logged days (2025-03-15..09-01). Live proxy total is 1481k (raw).
- raw = Ŝ_v2r. shift = each arm plus the v2rb drift shift computed on its own Ŝ.

| mode | arm | Δ k€ | t | ex-top-5 | Jan–Jun (t) | Jul+ (t) | Jul+ hit arm / live |
|---|---|---|---|---|---|---|---|
| raw | 14 d, w1 | +171 | 1.35 | −22 | +35 (0.45) | +137 (1.36) | 0.490 / 0.481 |
| raw | 14 d, w2 | +273 | 1.30 | −28 | −17 (−0.13) | +290 (1.80) | 0.499 / 0.481 |
| raw | daily, w1 | +233 | 1.53 | +4 | +68 (0.75) | +165 (1.35) | 0.492 / 0.481 |
| raw | daily, w2 | +354 | 1.53 | +35 | +53 (0.36) | +301 (1.68) | 0.491 / 0.481 |
| shift | 14 d, w1 | +160 | 1.28 | −31 | +34 (0.47) | +126 (1.23) | 0.497 / 0.481 |
| shift | 14 d, w2 | +259 | 1.26 | −59 | +45 (0.36) | +215 (1.30) | 0.501 / 0.481 |
| shift | daily, w1 | +141 | 0.94 | −84 | +7 (0.09) | +134 (1.06) | 0.491 / 0.481 |
| shift | daily, w2 | +279 | 1.24 | −54 | +25 (0.19) | +254 (1.41) | 0.497 / 0.481 |

The full-model refit is directionally better than the reduced sf60_refit, which had t −0.05 vs live. Jan–Jun is no longer worse. But the gain is carried by a few days (ex-top-5 ≈ 0), and t stays below 2 in every arm. The coin-flip Jul+ hit rate is not fixed by retraining. The engine re-clear was skipped (scope cut).
Rerun: fetch_feeds.py 2025-01-01 2025-09-03; sanity.py; walk.py {0 1, 14 1, 14 2, 1 1, 1 2}; eval.py.
