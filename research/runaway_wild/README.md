# runaway_wild: open search for a "sudden runaway" mechanism behind EQF and Meow (KILL)

Data: the shared Lufy VM dataset `data/lead180_runaway/` (r3 days 2026-11-23..2027-09-18, 300 days). "Pre" means before 2027-05-15 and "late" means from 2027-05-15 on.
The analysis was run inline (read-only). No candidate was built, because Step 1 found no signal.

## Step 1 evidence
1. **Rule, data or feature change.** None of the ~82 VM r3 columns changes across months: `order_constraints.*` (180 MW buy/sell, 10 orders per side, cap 1200, floor -500), `capacity_phase_mw`, `oracle.cap_mw`, the provider `da_weights` ([0.664, 0.212, 0.054, 0.07] for wind, constant), `spread_per_mw` (wind -0.0191, solar -0.0195, load 0.0211, constant), `history_revision` = 0 and `diagnostic_nowcast` (forecaster_deviation_v1, flagged not a bot signal). There are no new columns or endpoints with a first date near late May. `first_seen_utc` holds only the pull date.
2. **Regime switch.** Spread std by month stays flat (57-74, no break). Only the DA level falls, from about 62 to about 37-40 EUR/MWh from May on, while the solar component std rises from 45 to 50-58. This is seasonal. Day-sum spread: mean +17.8 pre vs -43.2 late, std 1058 vs 976. Share of negative days: 0.47 vs 0.54. Lag-2/3/7 autocorrelation is 0.03/0.07/0.12 pre and 0.05/0.05/-0.07 late, so there is no new persistence to exploit.
3. **Limit-price tricks** (orders that fill only at favourable DA). Hourly corr(spread, DA_d - DA_{d-1}) is -0.03 pre and +0.03 late. Corr(spread, residual of DA on forecast net load, thermal and hour) is -0.05 pre and +0.02 late. The DA level carries no information about the spread, so price-conditional fills cannot earn an edge. Corr(spread, VM nowcast) is -0.07 pre and -0.01 late.
4. **Predictable rivals.** Corr of EQF/Meow day PnL with lag-2 field mean PnL: +0.04/-0.02 pre and +0.14/+0.14 late. With their own lag-2 PnL: -0.04/-0.05 pre and +0.12/+0.01 late. Same-day corr with the field is about 0.5 (a common fundamental factor: they trade the same forecast errors, not one another).
5. **Decisive test.** Walk-forward expanding OLS of day PnL on all gate-legal features from this angle (dDA, D-1 DA, forecast net load, thermal, field/EQF/Meow lag-2 PnL, lag-2 day spread), scored on the late window against the expanding mean. OOS R2 is **EQF -0.012 and Meow -0.047**.

What does track their late PnL is the ex-post component mix: corr with the day solar component +0.35 (EQF) and +0.44 (Meow), and with the wind component -0.24 (EQF). These are forecast-error angles, which belong to the other threads, not to this one.

## Verdict
KILL. No rule or feature change, no spread-regime break, no limit-price edge and no rival predictability explains the runaway. No increment was tested.
