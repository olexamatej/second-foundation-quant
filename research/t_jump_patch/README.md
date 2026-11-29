# Was the midnight wind-jump edge patched? (game 2028-02-15..03-01)

Verdict: **NOISE** (bad weather draw on the common component). Not PATCHED, and the season does not explain it. Confidence about 75–80%.
Recommendation: **keep 80/40**, with a pre-committed tripwire (below).

Scripts: `patch_test.py` (daily table → `daily.csv`, window stats, rolling 16-day percentiles), `patch_test2.py` (persistence beta, jump decomposition).
Data: mirror files in /tmp/sfk only (full_r2, full_r3, r3b, r3_live). The jump leg is the live formula (80·z·w, 40·z for 00–05) times the spread, with no price impact.

## 1. How unusual are these 16 days? (rolling 16-day windows over R2+R3, 913 windows)
| stat | now | hist median | percentile | hist min |
|---|---|---|---|---|
| jump leg €/d | −10.2k | — | 4.2% (R3 only: 4.5%) | −17.6k |
| jump leg / \|S\| | — | — | 4.6% | — |
| corr(z, −morning err) | −0.30 | — | 3.2% | −0.53 |
| pooled persistence beta (provider err h1–11 on its own jump) | −0.05 | +0.19 | 4.8% | −0.24 (2027-09) |
| **provider-specific beta (demeaned across providers)** | **+0.32** | **+0.35** | **36%** | +0.13 |

- Non-overlapping 16-day blocks: 3.4% were this bad and 20.7% were negative. The z-score against the historical daily mean is −1.7.
- Since we picked the worst recent window after the fact, a 1-in-25 result is at noise level.
- There have been worse windows before, and the edge came back each time: 2027-08 averaged −9.9k/d for the whole month, beta hit −0.24 in 2027-09, and the leg then made +10k, +12k and +23k/d in Oct, Nov and Dec.

## 2. Structural checks: nothing in the forecast generation changed
- **da_view weights:** constant at [0.664, 0.212, 0.054, 0.07] every day from 2027-09 to 2028-03-01.
- **Jump size:** per-provider \|jump\| since 02-15 is 1957, 2589, 2703 and 2640 MW. History is about 1800–2300 (R2/R3) and 2600–3400 (Nov–Jan). The realised jump is still about 1050. A continuity patch would shrink \|jump\| toward the realised value, and it has not.
- **Smooth continuation:** the new run does not continue from D−1 23:00. The jump is about 2× the old run's 22→23 slope.
- **Sign:** the mean jump per provider is near zero (+196, −29, −119, +25), which is normal. Feb 2026 and 2027 had larger negative means.
- **Dispersion:** disp0 is 1408, against 1391 in Nov–Jan. The jump dispersion is 1785, against 1878. Both are normal.
- **Per-provider persistence:** provider-specific persistence is intact (beta_dm +0.32, corr +0.49, 36th percentile). Each provider's own jump still predicts its own morning error. No single provider changed. P1's pooled beta is the most negative (−0.21), but its demeaned beta is fine.
- **What actually failed:** the common component. The cross-provider mean jump (which is z) no longer predicted the common morning error:
  - corr(jump, new-run 00 bias) fell to +0.01, against a historical median of +0.34 (5.4th percentile);
  - corr(jump, −old-run 23 bias) is +0.72 (74th percentile), so the jump still corrects the old run as usual;
  - the common error s.d. is 2076, the highest of all windows (R2 1750, R3 1962, same window in 2026 1733 and in 2027 1421).
  
  So large, common realised-wind shocks (days 02-15, 02-16 and 02-19 show all four providers off by about 3–4k in the same direction) swamped the run-bias signal. That is weather, not a code change. A patch would have to act on the new-run bias at 00 while leaving the per-provider persistence, jump size, weights and dispersion all unchanged, which is implausible.

## 3. Season
| window | jump leg k€/d | corr(z, −morn) | beta |
|---|---|---|---|
| 2026 02-15..03-01 (R2) | +14.0 | +0.09 | +0.11 |
| 2027 02-15..03-01 (R3) | +29.2 | +0.35 | +0.21 |
| 2028 02-15..03-01 | −10.2 | −0.30 | −0.05 |

2026 was weak but still positive, and 2027 was strong. Neither prior year lost money in this window, so the season does not explain the losses (REGIME rejected). Also, the rest of the book lost −26k/d, more than the jump leg did. That points to a market-wide bad stretch, not a jump-specific patch.

## Recommendation
- **Keep 80/40.** The house rule against flipping a knob on a recent window applies: the evidence is one window at the 4th percentile, and all the structural fingerprints are unchanged.
- **Tripwire (pre-committed):**
  - If the next non-overlapping 16-day window also has a pooled beta below the historical 10th percentile, **and** the demeaned beta falls below 0.15 or the mean per-provider \|jump\| falls below 1500, then reduce to 60/30. That combination would be a real patch fingerprint.
  - Pause only if the demeaned beta is ≤ 0 over 30 days or more.
- 2028-03-01 alone made +13.6k.

## Not tested
- Price impact (used q·S).
- Hour-by-hour decay of persistence.
- An exact curve re-clear: there are no curves after 2027-12-19.
