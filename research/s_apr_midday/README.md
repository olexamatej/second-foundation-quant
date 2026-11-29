# s_apr_midday — who drives our midday MW and the April 2028 loss (research only, nothing deployed)
Window 2027-10-01..2028-04-25 (live config constant since 2027-09-11: shape14x2, jump80/40, b0.025, rhatu0.6-ew5-nel-8-44).
recon.py rebuilds the unified-MM centre per hour from runs/live logs (rhat_mm_raw v2/arch, own causal EWMA-5d bias,
shat_final post-tilt S_hat -> q_target, bot.out hour shape/jz/jlz) and evaluates the 8..44 EUR convex ladder at cleared DA.
Check: corr(recon, logged net) 0.974 all hours / 0.97 midday, MAE 13.5 MW; bias vs logged b_v2/b_arch corr 0.97; shape vs log 0.975.
shapley.py splits the midday (08-15) net exactly (Shapley over 6 centre parts, ladder deadband makes removal non-additive); PnL_i = q_i·spread.

## Midday legs (daily mean MW)
| leg | sd MW | corr w/ our q | corr w/ trailing-7d midday spread (lag 2) | var share of q |
|---|---|---|---|---|
| jump 80·z·w (×0.6 into centre) | 98 | 0.62 | −0.09 | 0.55 |
| R_hat EWMA-5d bias | 79 | 0.28 | **+0.57** | 0.20 |
| R_hat raw (v2/arch) − DA | 85 | 0.19 | −0.03 | 0.15 |
| shape14×2 | 28 | 0.28 | +0.47 | 0.07 |
| S_hat β | 15 | 0.20 | 0.16 | 0.03 |
| rest (thermal/holiday/load jump) | 11 | −0.13 | 0.05 | −0.01 |

## Midday PnL k EUR by leg (Shapley, no-impact)
| month | actual | S_hat | shape | jump | rest | R_hat bias | R_hat raw−DA |
|---|---|---|---|---|---|---|---|
| 2027-11 | +72 | −2 | −29 | +190 | +16 | −77 | −76 |
| 2027-12 | +504 | +12 | +106 | +353 | +9 | +59 | +30 |
| 2028-01 | +159 | +36 | −62 | +304 | −25 | −204 | +117 |
| 2028-02 | −254 | −1 | −185 | +166 | −17 | −160 | −85 |
| 2028-03 | +779 | +20 | +385 | −136 | +57 | **+937** | −277 |
| 2028-04 | −669 | −15 | −117 | −199 | +28 | +34 | **−370** |
(2027-10 missing: rhat_mm_raw/bot.out gaps.) Midday mean MW in April: bias +92, raw −111 (they offset), jump +11, shape +10.

Findings
- The day-to-day ±180 MW swing is mostly the jump leg (55 % of variance). That is wind, not momentum, and it made +678k Nov–Apr.
- The momentum signature (+0.57 with trailing midday spread) is the **R_hat EWMA-5d bias**, not shape (shape +0.47 but 4× smaller).
  The March +779k was mostly bias (+937k) plus shape (+385k).
- In April the bias did not lose (+34k). The loss was R_hat raw−DA −370k (the v2/arch models sat −111 MW short at midday while
  solar came in under the forecast), jump −199k, shape −117k. Bias+raw together is −336k in April and −72k over Nov–Apr.

## Pre-registered shape fixes (PREREG.md), midday increment over the live net
| config | re-clear su26 (60) €/d (t) | re-clear su27 (180) €/d (t) | combined z k0.02 / 0.028 | ex5 su26 / su27 | proxy 2028-01..04-25 K0.0195 | verdict |
|---|---|---|---|---|---|---|
| F1 cap |2·sh14| ≤ 20 MW | −33 (−0.37) | +101 (0.12) | −0.17 / −0.12 | −56 / +104 | −567 (−0.46), new60 −2.5k | KILL |
| F2 shape→0 on b3 sign flip | +91 (0.97) | +371 (0.62) | 1.12 / 1.14 | −72 / −113 | +88 (0.18), new60 −323 | KILL |
| F3 shape 14→28 blend, midday | −28 (−0.33) | −265 (−0.61) | −0.66 / −0.59 | −111 / −184 | +349 (0.77), new60 −424 | KILL |
Nothing passed, so no placebo was run. F2 is the only one positive on both summers, but ex5 < 0 and z 1.1 < 2.
Recommendation: change nothing in shape. The April loss is not a shape problem.
Next candidate (not tested): the R_hat leg at midday in solar months, i.e. bias/raw sign disagreement or a solar-error
term in the raw model. It needs r_hat rebuilt on summer 2026 (rc.frame path in /tmp/sf_lufy/h2h2.py), because rhat_mm_raw starts 2027-05-27.
