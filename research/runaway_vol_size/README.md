# runaway_vol_size: do EQF and Meow size up on volatile days? (Step 1 only: KILL)

Research only. No game API calls, no SSH, nothing under bot/ was touched, no live change.
Data: `data/lead180_runaway` (Lufy VM API only), 300 days from 2026-11-23 to 2027-09-18. The script is `step1.py` and its output is `out_step1.txt`.
The runaway window is >= 2027-05-15 (127 days). "Pre" is the 173 days before that.

## Method
Day-level gate-legal volatility proxies:
- D-1 DA mean and D-1 DA range (both known at the D gate).
- Trailing 14-day mean |spread| at lag >= 2.
- Provider disagreement: the std of the forecasts across providers, times |spread_per_mw|, for wind, solar and load, plus their sum.
- Solar da_view level, and a May-Aug flag.
- Same-day realised mean |spread| (`oracle_abs`). This one is not gate-legal and serves only as a reference.

Team targets:
- Day PnL.
- |PnL|.
- |implied flat MW| = |pnl / sum_spread|, on days where |sum_spread| is above the median, clipped at 250.
- A size proxy: |pnl| / (24 · mean|spread|).

Statistics: Spearman correlations by window. Walk-forward OOS R2 of day PnL on the 7 gate-legal proxies, using expanding OLS after 60 warm-up days.

## Results
- **The size proxies do not track gate-legal volatility.** For EQF and Meow, |rho| <= 0.12 for every proxy in the runaway window. Implied |MW| vs trailing |s|: EQF +0.23, Meow -0.23 (opposite signs). EQF vs provider wind spread: -0.20, so EQF sizes *down* there. With n=127 the se is about 0.09, so these values look like noise.
- **Gate-legal proxies predict little day PnL.** The best runaway-window rho is EQF vs `summer` at +0.24, which is simply June itself. EQF vs prov_wind is +0.15. Meow's rho is <= 0.15 for every proxy.
- **Walk-forward OOS R2 of day PnL is negative for every team:**
  - EQF: -0.086 overall, -0.036 in the runaway window.
  - Meow: -0.053 overall, -0.040 in the runaway window.
  - Us: -0.040.
- **The leaders do make money on days that turn out volatile.** In the runaway window, corr(pnl, same-day realised |s|) is EQF +0.21 and Meow +0.25 (us +0.11). Before the window it was -0.05 and +0.11. Their size proxy on those days is flat (rho 0.12 and 0.01), so this is **direction skill on big days, not sizing**. It points back to the wind-surprise and fundamentals angles, not to volatility.
- Side note (our book): our implied |MW| is lower in summer (rho -0.41 in the runaway window) and lower at high solar levels (-0.24). That is the S_hat conviction sizing at work. Neither leader shows this pattern.

## Verdict
**KILL** at Step 1. Volatility or conviction sizing explains essentially none of the EQF/Meow edge: OOS R2 < 0 and no proxy has |rho| > 0.25 against their size.
Per the fast-feedback rule, no Step 2 increment test was run.
