# Skill: explore (new data, first ~2 h)

Goal: know **the measurement is right**, **where the ceiling is** and **which levers move PnL** before the first real model. Silent measurement bugs cost us 10–15%.

## 1. Mechanics first (exit: cent parity + one valid submit)
- `selfcheck` PASS, then reproduce the organisers' example PnL **to the cent**. Off by 1 cent → the scorer is wrong; stop.
- Adapter: the strategy returns **actions** (bid, volume, 0 = abstain), not just a forecast. Otherwise the L1/L2 split below collapses and abstain/sizing are inexpressible.
- Submit something valid end-to-end (`naive`) within the first hour.
- As-of audit per column: known at gate closure? Forecasts for `d` OK, actuals only to `d-1`. The causality probe runs on every new code path.
- Adapter boundaries: every fold starts fresh. In a simulator, rebuild the book, set `inventory=0` and run a warm-up whose PnL is not counted; never slice one continuous run. In ML, leave a purge gap ≥ the label horizon and fit scalers and encoders on train only. The probe catches reads of future data but not state carried across folds.

## 2. Data + ceiling (exit: MDE, L0/L1/L2/L1n in FINDINGS)
- `discover --problem <p>` → `DISCOVERY.md`: spike/negative share, ACF 24/168 (strong → `naive` is strong), features with |corr| > 0.3.
- Ladder on search: `zero` → `naive` → simplest model. Read **MDE** from the gated eval: gains below it are invisible here.
- Oracle waterfall with the built-in `oracle` (search only, auto-excluded from leaderboard and `tried #N`):

  | Run | Gap means |
  |---|---|
  | `oracle` (L1) vs ours (L0) | **signal** loss → work on the forecast |
  | L2 (perfect actions, write per problem) vs L1 | **execution** loss → bidding/sizing |
  | `oracle --params '{"noise_sd": <our MAE>}'` (L1n) | realistic ceiling; L1n ≈ L0 → forecast barely matters |
  | `oracle --params '{"day_shift_sd": <our MAE>}'` | level vs shape: battery dry run, level cost 0, hourly noise 15% |
- Synthetic data: one person reverse-engineers the generator (period, regime switch, distribution), hard cap 90 min.
- Search eval > 60 s → fix speed now.

## 3. Lever sensitivity (exit: ranked list of levers with Δ and t)
- Each candidate mechanic = one flag, all in one `ablate`. Rank by Δ/MDE, not by gut.
- Bidding priors: MAE ≠ PnL; bid on `E[V | C ≤ b]`, not `E[V]`; `zero` (abstain) is a real baseline; size by predicted σ. Predict the spread with quantiles (pinball loss, α = 0.1/0.5/0.9); the 80% band must cover ≈ 80% on search, otherwise widen it with conformal calibration. Use a 3–5 step price ladder rather than one bid.
- Energy features: residual load = demand − wind − solar; hinges `max(0, x − c)` for merit-order spikes; ramps `x[t] − x[t−1]`; Fourier terms for periods 24 and 168.
- EPF priors (literature, unmeasured): per-hour models, arcsinh, lags d-1/2/3/7 + dow, net load, short + long window blend. Pure GBDT often loses to LEAR.

Output → FINDINGS.md: parity OK · MDE · L0/L1/L2/L1n · "loss is in {signal|execution|shape|level}" · top 3 levers.
