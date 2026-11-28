---
name: sf-setup
description: "Set up a new problem: scorer parity to the cent, a valid submit, MDE, oracle ceiling waterfall and ranked levers. Use when writing a problem adapter or before the first real model."
---

# sf-setup

Before the first real model, verify that the measurement is right, find the ceiling, and rank which levers move PnL. Silent measurement bugs cost us 10–15%. Data questions (columns, as-of, regimes) belong to `sf-discover`.

## 1. Mechanics (exit: cent parity, blind scorer match, one valid submit, `SETUP_DECISIONS.md` decided)
- Decide every `SETUP_DECISIONS.md` item from the organisers' rules first: the metric and as-of set the adapter and which gate checks bind (G1–G3), before any run is gated.
- `selfcheck --problem <p>` must PASS. Put the organisers' example PnL to the cent into the adapter's `selfcheck()`, and their file format into `write_submission()`. If it is off by 1 cent, the scorer is wrong; stop.
- **A/A test.** Run `eval` of `naive` twice on dev, the second with `--baseline <first_id>`; the gate must say `IDENTICAL`. Anything else means unseeded randomness or state carried between runs, and every later gate would measure it. For a stochastic model, the Δ between two seeds is the noise floor; a gain below it is not real.
- `feature_cols` = every column known at gate closure. The causality probe treats every other numeric column as unknown, so a missing one fails as a false leak; an extra one hides a real leak.
- For a bidding or trading problem, the strategy returns actions (bid, volume, 0 = abstain) instead of a forecast alone. Otherwise the L1/L2 split below collapses and abstain/sizing are inexpressible. For pure forecasting, `act` is identity.
- **Adapter boundaries.** Every fold starts fresh. In a simulator, rebuild the book, set `inventory=0` and run a warm-up whose PnL is not counted; never slice one continuous run. In ML, leave a purge gap ≥ the label horizon and fit scalers and encoders on train only. The causality probe catches reads of future data, not state carried across folds.
- Submit something valid end-to-end before the first real model. Wire `load_submission_split` (organisers' test file, target as NaN) and `write_submission`, then run `eval` and `freeze` of `naive`; `freeze` must print `refit on all labelled data`.
- **Blind scorer.** Spawn one subagent with only the organisers' rules and example, never our `score()`. It writes its own PnL function in `/tmp` and scores the dev predictions of that `naive` run (`y_pred`, `timestamps` in `runs/artifacts/<run_id>.json`) against the raw data. Its total must match our run to the cent. A mismatch means one of the two readings of the rules is wrong; find which before the first real model.

## 2. Ceiling (exit: MDE + L0/L1/L1+noise/L2 in FINDINGS)
For more aspects than signal and execution (true regime, true tail event, relaxed cap or fee), use `docs/PROMPTS.md` Prompt 3.
- Run the ladder on dev from `zero` to `naive` to the simplest model. Read MDE from the gated eval; a true gain below it usually reads as NOISE.
- Oracle waterfall: `uv run sf-harness waterfall --from <L0_run_id>` (dev only; oracle rows are off the leaderboard and `tried #N`). Split the strategy into `signal` + `act` (`sf_harness/strategies/template.py`) so L1 keeps our execution. One call runs every row below and prints Δ, t and share of the ceiling:

  | Level | Run | Gap means |
  |---|---|---|
  | L0 ours | our params | |
  | L1 perfect signal, our `act` | `oracle_signal: true` | L1 − L0 = **signal** loss → work on the forecast |
  | L1+noise | the best forecast at our signal RMSE: truth + iid noise, shrunk to the mean (`--noise-sd` overrides) | ≈ L0 → only a lower RMSE pays; well above L0 → same accuracy, better shaped errors pay (bias, calibration, which periods carry the error) |
  | level vs shape | truth + one level shift per period (`day_shift_sd`) | ≈ L1 → period-level error is free; the loss is in the within-period shape |
  | L2 perfect actions | adapter extra `oracle_PnL` | L2 − L1 = **execution** loss → bidding, sizing, abstain |
  | aspect | `--aspect module:Class`, an `ORACLE = True` copy that swaps one input for the truth | share < 5% → **BAN**: stop work there |

  Before our own strategy exists, running `zero`, `naive`, and `oracle` (truth used as the action) gives the first ceiling in minutes.
- If a dev eval takes over 60 s, fix speed now.

## 3. Levers (exit: ranked list with Δ and t)
- Each candidate mechanic = one flag, all in one `ablate`. Rank by Δ/MDE, not by gut. Then loop with `sf-experiment`.
- Bidding priors: MAE ≠ PnL; bid on `E[V | C ≤ b]`, not `E[V]`; `zero` (abstain) is a real baseline; size by predicted σ. Predict the spread with quantiles (pinball loss, α = 0.1/0.5/0.9); the 80% band must cover ≈ 80% on dev, otherwise widen it with conformal calibration. Use a 3–5 step price ladder rather than one bid.
- Energy features: residual load = demand − wind − solar; hinges `max(0, x − c)` for merit-order spikes; ramps `x[t] − x[t−1]`; Fourier terms for one period and one week.
- Forecast priors (unmeasured): one model per hour of day, arcsinh for spiky targets, lags d-1/2/7 + dow, blend a short and a long training window.

**Reply:** parity OK · MDE · L0/L1/L1+noise/L2 · "loss is in {signal | execution | level | shape}" · top 3 levers with Δ and t.
