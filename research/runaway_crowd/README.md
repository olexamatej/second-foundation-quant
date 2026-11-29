# runaway_crowd: do EQF and Meow harvest the crowd?

Research only. No game API, no SSH, `bot/` untouched, no live change.
Data: `data/lead180_runaway/` (Lufy VM API, 2026-11-23..2027-09-18). Script inline (step 1 only, about 10 min time box).

**Verdict: KILL at step 1.** Crowd pressure explains essentially none of the leaders' day PnL, so step 2 was not run.

## Method (step 1)
- Crowd proxy, hourly: `c_residual`, the VM spread component that is left after the fundamentals. On r3, the same-day corr of the day sum of `c_residual` with the field's flat-equivalent MW is −0.68 (before 05-15) and −0.61 (runaway). This confirms it tracks the crowd, as e180_fade found.
- Field MW = sum of `implied_mw_calc` (pnl / sum_spread, clipped ±180) over the 18 teams other than EQF, Meow and us.
- Gate-legal predictions: `pf` = trailing 7-day mean field MW and `pres` = trailing 7-day mean day residual, both lagged 2 days.
- Windows: "before" = 2026-12-01..2027-05-14 (165 d) and "runaway" = 2027-05-15..09-18 (127 d).

## Results
Corr of day PnL with each regressor:

| team, window | Σ residual (crowd) | Σ wind | Σ solar | pred field MW `pf` | pred residual `pres` |
|---|---:|---:|---:|---:|---:|
| EQF before | −0.02 | −0.15 | −0.27 | +0.07 | −0.05 |
| EQF runaway | +0.11 | −0.24 | +0.35 | −0.10 | +0.08 |
| Meow before | −0.01 | −0.14 | −0.13 | +0.03 | −0.07 |
| Meow runaway | +0.03 | −0.09 | +0.44 | −0.06 | +0.03 |

Positioning against the predicted crowd:
- EQF's implied MW vs `pf`: +0.10 in both windows. Meow's: −0.03 before, +0.05 runaway. Neither team leans against the predicted field.
- Same-day implied MW vs field MW is +0.58 for EQF and +0.40 for Meow. That is partly mechanical, because they share the sum_spread denominator. Even so, they move with the field, not against it.

Out-of-sample R² of day PnL:
- 5-fold ridge on the 24 hourly vectors. With the residual (crowd) vector: EQF −0.12, Meow −0.06 in the runaway window. With the fundamental vector (spread minus residual): EQF +0.14, Meow +0.13.
- Walk-forward OLS on `pf` / `pres`, refit with lag 2: EQF −0.10 / −0.07, Meow −0.08 / −0.06. Both are negative.

## Interpretation and comparison with e180_fade
- The runaway edge sits in the fundamental part of the spread, mainly solar (+0.35 / +0.44) and wind (EQF −0.24). It does not sit in the crowd-impact part. The other runaway threads (wind/solar components) cover that angle.
- e180_fade killed static crowd fades on r1/r2 and on history. This result agrees with it: the predictable crowd is mostly Ŝ-shaped, and its residual does not move the spread.
- The leaders show no sign of fading the crowd. So there is no reason to expect a crowd-fade increment to work on r3 now that it has failed before. A crowd-based edge would be r3-only by construction, because pre-game history has no crowd. With no explanatory power at step 1, no candidate was registered.
