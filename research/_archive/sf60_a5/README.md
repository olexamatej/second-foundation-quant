# sf60_a5: position shape, not direction (leader-style whole-day full-size books on our Ŝ)

Question: the leaders trade whole days at full size in one direction with market orders (aLLMonds: 60 MW × 24 h, buy
@cap, sell limit ≈ DA−8). Does that shape help when we keep our Ŝ unchanged?

## Run
- `shape.py`: history, 550 d (2023-07..2024-12), recorded Ŝ (runs/research/sizing/rec_*), 60 MW/10, gate-engine
  settlement (bot._v2_backtest.clear_book on the zero-team DA curves + realised −K·net). Baseline A = live v2rs
  (sf60_fills books.A), 7.89M at K 0.0195, which matches the known config.
- `live_sign.py`: live 2025-02-08..10-25 (226 v2rs days, live Ŝ from runs/live/v2rb_shat.jsonl, spreads from
  pnl.jsonl, read-only copies). It uses 1 MW flat with no impact, and the spreads already contain our own impact, so
  it is a **live-only shape/sign check, not a PnL re-clear**. Live curves end 09-03, so there was no full Jan–Oct re-clear.

## History, paired daily Δ(X − A), 550 d, 60 MW/10 (k€ total, t, ex-top-5 k€)
| cand | K 0.0087 | K 0.0195 | K 0.028 |
|---|---|---|---|
| (a) DAY sign(ΣŜ), 60 MW market every hour | −2136 (−2.98), −2602 | −2262 (−3.15), −2726 | −2361 (−3.29), −2824 |
| (a+c) DAYLIM, buy mkt / sell DA−8 | −1944 (−3.30) | −1976 (−3.35), −2326 | −2001 (−3.40) |
| (b) DB6: own sign if \|Ŝ\|≥6 else day sign, full mkt | −359 (−0.88) | −485 (−1.19), −825 | −584 (−1.44) |
| (b) DB13 | −1172 (−1.96) | −1298 (−2.17), −1719 | −1397 (−2.34) |
| control OWN: own sign, full 60 MW mkt | −334 (−1.90) | −460 (−2.62), −594 | −559 (−3.18) |
| (c) LIM: A's side/q, buy mkt / sell DA−8 | −563 (−2.66) | −571 (−2.70), −695 | −577 (−2.74) |
| (d) TOP4/8/12: full mkt in top-k \|Ŝ\| hours only | −5688 / −3782 / −2299 (t −9.5..−6.8) | −5387 / −3566 / −2168 | −5150 / −3396 / −2066 |
| (d) TOPA4/8: top-k full mkt, other hours A | +1 (0.04) / −15 (−0.29) | −4 (−0.15) / −30 (−0.58) | −9 / −42 |

## Live 2025 shape check (1 MW flat, no impact, € Δ vs own hourly sign, t, ex-top-5)
| cand | all 226 d | Jan–Jun 109 d | Jul–Oct 117 d |
|---|---|---|---|
| own sign (level) | +28.3k | +29.4k | −1.1k |
| day sign | −8.6k (−1.15), −14.4k | −3.9k (−0.79) | −4.7k (−0.84) |
| db6 / db13 | −4.4k (−0.92) / −6.5k (−0.97) | ≈ −0.8k / −2.2k | −3.6k / −4.3k |
| top8 ×3 (same MWh) | +20.6k (2.42), +13.3k | +18.3k (2.98) | +2.3k (0.39), ex5 −3.3k |

## Verdict: **FAIL on every candidate. Keep the live book.**
- **Day-level sign (a, b) loses on both history and live.** Collapsing 24 hourly signs into one throws away the
  intraday sign structure that Ŝ does carry (history t −3.2; live negative in both halves). The leaders' whole-day
  shape works because of their direction signal, not because of the shape.
- **Market orders / full size (OWN, LIM, DAYLIM) lose to the ladder** at t −2.6..−3.4. The q = |Ŝ|/2K sizing and the
  limit prices both add value. The DA−8 sell limit is worse than our sell ladder.
- **Concentration (d)**: going full size in only the top-k hours, with the rest flat, is catastrophic on history (t −9).
  A already trades near the cap in high-|Ŝ| hours, so top-k + A for the rest equals A (t ≈ 0). The live no-impact check
  shows a larger per-MWh edge in high-|Ŝ| hours, but it comes from Jan–Jun (t 3.0). Jul–Oct it is ≈ 0 with ex-top-5 < 0,
  and the cap means we could not scale those hours anyway. This is live-only evidence and does not pass.
