# Adversarial verification: A_adapt_M15 (runaway_da_curve, fbfc552)

Verdict: **REFUTED → KILL.** Script: `verify_A_adapt_M15.py`. Run it with `.venv/bin/python -I`.

## What reproduces
- `incr.py` reproduces exactly: +678 EUR/d, t 1.47, n 123, newest60 +496 (t 0.73), worst -12359, K=0.03 +663 (t 1.44).
- Lookahead: none found. f uses DA(D-1), which is known at the D gate. The sign uses unit PnL through D-2, with lag 2. Days are consecutive (299 one-day gaps), so `shift` matches the calendar.

## Failures
1. **The sample is wrong.** "The settled live net exists only from 2027-04-21" is false. `our_net` is NaN in the blocked hours (h0-5 night block, h10-13 buy block), which means flat. With `fillna(0)`, Σ our_net·spread equals the published PnL to 6e-11 on all 300 days. `min_count=24` silently dropped 177 days. What was kept: 8 scattered days before 05-26 plus everything after it, which is mostly the post-flip regime.
2. **Full r3 (n=279, K=0.0195):** +523 t 1.83. First half **+39 (t 0.11)**, second half +1005 (t 2.27). Newest 60: +496 (t 0.73). Months: Dec -1391, Jan -979, Mar -180, Sep -1095. Ex-top-5 sum +69.9k, worst -12.4k. At K=0.03: +502, t 1.75. The edge is one regime flip (May 2027) that a 30-day momentum sign tracks. It does not repeat inside r3.
3. **A hist test is possible, and it fails.** A DA-shape factor is not crowd-based, so labelling it "r3-only" is not justified. Standalone overlay, M15, own impact K, on e180_datrend hours:
   - hist 2023-24 (n 708): adaptive **-86 t -0.72**, static -182 t -1.52. Unit yearly t: 2023 -0.98, 2024 -1.07.
   - r2 (n 458): adaptive +58 t 0.33.
   - Tier A fails (t_hist < 2). Tier B fails (hist and live signs differ; z = (-0.72+1.83)/√2 = 0.78).
4. **The pre-registered control beats the candidate on the analyst's own sample.** Static C has t 1.93 vs A's 1.47. On the full sample, C is +48 t 0.17 (h1 t -2.41). The analyst's sample flattered the factor by dropping the pre-May days, where the factor lost.
5. **Overlap:** the mean intraday correlation of the overlay with the demeaned live hour shape is +0.15. The analyst found that shape14's correlation with the factor rose to +0.50 after May. So the overlay partly re-levers the existing shape14 tilt; it is not a new source.

Conclusion: there is no pre-game support, and the newest 60 days are insignificant. The r3 result is a single-regime momentum fit. KILL.
