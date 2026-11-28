# SF60 H2: forecast revisions and provider disagreement (read-only, nothing deployed)

**Verdict: FAIL, no change.**

Data: `forecasts` holds 3 runs per provider per day. They are issued D−2 19:00 (l17), D−1 03:00 (l9) and D−1 11:00 (l1 = outlook). All three are gate-legal.
Ŝ **already contains** `<tech>_rev` = DA-blend(l1) − DA-blend(l9) (`bot/_v2_core.py` EXTRA_COLS). The rest of the "DA reflects older forecasts" hypothesis was therefore new to test.

## 1. Revision direction (feat.py → hist_stats.txt, 13188 h, 2023-07..2024-12)
Revision features correlate with the spread (wind_rev9 −0.14, net_rev17 −0.13), but **not with the Ŝ residual**.
Every variant has |corr(res)| ≤ 0.025 hourly and ≤ 0.044 daily: rev17 (l1−l17), rev9_17 (l9−l17), provider-mean revs, revision dispersion.
Ŝ already prices the revision, so no directional overlay was worth backtesting.
Live check impossible: live vintages need get_forecasts (API key, forbidden), and the VM is unreachable (ssh timeout).

## 2. Disagreement as uncertainty (shrink.py → shrink_out.txt)
dis_tot = Σ_tech std across 4 providers (l1) / installed (load: / mean level). hi = above the trailing 60-d 67th percentile (D−1 back).
History: |res| rises from 30 to 44 €/MWh from the low to the high tercile, and the slope of spread on Ŝ falls from 0.89 to 0.77 in hi.
Proxy: hourly q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q² (sf60_a4 live proxy). Hist Ŝ = rec_* (in-sample core); live Ŝ = VM log, 228 d.

| arm (hi-dis hours Ŝ×m) | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 |
|---|---|---|---|---|---|---|
| m 0.50 | +70 | 2.48 | +43 | −36 | −1.30 | −56 |
| m 0.75 | +20 | 1.86 | +9 | −17 | −1.49 | −23 |
| m 1.25 | −13 | −1.63 | −19 | +1 | +0.23 | −7 |

Live reverses the effect. High-disagreement hours have *better* skill live (corr 0.147, hit 56.2%, slope 0.50) than low-disagreement hours (0.109, 52.7%, 0.32).
Shrinking costs money live, and m0.5 only passes on history. This is the same pattern as a4: history passes, live fails.
Not run: bt.py gate engine. The proxy already fails live, so it would not change the verdict.
Panel parquet not committed (regenerable with feat.py).
