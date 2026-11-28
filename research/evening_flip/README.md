# Evening (17–23 UTC) flip since 04-14: seasonal regime or noise?

**Verdict: DON'T SHIP.** Leave the evening hours alone at the 04:00 CET 180 MW switch. No env flag or diff is proposed.

- **History shows no spring flip.** In both 2023 and 2024, the evening spread is negative through March–May, at every
  hour 17–23 (MAM mean −4.5 to −19.7 per hour). Hour 17 has made money in every spring window.
- **The trigger window is too short to act on.** The live 04-14..05-02 evening loss covers 19 days, and the window was
  chosen after seeing the loss. Live evening spreads over those days are only +3.3 on average. The 2 May days are back
  at −40, which means short was right again.
- **Cutting the evening is expensive on history.** Skipping 17–23 costs −4.96M at 180 MW (daily t −4.66), and halving
  costs −1.68M (t −3.16). The live window favours both, but not significantly: skip +345k (t 1.76), halve +203k
  (t 2.06). The 30-day live hold-out is flat for both (t 0.4 / 0.75).
- **A fast drift can't track this.** The gate is D−1 12:00, so the newest evening spreads at decision time are from
  D−2. In history the lag-2 autocorrelation of the daily evening residual is −0.03, which is zero.

## Setup (`eval.py`)
- **History**: `research/spring_check/wf_v2rb_feeds.parquet`, a walk-forward of live v2rb Ŝ over 2023-01..2024-12
  (729 days). It has no solar-geometry term and no v2rs ladder.
- **Live**: VM `pnl.jsonl` copy, v2* rounds 2025-01-05..05-02 (118 days). The local live Ŝ store ends at 04-16, so live
  Ŝ = side × 19.4 (the median evening |Ŝ| in the store). **Live numbers are side-only and indicative.**
- **PnL model**: q = min(180, |Ŝ|/(2K)), pnl = q·(sign Ŝ·spread − K·q), K = 0.028 €/MWh per MW, full fill (no DA
  curve clearing). Deltas are vs base, as a paired daily t.
- **Variants**, pre-registered and not tuned:
  - a_skip / a_half: 17–23 size × 0 or × 0.5.
  - b_hl3 / b_hl5: evening Ŝ + EWMA_hl(daily evening mean (spread − Ŝ)), days ≤ D−2, cap ±30.
  - c_dm7 / c_dm14: evening Ŝ − rolling N-day mean of evening Ŝ over days ≤ D−1.

## Key numbers (Δ vs base at 180 MW, k EUR, daily t)

| window | days | a_skip | a_half | b_hl3 | b_hl5 | c_dm7 | c_dm14 |
|---|---|---|---|---|---|---|---|
| hist all | 729 | −4957 (−4.66) | −1678 (−3.16) | −1710 (−2.03) | −1514 (−2.03) | −513 (−0.57) | +85 (0.11) |
| hist MAM 2023 | 92 | −315 (−0.76) | −43 (−0.21) | +22 (0.06) | +18 (0.06) | +52 (0.14) | +290 (0.74) |
| hist MAM 2024 | 92 | −1192 (−2.82) | −485 (−2.30) | −578 (−1.64) | −468 (−1.53) | −971 (−2.14) | −689 (−1.67) |
| hist Apr15–May15 (both yrs) | 62 | −615 (−1.65) | −233 (−1.25) | +161 (0.51) | +55 (0.20) | −550 (−1.19) | −139 (−0.33) |
| hist last 30 d | 30 | −203 (−0.82) | −64 (−0.51) | +82 (1.38) | +79 (1.27) | −2 (−0.02) | +44 (1.13) |
| live < 04-14 | 99 | −1094 (−1.96) | −390 (−1.40) | +235 (0.61) | +237 (0.64) | −610 (−1.95) | −511 (−2.22) |
| live ≥ 04-14 | 19 | +345 (1.76) | +203 (2.06) | +73 (0.54) | +29 (0.50) | +68 (0.81) | +125 (1.14) |
| **live last 30 d (hold-out)** | 30 | +108 (0.40) | +102 (0.75) | +73 (0.54) | +29 (0.51) | −160 (−0.85) | −105 (−0.52) |

Hour 17 alone, base PnL at 180 MW: hist all +680k (t 3.48), hist MAM +146k, hist Apr15–May15 +88k, live all +115k,
live ≥ 04-14 −54k (t −1.16).

## Seasonal check (evening daily-mean spread, by month)
- **2023**: Mar −16.2 (t −2.6), Apr −16.5 (t −2.3), May 0.0, Jun −5.4.
- **2024**: Mar −3.2, Apr −7.1, May −31.0 (t −4.2), Jun −2.0.
- **2025 live**: Feb −16.3, Mar −12.3, Apr −5.8, May (2 d) −39.9.

The evening short bias holds through spring in both prior years. The only mildly positive spring month is May 2023,
at 0.0, and the Ŝ-too-short loss that month was not followed by a regime change. April 2025 weakening to −5.8 fits the
ordinary month-to-month noise (monthly |t| < 1.5 is common). The only months with a clearly positive evening are
Jan 2025 (+21.8) and Nov 2024 (+20.1), both in winter.

## Why not ship
- Every variant that helps since 04-14 loses on 2 years of history (skip/halve with |t| > 3). On the 30-day hold-out
  none of them reaches |t| 1.
- b and c don't move the side when it matters. b has nothing to track at lag 2. c flips 0 % of evening sides live
  since 04-14, because with 75 % short the de-meaning only resizes the trades.
- Capture since 04-14 is low, but the whole loss is 19 days of 20 MW evening noise (−8.2k). At 180 MW the same noise is
  about 9× larger in both directions, and history says the expected sign is positive.

**What would change this:** another ~2 weeks of evening losses at 180 MW with live evening spread staying > 0. If that
happens, re-run `eval.py` on the fresh pnl.jsonl. The cheapest lever is a_half, which would need a new env flag
(`SF_EVENING_SCALE`) in the sizing path. It is not implemented.

## Files
- `eval.py`: all numbers above. Run `.venv/bin/python research/evening_flip/eval.py /path/to/pnl.jsonl`.
- `out/results.md`, `out/results.csv`: full tables plus the seasonal / autocorrelation output.
