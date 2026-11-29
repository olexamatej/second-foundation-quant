# opp180_synth — adversarial synthesis of the 8 opp180 analysts

Data cutoff: data/opp180_night/hourly.parquet to 2027-06-28 (krejzac components, VM-matched); gate solar forecasts from
research/opp180_ourpnl/cache (VM r3 by month, to 2027-06-30) + data/live180_incr r2 CSVs. No game API, nothing in bot/.

## Leak review (code read)
- opp180_ourpnl solar fade: base = shift(2).rolling(14) per hour (D-15..D-2); D forecast = brief `forecasters_mw`, which the
  VM pairs with `da_weights`/`da_view_mw` (the auction's gate view). Gate-legal. Placebo D-7 null.
- res14 (dachg/night): residual shape shift(2).rolling(14); own-PnL gate built from day-d PnL then shift(2). Gate-legal.
  Needs D-2 realised fundamentals at the gate (decomposition), and krejzac component coefficients are fixed, not refit.
- Caution: VM provenance shows r3 June live book was `jump60-njump30`, not 80/40. All jump attribution in May-Jun is at
  60/30; 80/40 tails scale ~1.33x (06-08 jump leg -60.7k -> ~-81k).

## overlap.py — do solar fade and res14 stack?
Increment on realised net, K 0.0195 (out_overlap.txt):

| period | solar fade | res14 c2 L56 | both | both ex-top-5 | corr daily |
|---|---|---|---|---|---|
| r2 | +1531 (t 4.08) | -5 (t -0.04) | +1525 (t 3.66) | +1087 | +0.21 |
| r3 | +1516 (t 2.57) | +2255 (t 4.30) | +3767 (t 4.83) | +2847 | -0.02 |
| May-Jun | +2532 (t 1.87) | +2963 (t 3.00) | +5486 (t 3.20) | +2508 | +0.06 |

Independent bets (hourly position corr <= 0.07); K 0.03 within 3%. Linear proxy, no curve re-clear.
