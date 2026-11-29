# Hybrid sizing under self-impact (analysis research, not a gate claim)

Pre-registration (written before any number was computed). Scripts: `analyze.py` (output `out.txt`). Light local numpy only.

## Setup
- Sample: R2 test hours 2025-10..2026-08 (own_impact_frame joined with production `joined_hourly`). Position `pos` > 0 = buy.
- Spread shift from our position: spread_cf(pos) = spread_obs + f(N_cf) - f(N_obs), N = team net SELLS (s0 - Tdem, MW), N_cf = N_obs + (-pos) - (-pos_actual).
  Aggregate model f(N) = A tanh((N/60 - mu)/nu), fitted to e1 (spread residual of the no-team model M1). Others held fixed at observed.
  Plain own model: spread_cf = spread_obs + gamma*(sell_new - sell_actual), gamma 0.0845 (robust 0.066).
- Hour PnL = pos * spread_cf(pos). Signal S-hat = production prod_S_final (also prod_s_struct), treated as E[spread | own = 0].
- Rules (cap C = 60 or 180): production q = clip(S/(2*0.0195)); fixed K in {0.066, 0.085}; crowd-aware q* = argmax_q q*(S + f(Nhat - q) - f(Nhat)) with Nhat the gate-time prediction of OTHERS' net sells
  (walk-forward); oracle-crowd variant uses actual others (upper bound).
- Scoring: daily PnL, Newey-West(7) t of paired daily difference vs production rule; also mean PnL/day. f fitted on Oct-Mar, scored on Apr-Aug (OOS) and full-sample (in-sample, flagged).

## Hypotheses and decision rules
- H1: others' net side is predictable from gate-known info. Pass if walk-forward OOS R2 > 0.05 AND sign accuracy beats the best constant sign by >= 3pp. Otherwise treat crowd as unknown and use the unconditional f.
- H2: crowd-aware rule beats fixed K 0.085 at 60 MW with paired t >= 2 (OOS half) -> recommend it. Else recommend the simplest fixed K (the one with highest OOS PnL under both impact models).
- H3: 180 MW: recommend the sizing whose worst-case regret across {linear own model, saturating aggregate model} is smallest (minimax regret); report both regrets.

---
# Results (outputs: out.txt, calib_out.txt, c180_out.txt; scripts analyze.py, calib.py, c180.py; run with cleanroom venv)

Caveats: analysis, no gate claim. Others held fixed at observed when re-pricing our position; S-hat treated as E[spread | own=0]; f fitted without day FE (confounded by shared fundamentals); the spread data contain our actual positions, which are netted out via f or gamma.

- Aggregate model f(N) = A tanh((N/60-mu)/nu), N = s0 - Tdem (MW net team sells): fit Oct-Mar A=27.4 mu=0.09 nu=6.07; full A=25.6 mu=-0.09 nu=5.29 (+ intercept 3.4). Nearly linear in the observed range: marginal EUR/MWh per MW 0.075-0.081 at N=0, 0.068 at 120, 0.047-0.051 at 240, 0.027-0.033 at 360 MW. OOS R2 of e1 on f(N) in Apr-Aug = 0.25.
  60 MW sell shift 3.8 EUR/MWh (linear 5.1); 180 MW sell shift 10.6 (linear 15.2): saturating cost at 180 = ~0.7 of linear (cost ratio 180 vs 60 MW = (180*10.6)/(60*3.8) = 8.4x vs 9x linear: saturation is weak in the fitted range).
- Crowd prediction (walk-forward monthly ridge, eval Dec-Aug, n=5301 h, sd 150 MW): trailing 7d same-hour mean R2 -0.01, sign acc 0.604; gate info without our signal R2 0.05, sign 0.625 (constant 'always sell' 0.585); gate info + production S R2 0.31, sign 0.72, daily corr 0.64. Others mostly follow the same fundamental signal (corr(Noth, S) = -0.52, same side as S in 69% of hours). H1 passes only with S included.
- Signal calibration: spread_zero_own on S_final slope 0.26 (Oct-Mar), 0.44 (Apr-Aug), corr 0.10-0.14; decile bins not monotone beyond |S|~20. S magnitude is overconfident, K_size = gamma/beta ~ 0.085/0.35 ~ 0.24.
- Rule comparison: see out.txt / c180_out.txt. Crowd-aware rule (predicted or mean crowd) is within +-60 EUR/day of fixed K .085 at 60 MW (paired t vs prod 0.5-0.9, not distinguishable); H2 not met -> recommend fixed K.
- 180 MW (UTC 03-06 only): production K 0.0195 at cap 180 loses 1.0-3.0k EUR/day under every impact model (OOS), because cap 180 is hit and S carries little edge in these hours (mean|S| 14).
