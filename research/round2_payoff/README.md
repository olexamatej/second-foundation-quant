# Round 2 conditional execution payoff

## Preregistration

Round 2 starts on 2025-07-31 UTC, when the captured briefs first permit 60 MW per side and ten orders per side and product. Use July 31 through August 31 for discovery and initial warmup. Score settled, matched captured rounds from September 1 UTC through the exclusive 2026-07-15 cutoff. Before each decision, join prior opening features to the outcomes visible in that gate's settlement history. The policy fits again at every gate. No outcome in the scored window is used to choose the model recipe.

The hypothesis is that selecting side, limit and volume from expected **executed** payoff captures the relationship between the spread and fill better than selecting side from an unconditional spread estimate. Use regularized ridge estimates of per-MWh payoff and fill probability for a fixed grid of limit prices. An unfilled order contributes zero to both. Features use UTC hour and weekend, opening provider medians and ranges, and announced thermal capacity minus median forecast net load. Size at a fixed combined impact coefficient of 0.02 EUR/MWh per MW and submit the best positive-value order for each hour. The anticipated lift is at least one paired minimum detectable effect across weekday and weekend, with more opportunity on weekdays.

Use a perfect-execution oracle on the same action grid first. Drop the hypothesis if the ceiling is marked BAN. Validate flag-off parity against the copied incumbent and require prefix invariance for both policies. KEEP for dev requires a passing paired gate, no WORSE or NOISE tag, and the expected regime pattern. KILL this recipe on WORSE, NOISE or a failed dev gate. HOLD a gate pass concentrated outside the predicted regime. The primary gate uses recorded clearing prices for a common fill proxy.

Shipping additionally requires the independent 2023-07 through 2024-12 history sign check after freezing the recipe, fresh curve re-clearing with `bot.impact.clear_with_order`, paired Newey-West t of at least 2.5, positive combined deltas under all three repository impact coefficients (0.0087, 0.02 and 0.028 EUR/MWh per MW), and a positive delta after dropping the five best days. Report the count of positive and negative months and the coverage of the 60 MW and 180 MW regimes. No deployment is part of this study.

## As-of inputs

| Input | Availability |
| --- | --- |
| UTC delivery calendar, products and ends, simulated gate, limits | Current opening brief |
| Provider load, wind and solar forecasts, installed renewables, announced thermal capacity | Current opening brief, aggregated to hour with missing values preserved |
| Prior day-ahead prices and spreads | Round 2 releases observed by the current brief's wall-clock capture time, for hours that have ended by its simulated gate |
| Current day-ahead price, realised settlement, spread and volume | Outcomes. The first two enter scoring only. Prior observations can enter the policy after release. |
| Realised fundamentals, own PnL or fills and day-ahead curves | After settlement. Curves are for the shipping check. |
| Separate forecast revisions, notices and fuel quotes | Outside the captured brief and unused in this replay. |

The benchmark is the VM selector and its existing frozen-model recipe, including its pre-existing archive-trained coefficients. Its replay gate history, state warmup and state updates use the same Round 2 capture as the candidate. The comparator does not use persisted live telemetry or offline drift seeds. Only the benchmark has the archive dependency.

## Replay setup

Run the study from a research directory on the evaluator with the snapshotted active `bot/`, the repository harness and organizer client, and read access to the incumbent's frozen model archive. Set `SF_MARKET_DB` to a pinned snapshot of the live market index. Use the same snapshot for each command. The parent research job used the VM selector with SHA-256 `5cc93927224237a6a0db6cab53f55d69080b41295b70d422771de019eb163de4`.

```bash
runner=(python -m research.round2_payoff.study)
problem=round2_captured
base=research.round2_payoff.study:Incumbent
trial=research.round2_payoff.study:PairedPolicy
"${runner[@]}" eval --problem "$problem" --strategy "$base" --causality-check --note round2-incumbent
"${runner[@]}" eval --problem "$problem" --strategy "$trial" --baseline "$base_run" --causality-check --note round2-payoff-flag-off
"${runner[@]}" waterfall --from "$base_run" --aspect research.round2_payoff.study:PerfectExecution
"${runner[@]}" eval --problem "$problem" --strategy "$trial" --baseline "$base_run" --causality-check --note round2-conditional-execution-payoff --params '{"fit_execution_payoff":true}'
"${runner[@]}" diagnose "$base_run" "$trial_run"
```

The incumbent uses neutral trailing-spread features at cold start until Round 2 settlements arrive. Both policies passed a temporary prefix audit because the stock numeric perturbation leaves the object-valued `Gate` column intact. The evaluation source SHA-256 was `93e842bfe49f1fd0badbe9a1ca63599c056e82467071f559b4f788c59d4f736d`, which included the temporary audit helper. Scoring labels weekdays and weekends. All products use a full UTC day. Missing delivery days remain gaps in the panel.

## Results

The 2025-07-31 to 2025-08-31 discovery and warmup window covered 32 days. The primary dev comparison scored 86 matched settled 60 MW days spanning 2025-09-01 to 2026-07-14 UTC. Both primary summaries share fingerprint `9d7e6e2a0cec58d8` and the same ordered delivery days. PnL uses captured clearing prices, with no counterfactual auction re-clearing or separate live forecast and outage feeds.

| VM harness run | Mean EUR/day | Total EUR |
| --- | ---: | ---: |
| Incumbent `20261129T020002Z_dev_round2_incumbent_9b6682` | +2,501.18 | +215,101.73 |
| Flag off `20261129T020014Z_dev_round2_direct_payoff_36bafc` | +2,501.18 | +215,101.73 |
| Conditional payoff `20261129T020037Z_dev_round2_direct_payoff_d38aa4` | −1,885.49 | −162,152.15 |
| Perfect execution `20261129T020035Z_dev_round2_perfect_execution_125462` | +58,297.89 | +5,013,618.34 |

The oracle's baseline was `20261129T020025Z_dev_round2_incumbent_b650a2`, which replicated the primary incumbent score. Both primary runs passed the harness causality probe and the independent prefix audit. The flag-off comparison was identical for each delivery day.

```text
GATE[dev]: FAIL vs 20261129T020002Z_dev_round2_incumbent_9b6682 | raw_Δ=-4386.6730 | trimmed_Δ=-3298.0399 | boot_p5=-13531.3206 | DM(lag=3) p=0.4334 | risk_adj_Δ=-5622.5593 | tail_Δ=+74468.5570 | cvar_ok=False(info)
VERDICT: t=-0.79 vs req=1.66 (deflate n=1) | shrink_Δ=-10909.6825 (tried #2) | MDE=13866.8367  <- NOISE: t below required, do not chase
```

**KILL** the preregistered recipe. Monthly paired totals were positive in 2025-11 and 2026-06 and negative in 2025-09, 2025-10 and 2026-07. The curve re-clearing, impact sensitivity and separate historical sign check were reserved for a policy that cleared dev. The capture contained the 60 MW regime only.

The paired diagnosis localized the loss to weekends. Mean Δ was +€401.80 on weekdays and −€16,756.90 on weekends. The first and second chronological halves had opposite signs, and Δ after removing the five best days was −€12,245.48/day.
