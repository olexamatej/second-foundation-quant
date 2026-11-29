# SF60 H1: provider forecast-error persistence as an Ŝ overlay (read-only, nothing deployed)

**Verdict: FAIL, no change.** Provider errors persist only weakly. Their gate-legal prediction carries almost no information that Ŝ lacks.

Method (`h1.py`, output in `out.txt`): e_v = actual − mean(forecaster_1..4) in GW, v ∈ {wind, load, solar}, hourly.
Gate-legal predictors for (D,h), using actuals through D−1 10:00 UTC:
- m1: mean e over D−1 00–10
- L2: e(D−2,h)
- ew: EWMA of e(·,h) with a 3-day half-life, from D−2 back
- l1: e(D−1,h) if h≤10, else e(D−2,h)

Overlay: Ŝ' = Ŝ + k·b·X, where b is an OLS fit of res = spread − Ŝ on the 12 predictors, with no intercept.
- History: cross-fitted by year.
- Live: two fits, the full-history fit and a monthly rolling refit on history plus earlier live months.

PnL uses the hourly live proxy from sf60_a4 (q = sgn·min(60,|Ŝ|/0.039)). The gate engine was not run, because no arm came close to passing.

## Persistence and information
| | wind | load | solar |
|---|---|---|---|
| hist corr(e_D, best predictor) | +0.19 (m1) | +0.19 (m1) | +0.15 (m1) |
| live corr(e_D, best predictor) | +0.06 (m1) | +0.31 (ew) | +0.18 (m1) |
| hist corr(res, actual e_D), the oracle | −0.65 | +0.39 | −0.48 |
| hist corr(res, predicted), best of 4 | −0.045 | +0.023 | −0.048 |
| live corr(res, predicted), best of 4 | +0.128 (m1, wrong sign vs mechanism) | ±0.01 | −0.055 |

The day-D error is the main driver of our loss: wind error alone explains corr −0.65 of the residual. It is not predictable at the gate: persistence is ≤ 0.2, and the remaining part is mostly already in Ŝ.

## Overlay result (Δ vs base, live proxy)
| arm | hist Δ k€ | hist t | hist ex5 | live Δ k€ | live t | live ex5 | live Jul+ Δ (t) |
|---|---|---|---|---|---|---|---|
| histfit k0.5 | +120 | 0.73 | −24 | +98 | 0.79 | −66 | +2 (0.03) |
| histfit k1.0 | +164 | 0.58 | −93 | +139 | 0.67 | −113 | +56 (0.46) |
| histfit k2.0 | −487 | −1.01 | −827 | +21 | 0.07 | −304 | +93 (0.46) |
| rollfit k1.0 | (same hist) | | | +124 | 0.60 | −149 | +72 (0.62) |
| rollfit k2.0 | | | | +218 | 0.65 | −168 | +267 (1.21) |

Hourly and daily corr and sign-hit barely move: hist daily hit 0.600 → 0.609, live 0.561 → 0.58–0.60. Hourly corr changes by ±0.005.
Every arm has t < 1.3, and ex-top-5 is negative in every case.
Not pursued: the live wind m1 corr of +0.13 has the opposite sign on history (−0.03), so it is drift or confounding, not mechanism.
