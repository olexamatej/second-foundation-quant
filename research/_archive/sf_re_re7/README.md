# sf_re_re7: current period (2025-10-30 to 2026-01-07) compared with Aug–Oct

Data: the full 24 h market from `GET api/game/data` (read-only, 2025-06-01..2026-01-07; cache in /tmp/re7, not committed), our order rows (`runs/live/pnl.jsonl` plus the VM copy, aggregated per hour) and our Ŝ (`v2rb_shat.jsonl`, local and VM copies).
Periods: **A** = 07-31..10-29 (91 d, our PnL on all 91 days). **B** = 10-30..latest full day (69 d). Our PnL in B covers 58 d: we have no local log for 10-30..11-08.
Scripts: `analyze.py` (market and strategies), `ours.py` (our breakdowns), `bt_re7.py` (history, 550 d, leaders60 engine: re-clear plus self-impact; base reproduces 7.89M), `live_proxy.py` (live 2025 paired proxy, pos = sign·min(60, |Ŝ|/2K); the proxy correlates 0.85 with actual daily PnL). The full outputs are in `*.out`.

## 1. Market regime
| €/MWh mean spread (t over days) | 00-05 | 06-10 | 11-16 | 17-19 | 20-23 | DA | sd |
|---|---|---|---|---|---|---|---|
| A Aug–Oct | 2.0 (0.6) | 8.1 (1.7) | 7.2 (1.1) | 3.1 (0.6) | 2.4 (0.5) | 83.8 | 54.5 |
| B Nov–Jan | 3.1 (0.7) | 7.7 (1.6) | 7.3 (1.5) | **10.3 (1.8)** | **6.6 (1.3)** | 77.8 | 46.8 |
| history 2023-07..24 (Ŝ / s) | −6.7 / −2.7 | 3.6 / 5.8 | 0.8 / 1.6 | −1.9 / −0.5 | −7.8 / −5.3 | | |

- **What changed in B:** the spread is now long in every block. The evening (17–23) is as long as midday or longer. The "midday long, evening short" hour shape that Ŝ and hourly_bias encode is gone. DA is lower and volatility is down about 14%.
- **Day-level persistence is gone in live.** Autocorrelation of the daily mean spread is 0.34 at lag 1 in history, but about 0 at lags 1–7 in both A and B. corr(D−1 00–10 mean, D mean) is +0.02 in A and −0.07 in B. This is why level, lag-1 and trailing corrections keep failing live. The week-long all-long or all-short runs (e.g. 11-24..12-07 long, 12-08..12-21 short) are not predictable at lag 1.

## 2. Benchmarks (k€/day, t)
| | full_buy | hourly_bias | lag-1 morning sign | lag-1 × hourly_bias | ours | oracle |
|---|---|---|---|---|---|---|
| A (91 d) | +6.89 (1.31) | +4.46 (1.30) | +5.69 (1.07) | +3.10 (0.89) | −0.41 (−0.12) | 59.6 |
| B (69 d; ours 58 d) | +9.48 (1.82) | +3.35 (1.31) | **−6.21 (−1.18)** | −4.66 (−1.85) | +4.25 (1.08) | 54.4 |

The leaderboard snapshots (`runs/live/leaderboard.jsonl`) cover 11-08 to 12-29 (51 d). Over that window gex gained +454k (8.9k/d), aLLMonds +271k (5.3k/d) and us +269k (5.3k/d). In the last 4 days (12-25..29) we gained +56k against +81..121k for the top 5.

