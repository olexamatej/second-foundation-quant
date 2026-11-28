# SF60 H6: regime submodels for night (00–05 UTC) and weekend/holiday (read-only, nothing deployed)

**Verdict: FAIL, no change.** No arm improves both history and live. The night shrink looks good on live but costs a lot on history.

Arms. Segments: weekend or DE national holiday (all hours); night is 00–05 UTC on workdays only. All fits are walk-forward and use only days ≤ D−2, so they are gate-legal.
- `cal`: segment ridge recalibration Ŝ_sub = Ŝ + a + c·Ŝ (ridge on c), fit on every earlier segment hour. Live starts from the full history as a prior.
- `shr50`: 0.5·Ŝ + 0.5·m, where m = the segment's realised mean spread over the last 30 days.
- `shr0`: m alone (Ŝ is replaced by the segment's trailing mean).

Forecast quality (`seg.py`), corr hourly / daily sign-hit:

| | hist night | hist wkend | live night | live wkend |
|---|---|---|---|---|
| Ŝ | 0.365 / 0.600 | 0.280 / 0.635 | 0.164 / 0.466 | 0.062 / 0.571 |
| cal | 0.349 / 0.626 | 0.251 / 0.659 | 0.162 / 0.479 | 0.054 / 0.557 |
| shr50 | 0.327 / 0.605 | 0.218 / 0.594 | 0.194 / 0.472 | 0.066 / 0.612 |
| shr0 | 0.078 / 0.511 | 0.018 / 0.488 | 0.102 / 0.535 | −0.005 / 0.493 |

The trailing segment mean has almost no information (corr ≈ 0 on weekends). Ŝ_sub does not beat Ŝ.

PnL (`bt_h6.py`). History uses the leaders60 gate engine at 60 MW, 550 d, base 7.89M (reproduced). Live uses the sf60_refit proxy on the logged live Ŝ, 2025-01-01..10-14, 216 d.

| arm | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 |
|---|---|---|---|---|---|---|
| cal night | +25 | 0.41 | −39 | +14 | 0.74 | −9 |
| cal wkend | +49 | 0.32 | −143 | −90 | −1.60 | −149 |
| cal both | +75 | 0.45 | −117 | −77 | −1.28 | −135 |
| shr50 night | −103 | −1.19 | −193 | +80 | 1.11 | −36 |
| shr50 wkend | −359 | −1.34 | −665 | −176 | −0.69 | −486 |
| shr50 both | −462 | −1.64 | −768 | −96 | −0.36 | −407 |
| shr0 night | −832 | −4.07 | −992 | +148 | 1.00 | +5 |
| shr0 wkend | −1848 | −2.90 | −2386 | −532 | −1.19 | −1075 |
| shr0 both | −2680 | −4.03 | −3219 | −384 | −0.81 | −927 |

Reading:
- Weekend losses are not a calibration problem. Every weekend arm is worse on live.
- Night: shrinking toward the trailing night mean helps live (shr0 +148k, t 1.0, live-only). It is strongly negative on history (t −4.1), so this is regime luck and not a fix.

Caveats:
- History Ŝ is in-sample for the v2 core, so the walk-forward calibration on history is biased toward "no change".
- Not done within the deadline: fully separate per-segment ridge models on the v2 feature matrix. The `cal` arm is the Ŝ-only restriction of that idea.
- The live proxy ignores the ladder and impact.

Outputs: bt.log, out/ (parquets and CSVs, not committed).
