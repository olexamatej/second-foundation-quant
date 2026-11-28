# sf60_h4: crowd impact (do the teams' aggregate net MW move the spread at 60 MW?) — VERDICT: FAIL (live-only evidence)

**Data.** I took the released live DA curves (`data/orders_decode/curves`, 2025-05-16..09-03) and decoded the team steps with `research/orders_decode/decode.extract_day`, without attribution. Attribution mostly comes back `too_big` at 60 MW.
- Hourly crowd net = decoded team fills (limit, market sells, merged buys; ambig excluded) minus our own fills (`data/orders_decode/pnl.jsonl`).
- Hidden buys at 1200 are missed, because they merge with load.
- Sample: 76 days at 20 MW, 35 days at 60 MW (08-01..09-03).

**History has no crowd, so all evidence here is LIVE 2025 only.** I could not run the bt.py history test.

Scripts: `crowd_flow.py` builds out/flow.csv. `analyse.py` runs the regressions. `resid.py <v2rb_shat.jsonl>` regresses our Ŝ error on lagged crowd flow and runs a LODO PnL proxy.

## Findings
| | 20 MW | 60 MW |
|---|---|---|
| mean abs(crowd net), MW/h | 194 | 337 (1.7×, not 3×) |
| mean crowd net / sd | −167 / 154 | −27 / 412 (no sell herd any more) |
| same-hour spread ~ crowd, pooled (/MW, t) | +0.050 (2.2) | +0.013 (1.4) |
| same-hour spread ~ crowd, day FE | +0.079 (4.8) | +0.015 (1.2) |
| DA ~ crowd, day FE | −0.017 (−1.3) | −0.001 (−0.1) |
| crowd persistence corr(D, D−1), hourly / daily | 0.43 / 0.55 | 0.42 / 0.54 |
| spread ~ crowd(D−1, same hour) | +0.020 (1.0) | −0.013 (−1.0) |
| (spread − Ŝ) ~ crowd(D−1, same hour) | +0.000 (0.0) | **−0.026 (−2.2)** |

- **Same-day sign is positive, so this is crowd skill, not impact.** Teams buy in hours where realised ends up high. Price impact would push the spread *down* when the crowd buys.
- **No within-day DA impact is visible.** The physics prediction (+0.0075/MW, crowd180) is smaller than the noise.
- **The one impact-signed result:** our Ŝ error at 60 MW versus yesterday's crowd net, t −2.2. This is in-sample, on 35 days in one regime, and it was one of several specifications I tried.

## Candidate Ŝ' = Ŝ − k·crowd(D−1, h), leave-one-day-out k, sign-PnL proxy at the cap
| phase | days | Δ EUR | paired daily t | ex-top5 | sign hit |
|---|---|---|---|---|---|
| 20 MW (live) | 75 | −13k | −1.40 | −17k | 0.554 → 0.552 |
| 60 MW (live) | 35 | +206k | +1.71 | **−9k** | 0.473 → 0.515 |
| history (550 d) | — | not testable (no crowd in history) | | | |

## Verdict: FAIL
1. There is no history t to check.
2. The live 60 MW t is 1.71, below 2.
3. The gain is negative once the top 5 days are removed.
4. The effect is absent at 20 MW, where the crowd was smaller in absolute terms but more one-sided.

The live 60 MW gain comes from a few days. Only 35 days of curves are cached (they stop at 09-03).
- If curves for 09-04..10-31 can be fetched, rerun `crowd_flow.py` and `resid.py` as an independent holdout with k fixed at 0.0256.
- Revisit only if that holdout gives t ≥ 2 and a positive ex-top5.

This agrees with crowd180: the crowd at 60 MW is about 1.2–1.7× the 20 MW flow, not 3×, and its mechanical DA effect is around 2–3 EUR/MWh, which is lost in the noise.
