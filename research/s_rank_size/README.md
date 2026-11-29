# s_rank_size: does more size raise P(finish ahead of EQF)? (research only, nothing deployed)

PREREG.md was written before the results. `reclear_size.py` does the exact curve re-clear (rhat_mm_verify harness; OWN self-check 99.76 %, 13,992 h,
2026-04-01..2027-12-19). `score.py` scores it. `rank.py` runs the 2028 linear proxy (K 0.0195), the guard placebo and the 150-day block bootstrap.

## Re-clear Δ vs OWN, €/d, k 0.02 (k 0.028 within ±25 %, same signs)
| cfg | S26 60 MW (t, ex5) | S27 180 MW (t, ex5) | all 180 MW days n351 (t) | z(S26,S27) | daily sd S27 base→cfg | Tier B |
|---|---|---|---|---|---|---|
| G125 global ×1.25 | +26 (0.25, −102) | +376 (0.76, −179) | +101 (0.30) | 0.72 | 51.7k → 56.1k (+8.6 %) | FAIL |
| G150 global ×1.5 | +72 (0.36, −181) | +633 (0.68, −392) | +163 (0.26) | 0.73 | 51.7k → 60.2k (+16.6 %) | FAIL |
| GUARD on (live) | −297 (−1.79) info only, 60 MW | +307 (0.71, −359) | +250 (1.18) | −0.76 | 51.7k → 49.8k | FAIL |
| ⇒ guard OFF | +297 | −307 | −250 | +0.76 | +3.8 % sd | FAIL |
| L25 jump+C2 ×1.25 | +627 (2.63, +264) | +818 (1.18, **−77**) | +2,203 (3.85, ex5 +1,599) | 2.70 | 51.7k → 55.2k (+6.7 %) | FAIL, S27 ex5 only |
| L50 jump+C2 ×1.5 | +1,244 (2.62, +520) | +1,544 (1.12, −246) | +4,216 (3.71, ex5 +3,022) | 2.65 | 51.7k → 59.5k (+15.2 %) | FAIL, S27 ex5 only |

The guard fired on 16 of 144 S27 days and 24 of 351 180 MW days.
2028 linear proxy, 2028-01-15..05-14: G125 −636 (t −1.27), G150 −1,515 (t −1.84), GUARD −514 (t −0.45).
On S27 and Oct27–Jan28 the proxy is + for G and GUARD.
Guard placebo (proxy, circular shift of the trigger, 19 shifts): real z +0.22, share ≥ real 0.05. **The post-loss guard does not pass our standard**
(z −0.76, S26 negative at 60 MW, 2028 proxy negative, real z ≈ 0 vs placebo).
No placebo was run for L (it would need a re-clear per shift, which did not fit the timebox).
Jump and C2 each passed their own placebo earlier.

## Rank game: P(us > EQF after 150 d), start −0.46M, 5-day block bootstrap, 20k paths
The daily us−EQF gap over 2028-01-15..05-14 has n 121, mean −1.8k/d, sd 106k, and corr(us,EQF) 0.24.

| cfg | edge as realised: proxy-2028 / S27-calibrated / all180-cal | zero-mean gap: proxy / S27-cal / all180-cal |
|---|---|---|
| base (as is) | 0.324 | 0.399 |
| G125 | 0.309 / 0.348 / 0.338 | 0.380 / 0.420 / 0.410 |
| G150 | 0.283 / 0.367 / 0.351 | 0.350 / 0.433 / 0.417 |
| guard OFF | 0.351 / 0.318 / 0.317 | 0.424 / 0.390 / 0.391 |
| L25 | – / 0.364 / 0.418 | – / 0.435 / 0.490 |
| L50 | – / 0.399 / 0.499 | – / 0.466 / 0.566 |

"Calibrated" means gap + Δmean + (sd ratio − 1)·(our pnl − mean), with Δmean and the sd ratio taken from the re-clear.
The variance alone is worth only about +1 to +3 pp. Most of the P change comes from the mean: 150 d × Δmean against a 150-d gap sd of about 1.3M.
Global scaling earns its P gain only if its mean is ≥ 0, and the 2028 proxy says the mean is negative. In that case G150 lowers P by 4 pp.

## Verdict
- **Global ×1.25 / ×1.5: do not deploy.** The re-clear mean is ≈0 (t < 0.8), and the 2028 proxy is negative because our current book has no edge in 2028 at its size.
  More variance without mean does not help enough. G150 has the widest spread of outcomes: proxy P 0.28 vs calibrated P 0.37.
- **Post-loss guard: fails the standard** (z −0.76, placebo share 0.05, real z ≈ 0). Turning it off changes P by ±3 pp, and the sign depends on the method. It is noise either way.
  Our standard gives no reason to keep it. Turning it off is a revert of someone else's approved change, so the operator decides.
- **Best: L25, scaling only the jump and C2 legs ×1.25.** z 2.70, both summers +, all 180 MW days +2.2k/d (t 3.85, ex5 +1.6k). P(ahead) rises from 0.32 to 0.36–0.42.
  It misses Tier B on S27 ex5 (−77 €/d) and has no own placebo, so it is **HOLD / Tier B borderline**. L50 has a higher P but roughly twice the S27 ex5 miss and +15 % sd.

## Deployable config (NOT applied; bot/ untouched)
- L25: in `bot/strategy.py`, set `JUMP_MW_PER_Z = 100.0`, `NIGHT_JUMP_MW_PER_Z = 50.0` (80/40 ×1.25) and `SOLAR_BIAS_GAIN = 15.0` (12 ×1.25).
  Also raise the C2 cap 60 → 75 if the cap binds. Rollback: 80.0 / 40.0 / 12.0.
- Caveats:
  - The scaling is a market-order increment over the logged net. Hours at the cap stay capped.
  - C2 was not in the historical book, so its ×1.25 is measured as extra C2.
  - The 2028 proxy for L is missing because the forecasters_mw needed for the jump are not in r3new after 2028-03-19.
