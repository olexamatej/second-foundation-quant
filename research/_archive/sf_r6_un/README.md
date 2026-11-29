# sf_r6_un: cut size on high gate-known forecast-uncertainty days?

Research only. Read-only GETs (none needed: all data already cached), no orders, no sf-* service touched. Nothing deployed.

## PRE-REGISTRATION (written before any result was computed)

**Question.** Does scaling the live H13 book by ×s on days with high gate-known forecast uncertainty U improve 60 MW PnL?

**Candidates for U (two, chosen a priori, no search):**
- **U1 (primary) = provider disagreement on residual load.** For each delivery hour 06–23 UTC of day D, take the latest
  pre-gate run (issued D−1 11:00 UTC) of each of the 4 providers, form residual load res_p = load_p − wind_p − solar_p,
  and take the std across providers (MW). U1(D) = mean over hours 06–23. Why: residual load is the quantity that sets
  price; Ŝ is a function of the blended forecast, so when the providers disagree the blend's realised error should be larger.
  One number in price-relevant units covers wind, solar and load disagreement together.
- **U2 (secondary) = size of the D−1 forecast revision.** U2(D) = mean over hours 06–23 of |res_blend(r1) − res_blend(r17)|
  (DA_WEIGHTS blend; r17 = D−2 19:00 run, r1 = D−1 11:00). Why: fast-moving weather means the gate forecast is still moving.
- Thermal/outage announcement count is NOT a third candidate: `loss_veto` and the thermal-nuc work already screened
  thermal features against PnL. Its calibration vs |spread − Ŝ| is reported descriptively only.

**Rule.** Day-level: if U(D) > q80 of U over all prior days (expanding, days < D, min 60 days; live starts 2025-01-01,
history starts 2023-01-01), scale every order volume of the H13 book on day D (hours 06–23) by s. s = 0.5 primary,
s = 0.33 sensitivity. Prices unchanged.

**Evaluation.** Re-clear on the live base curves (our logged orders stripped, `sf_r5_nh/out/hours_base.pkl`, 07-31..04-25,
`bot/_v2_backtest.clear_book`), realised' = realised − K·(net_alt − net_act) at K ∈ {0.0087, 0.02, 0.028}. Paired daily Δ vs
H13 on the full window and both halves (07-31..11-30, 12-01..04-25). History: 550 d sign check via the leaders60/crowd180
gate engine if provider forecasts are available in the archive. Calibration: day-level Spearman(U, mean|spread − Ŝ|) and
hour-level ratio mean|err| (U>q80) / mean|err| (rest), on live (Ŝ = recomputed traded s_final) and on history.

**Decision rule (result → action):**
1. **Calibration gate.** If U1 does not predict |spread − Ŝ| on live (day Spearman ≤ 0 or its t < 2), the rule has no
   mechanism → KILL regardless of PnL.
2. **Tier L PASS** (live-only) for U1, s=0.5: full-window Δ > 0 with t ≥ 2 at all three K, both halves Δ > 0, ex-top-5 > 0.
3. **Tier B**: same sign on history and live, z = (t_hist + t_live)/√2 ≥ 2, no half with t ≤ −1, ex-top-5 reported.
4. **Tier A**: history t ≥ 2 AND live Δ ≥ 0 AND ex-top-5 > 0.
5. **AGENTS gate**: live t ≥ 2.5, history Δ ≥ 0, wins at all three K, ex-top-5 > 0, months +/− reported.
6. U2 or s = 0.33 can only promote with live t ≥ 2.5 (4 variants tested; ≈ Bonferroni for the extra ones).
7. Anything else → KILL. If calibration holds but PnL does not → record "U predicts error size, but error size is not what
   loses at a sign-only book" and KILL the sizing rule. In every case: do NOT deploy (task instruction).

**How this differs from prior kills.**
- `loss_veto` (FINDINGS, KILL 01:05): a screen of many worst-day features vs PnL rank with Bonferroni; no re-clear and a full
  veto. Here: one a-priori U, a partial cut, walk-forward threshold, re-cleared against H13.
- `sf60_diag/hours` (`half_night`, `conf_night`): cuts by clock hour (night) and by |Ŝ| confidence; night is now off anyway.
- `soft_sizing` (wrong-side-fix) and re6 S13/S21: size ∝ |Ŝ|, i.e. the model's own confidence. Here size depends on an
  exogenous uncertainty measure that Ŝ does not see (Ŝ uses only the blend).

Results below this line were written after running.

## Verdict (by the pre-registered rule): KILL. Rule 1 (calibration gate) and rule 7 both fire. Tier A, B, L and the AGENTS gate all FAIL.

U1, the provider disagreement on residual load, barely predicts |spread − Ŝ|. On live the day-level Spearman is +0.05..+0.06 (t ≈ 1), and error on flagged days is only 1.05× error on the other days. Cutting size on high-U1 days loses on live, −511 €/d (t −1.08). It loses much more on history, −1.41k €/d (t −4.6), in 16 of 18 months. History's H13 book earns about as much on high-U days as on any other day, so a ×0.5 cut just throws away half of a positive-EV bet. Three of our four worst days were not flagged: 02-09, 09-14 and 08-24. Of the four, only 01-22 was flagged, by both U1 and U2. This agrees with `loss_veto`: our losses are consensus-wrong surprises, not days with visibly high uncertainty.

