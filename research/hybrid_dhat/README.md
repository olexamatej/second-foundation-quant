# Hybrid D-hat: re-clear of the v2rs book with a better DA forecast

Status: PRE-REGISTRATION (written before any number was computed). Analysis research, not a gated harness run (AGENTS.md rule 2):
nothing here is a gate claim. Everything ran on the VM (`/tmp/hd`, padi-lab venv, OMP_NUM_THREADS=1); nothing local, VM checkout untouched.

## Question
If v2rs's limit prices use the clean-room structural DA forecast (MAE 3.44) instead of production's D-hat (MAE 21.6), or no limit at all
(market orders), how much PnL is gained when the book is re-cleared against the real R2 day-ahead curves?

## Design
- Days/hours: 331 R2 test days 2025-10-01..2026-08-27 x 24 h (`cleanroom_vs_prod/out/joined_hourly.parquet`).
- S-hat: (S1) prod `prod_S_final`, (S2) prod `prod_s_struct`. D-hat variants: (a) `prod_dhat` (raw, as the clean-room comparison defines it),
  (a2) sensitivity: `prod_dhat` + production's D-hat bias store (`dbias` in prod_extras1, 0 if missing), (b) `cr_da_pred`, (c) market order, same total q, no limit.
- Book = bot/strategy_v2rs.ladder as in production: n=10 orders/side, floor -500, cap 1200 (R2 `order_constraints`), K_REAL 0.0195, BETA 1,
  q=min(cap,|S|/(2 K_REAL)), FRAC 0.5, half the tranches OFF=20 more aggressive (WEAK_OFF=10 if |S|<13), side=sign(S); the limit rule is replicated
  in `reclear.py` (bot/ is not imported or edited). Caps 60 and 180 MW.
- Re-clear: real R2 curves (`cleanroom/data/r2/day_ahead_curves.parquet`) with all tranches inserted at once; marginal tranches pro rata
  (generalisation of `bot/impact.clear_with_order`; validated equal to it for single orders in `validate.txt`).
- Own book removal: our own limits are not identifiable in the curves; only our net filled MW per hour is known (`own_positions.parquet`).
  Primary: remove that net MW from the curve (buy: demand at prices <= DA; sell: supply at prices >= DA, then monotone repair that pushes
  the removal to the outer side), i.e. as if our order limits sat at the clearing price or beyond. Limitation: unfilled own orders remain in the curve
  and the removal point is an assumption. Sensitivity: curves as-is (own book left in). Residual check: re-inserting the removed fill as a market order must reproduce DA (reported).
- PnL (EUR/h) = sgn * filled * (realised - newDA) - K * filled^2, realised = da + spread (settlement as observed; it embeds our actual
  historical position's effect, not the hypothetical's, hence the K term), K in {0.0087, 0.02, 0.028, 0.066}. Daily PnL = sum over 24 h.
- Stats: EUR/day, paired daily Newey-West (7 lags) t of (b)-(a) and (c)-(a), months +/-, mean with 5 best days removed, fill rate = filled MW / ordered MW
  (and share of hours with any fill).

## Decision rule (fixed now)
Clean-room D-hat (or market) replaces production's D-hat for limits only if, for S1 (the production S-hat), at both caps and at ALL four K:
  delta > 0 with NW t >= 2.5, drop-top-5 mean delta > 0, and months positive >= 8 of 11.
If delta > 0 but t in [2, 2.5) or it fails at some K: HOLD (report only). Otherwise KILL. Results under own-book removal are the primary;
as-is curves are only a sensitivity. Caveat to be stated either way: R2 results here are history-style evidence, and the test period was already used in clean-room diagnostics.

---
# Results (VM run, 254k book re-clears; files in `out/`: results.csv, fill_rates.csv, stdout.txt, validate.txt)

Validation: 1920 random single-order checks vs `bot/impact.clear_with_order`, 0 mismatches. Own-book removal: 75.5% of hours had a nonzero own net
position; re-inserting the removed fill at DA reproduces DA (max |err| 0.15, mean 0.00). Unfilled own orders stay in the curves (limitation).
Hypothetical books move DA only ~0.05-0.13 EUR/MWh on average (deep curves), so PnL differences come from fill selection, not price impact.

EUR/day, own-book-removed curves, S1 = prod s_final (fills: a 76% of ordered MW, b 96%, c 100%; same at 60 and 180):

| cap | K | a prod D | a2 prod D+bias | b clean-room | c market | b-a (t, mo+/-, drop5) | c-a (t, mo+/-, drop5) |
|---|---|---|---|---|---|---|---|
| 60 | .0087 | 3314 | 2534 | 3675 | 3574 | +360 (0.4, 5/6, -518) | +260 (0.3, 6/5, -622) |
| 60 | .02 | 2650 | 1847 | 2813 | 2660 | +163 (0.2, 5/6, -711) | +10 (0.0, 5/6, -868) |
| 60 | .028 | 2180 | 1361 | 2203 | 2013 | +23 (0.0, 5/6, -848) | -167 (-0.2, 5/6, -1042) |
| 60 | .066 | -53 | -950 | -696 | -1060 | -642 (-0.8, 4/7, -1500) | -1007 (-1.2, 4/7, -1868) |
| 180 | .0087 | 5123 | 3215 | 5297 | 4451 | +175 (0.1, 6/5, -2099) | -672 (-0.3, 6/5, -2984) |
| 180 | .02 | -90 | -2165 | -1406 | -2690 | -1316 (-0.6, 4/7, -3562) | -2600 (-1.2, 5/6, -4888) |
| 180 | .028 | -3781 | -5974 | -6152 | -7746 | -2372 (-1.1, 3/8, -4597) | -3966 (-1.8, 5/6, -6235) |
| 180 | .066 | -21311 | -24067 | -28696 | -31762 | -7385 (-3.6, 2/9, -9515) | -10452 (-4.9, 1/10, -12635) |

S2 = prod s_struct (cleaner S-hat) is much better in level (60 MW K .02: a 5718, b 6999, c 6872; 180 MW K .02: 9418 / 11216 / 10237) and b-a is
+1281 (t 1.3) at 60 and +1798 (t 0.7) at 180 at K .02, positive at K<=.028 for 60 MW, negative at K .066 / 180 MW. As-is-curve sensitivity: same signs
(b-a at 60 MW S1 K .0087 +389, t 0.5). Full tables incl. a2 and c-b in `out/results.csv`.

## Decision (pre-registered rule)
KILL for the swap as specified: no cell reaches t >= 2.5 (S1, a baseline), drop-top-5 is negative in every S1 cell, and delta turns negative at K >= .02 at 180 MW.
Why: total q = min(cap, |S|/(2 K_REAL)) is sized by S-hat alone (cap binds), so D-hat only changes fill rate (76% -> 96% -> 100%); extra fills of a
mis-sized, near-zero-edge book cost K q^2 and gain little. Against production as it really runs (a2 = D-hat + bias store), clean-room D-hat is +1141/+966/+842 EUR/day
at 60 MW (K .0087/.02/.028; t 1.8/1.5/1.3, drop-5 still > 0) and +2083 at 180 MW at K .0087 (t 1.3): a weak HOLD signal, mostly from replacing the bias-corrected D-hat that itself hurts
(a2 < a by 800-2000). Caveats: realised price is the historical settlement (embeds our actual position), test period was already used for clean-room diagnostics, own-book removal is approximate.
