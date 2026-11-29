# s_clearsky: physical clear-sky index k = da_view/clear-sky (research only, nothing deployed)
Scripts: `cs.py` (geometry, ceiling, pre-registered H1–H3; the docstring was written before any results), `score.py proxy|reclear`. Outputs: `out_proxy.txt`, `out_reclear.txt`.
- Ceiling: NOAA sun geometry from bot/solar_geometry.py (pure functions only). The site is fitted on daily first/last active hours before 2026-05-01 (lat 50.5, lon −2.6, horizon −2.2°). cs = A(D)·mean(sun^1.4), where A(D) is the 98th percentile of realised/sun^1.4 over D−62..D−2 (lag ≥ 2).
- Screen (summer, err in GW, spread in €): k 0.2–0.4 gives err −0.55/−0.23 with spread +2.4/+8.0 (S26/S27); k 0.7–0.9 gives err +0.40/+0.25 with spread −4.6/−4.8. Both bins are consistent across the two summers. The k ≥ 0.9 bin is thin (65/25 h) and its spread flips (R2 −19, R3 +29).
- Increments: dq = −G·E[err|cell], walk-forward over days ≤ D−2, shrink n/(n+100), G = 40·cap/180.

| cfg | method | ALL | R2 | R3 | S26 | S27 | N60 | ex5 | worst | z_comb | placebo rank | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 KBIN (k×elev) | re-clear | −121 t−0.72 | −29 | −263 | −109 | +250 t0.41 | −748 | −277 | −63.0k | −0.75 | 19/20 | KILL |
| H2 DISP (disp/cs × k) | re-clear | −308 t−2.55 | −53 | −704 t−2.46 | −221 | −496 | −1887 | −400 | −24.2k | −2.26 | 20/20 | KILL |
| H3 SHOU (shoulders) | re-clear | −45 t−2.07 | −6 | −107 | −19 | +8 | −222 | −60 | −4.8k | −1.84 | 19/20 | KILL |
| H1 | proxy K .0195 | −93 | −30 | −157 | −99 | +244 | +221 | −239 | −63.1k | −0.62 | | |
| H2 | proxy | −272 t−2.20 | −61 | −482 t−2.08 | −220 | −521 | +561 | −358 | −24.2k | −1.99 | | |
| H3 | proxy | −36 | −6 | −66 | −19 | +1 | +38 | −50 | −4.8k | −1.53 | | |

The K 0.03 proxy is within 3 % of K 0.0195. Mar 2028 (proxy only, n = 16): H1 +322, H2 +714, H3 −5, which is noise. The re-clear covers 2026-05-06..2027-12-19.

Conclusion: following the k-conditional error loses money. The geometric k reproduces the t_solar_hunt envelope result: the error is predictable, but DA already prices it, and a long leg on mid-high k days pays the bias back in the price. H2 is significantly negative (z −2.3, placebo rank 20/20). Its flip (fade the dispersion-cell error) is a new hypothesis and is not claimed here: the sign would be picked in-sample, and the expected value is only about +300/d.