## Data
- U was built from the live forecast cache `data/live_forecasts/*.json` (478 days, 2025-01-01..2026-04-23). The rows there are already gate-filtered (create ≤ D−1 12:00). History U comes from `data/history/*/forecasts` (731 days). Both use the same code (`feats.py`). The walk-forward q80 uses only prior days, with a minimum of 60.
- Live re-clear: `sf_r5_nh/out/hours_base.pkl`, our orders stripped, H13 ladder rebuilt from the recomputed traded Ŝ. Coverage is 251 days and 4448 hours, 07-31..04-23. 04-24/25 are dropped because they have no feeds. Baseline H13 re-clears at +3.33k €/d; sf_r5_nh got +3.47k over 252 days. The candidate scales every order volume by s and leaves prices unchanged. The flag fired on 26 % of days for U1, 23 % for U2 and 5 % for NT, the thermal notice count, which is descriptive only.
- History: the leaders60/crowd180 gate engine (recorded walk-forward Ŝ, DA-curve re-clear, realised − K·net) with the H13 ladder, hours 06–23, 550 days 2023-07..2024-12 (`hist.py`).

## Results: paired daily Δ vs H13 (`out_live.txt`, `out_hist.txt`)
| variant | live full 251 d (K .0087 / .02 / .028) | live H1 07-31..11-30 (K .02) | live H2 12-01..04-23 (K .02) | live ex-top-5, months +/− (K .02) | history 550 d (K .0087 / .02 / .028) | hist ex5, months |
|---|---|---|---|---|---|---|
| **U1 ×0.5 (primary)** | −546 (t −1.15) / **−511 (t −1.08)** / −486 (t −1.02) | −406, t −0.69 | −596, t −0.83 | −262k, +4/−5 | −1508 (t −4.87) / **−1408 (t −4.59)** / −1337 (t −4.39) | −905k, +2/−16 |
| U1 ×0.33 | −757 / −725 (t −1.14) / −702 | −579, t −0.73 | −844, t −0.88 | −360k, +4/−5 | −2044 / −1925 (t −4.67) / −1841 | −1233k, +2/−16 |
| U2 ×0.5 | +35 / +67 (t +0.14) / +90 | +643, t +1.02 | −405, t −0.60 | −114k, +6/−3 | −1574 / −1474 (t −4.70) / −1403 | −911k, +2/−16 |
| U2 ×0.33 | +33 / +62 (t +0.10) / +83 | +843, t +1.00 | −577, t −0.64 | −159k, +6/−3 | −2133 / −2013 (t −4.78) / −1929 | −1241k, +2/−16 |

Months at K 0.02, k€:
- U1 ×0.5: Aug +6, Sep −23, Oct −36, Nov +7, Dec −43, Jan −13, Feb +7, Mar −46, Apr +13.
- U2 ×0.5: Aug −30, Sep +39, Oct +27, Nov +37, Dec +6, Jan +25, Feb −16, Mar +6, Apr −77.

U2's live months are mostly positive, but its sign flips between the halves, ex-top-5 is −114k, and history gives t −4.7. That is noise.

**H13 PnL on flagged vs other live days (K 0.02):**
| flag | flagged days | other days |
|---|---|---|
| U1 | +4.5k/d | +2.9k/d |
| U2 | −0.03k/d | +4.3k/d |
| NT | +9.0k/d (n 13) | +3.0k/d |

The daily sd is about 30k on both sides of every flag. High-U1 days are not loss days.

## Calibration (separate from PnL): does U predict |spread − Ŝ|?
| U | live 2025-01..04-23 day Spearman (t) | live 60 MW 07-31.. (t) | flagged/rest mean err | history 550 d Spearman (t) | hist flagged/rest |
|---|---|---|---|---|---|
| U1 | +0.048 (1.05) | +0.059 (0.95) | 1.05 | +0.085 (1.99) | 1.03 |
| U2 | +0.047 (1.02) | +0.066 (1.06) | 1.08 | +0.127 (3.01) | 1.04 |
| NT | +0.049 (1.05) | +0.047 (0.75) | 1.03–1.05 | n/a | n/a |

At hour level, the Spearman of u1h with |err| is +0.09 and of u2h is +0.03 (live, n 8484). U does carry some information about error size: U2 is significant on history. But the effect is 3–8 % more error, while the daily PnL sd is about 30k. That is far too small to pay for halving a positive-EV book. U also correlates with |spread| about as much as with |err|. So high-U days are bigger-move days in general, not days where Ŝ is specifically worse.

## Tiers / gate
- **Tier A:** FAIL. History t is −4.6, not ≥ +2.
- **Tier B:** FAIL. U1 has the same sign on both, but negative: z = (−4.59 − 1.08)/√2 = −4.0. U2 has opposite signs.
- **Tier L:** FAIL. Live t < 2, ex-top-5 < 0, and the halves are negative (U1) or split (U2).
- **AGENTS gate:** FAIL on every condition: live t < 2.5, history Δ < 0, and ex-top-5 < 0 at all three K.
- **Calibration gate (rule 1):** U1's live t ≈ 1 < 2, so KILL on mechanism as well.

## Implication
- Exogenous forecast uncertainty is not a usable sizing signal at 60 MW.
- The edge per MW is not lower on high-uncertainty days. On history it is the same, so any cut costs in proportion to the size removed.
- This is the fourth independent sizing failure, after `half_night`/`conf_night`, `soft_sizing` and the `loss_veto` screen. The worst days have no gate-known uncertainty tell.

## Files
- `feats.py`: U1, U2 and NT.
- `live.py`: live re-clear and calibration, writes `out_live.txt`.
- `hist.py`: history engine and calibration, writes `out_hist.txt`.
- `out/` is git-ignored.