## 3. Our PnL in B (58 d)
- **By side:** long hours 800, +326k, hit 0.55. Short hours 414, −80k, hit 0.47. All of our edge in B comes from long positions; short bets lose.
- **By block (k€/day):** 00-05 −1.31, 06-10 +1.92, 11-16 +1.60, 17-19 +1.47, 20-23 +0.14.
- **Ŝ bias in B, mean Ŝ vs realised s by block:** 06-10 14.9 vs 6.9, 11-16 12.6 vs 7.3, 17-19 3.2 vs 9.3, 20-23 −2.9 vs 4.7. Ŝ is too steep: midday is overstated by about 6–8 and the evening understated by about 6–8.
- **Hit rate vs |Ŝ| (B):** <6: 0.55–0.56, 6–10: 0.52, 10–25: 0.46–0.47, 25+: 0.58. Only the extremes have skill. A shows the same pattern (3–10: 0.38–0.42, 25+: 0.57).
- **Weekday (B, n≈8 each, noise-level):** Mon +16.5k/d and Tue +12.7k/d; Wed/Thu/Sat negative. A had Sun −25k/d. The pattern is not stable, so no rule.
- **Days that drive the result:** total +247k; without the top 5 days −75k; without the bottom 5 days +479k. Worst days: 11-20 −69k and 11-18 −52k (we were long 56–60 MW on a −38..−48 day); 11-10/11-21 −33k (short on a long day). Best days: 12-01 +82k, 11-25 +73k, 11-30 +66k (long on trend days).
- **Beta to full_buy:** 0.12 in A, 0.35 in B (mean position +16.6 MW). We now lean long like the leaders did (+0.26..+0.40), but because Ŝ is long midday, not because we adapt.

## 4. Candidates (gate-legal; only Ŝ changes; paired against base)
| variant | history Δ (550 d) | t | ex-top-5 | H2-23 / 2024 | live all 2025 proxy Δ (t) | live B proxy Δ (t) | B ex-top-5 |
|---|---|---|---|---|---|---|---|
| **tilt3** Ŝ+3 | +350k | 1.87 | +228k | +186k / +164k | +49k (0.37) | +54k (0.87) | −30k |
| **tilt2** Ŝ+2 | +233k | 1.80 | +149k | +109k / +124k | +23k (0.26) | +40k (0.99) | −16k |
| **ev3** Ŝ+3 in 17–23 | +69k | 0.82 | +4k | +42k / +27k | +91k (1.52) | +42k (1.47) | −5k |
| c2e3 (tilt2 + ev3) | +229k | 1.19 | +112k | +155k / +74k | +76k (0.58) | +52k (0.83) | −28k |
| tilt4 | +403k | 1.66 | +243k | +250k / +153k | (A+B +108k; Jun–Jul −35k) | +52k | |
| rb14_0.5 (residual drift per hour) | +224k | 0.62 | −154k | −263k / +487k | −25k | +34k | |
| shp0.75 (flatten intraday shape) | +24k | 0.19 | −92k | | −127k (−1.33) | −64k | |

Ranking (none meets the PASS bar of history t ≥ 2):
1. **tilt3 (+3 €/MWh long bias on Ŝ).** Positive in both history halves and in all live periods except Jun–Jul (−40k). It is positive without the top 5 days on history, but not in live B. History residual s−Ŝ is about +2 in every block, and live residual is also positive. Closest to PASS (t 1.87). Fails PASS only on t.
2. **ev3 (+3 in 17–23).** It targets the regime change in B directly: the evening is now long. It is the best live candidate (+91k, t 1.52, positive in Jun–Jul, A and B), but history is weak (t 0.82, ex-top-5 +4k). **The evidence is mostly live.**
3. **c2e3 (tilt2 + ev3).** Balanced between the two: history +229k (t 1.19), live +76k. Monitoring candidate only.
Rejected: shape flattening (worse everywhere); per-hour residual drift (unstable, A −148k); lag-1 morning sign (B −6.2k/d).

## 5. Takeaways
- Nov–Jan is a new regime compared with Aug–Oct: the market is long all day and the evening premium flipped from short to long. Our Ŝ still carries the history shape, which shorts or under-buys the evening (−2.9 vs +4.7 realised at 20–23).
- No gate-legal day-level direction signal exists live (lag-1 autocorrelation is about 0). The leaders' B advantage likely comes from a steady long bias at full size, not from timing. full_buy alone made 9.5k/d in B against our 4.25k.
- Our mid-|Ŝ| bets (10–25) have no skill (hit 0.46–0.47). This was not acted on: size changes failed in earlier work.
