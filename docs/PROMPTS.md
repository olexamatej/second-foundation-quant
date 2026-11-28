# PROMPTS.md — Copy-Paste Agent Prompts

Use these prompts directly with coding/research agents to run thorough raw-data analysis, build the analysis UI, rank bottlenecks via aspect oracles, and break agent anchoring or conservatism.

---

## Prompt 1 — Raw Data Forensics (Parallel Specialists)

*Works for BOTH real exchange data and synthetic/simulated competitions. Adapt folders to the dataset.*

```text
You are the [ROLE: e.g. dynamics_regimes | microstructure_flow | cross_asset_structure | anomalies_audit] forensics specialist.
Read `AGENTS.md`, `docs/ANALYSIS_TEMPLATE.md`, and `FINDINGS.md` first. Strictly NO strategy coding yet.

Goal: Execute the applicable modules of `docs/ANALYSIS_TEMPLATE.md` (Part A) inside `research/forensics/[YOUR_FOLDER]/`, write `AGENT_REPORT.md` + chart-ready JSON/CSV tables (exact numbers, sample sizes, p-values/t-stats), write only inside your folder, and end your reply with at most three hypotheses (`mechanism · expected Δ · regime`) for the lead to append to `FINDINGS.md`; every other fact stays in your README.

Mandatory checks:
0. Load data only through `problem.load_split("dev")` (its `train_df` + `test_df` are train + dev); never open `data/` directly or read, slice or plot select or holdout rows (AGENTS.md rule 1).
1. Inspect raw data at finest available resolution (do NOT start by aggregating to coarse bars).
2. Explicitly test BOTH hypotheses without bias (Real-vs-Synthetic Branch Gate):
   - Are there clean structural/bot/participant patterns (exact timing clocks, size spikes, depth shelves, iceberg refills <20ms after full fills, liquidity droughts before jumps, exact structural/cross-asset parity)?
   - Or is this noisy real-market / live multi-agent flow?
   REPORT HONESTLY. If no deterministic bot/generator artifacts exist, state it clearly so we pivot immediately instead of hunting phantoms.
3. Cover horizon structure (Vol Signature, Variance Ratio, Multi-scale ACF), Jumps vs. Regimes (Manhattan rolling-σ + spread/depth/activity), Event-aligned precursors around top 20–50 moves, Impact decay G(τ) & latency survival, Execution physics (FIFO/markouts/cancel-race if LOB), or Lead-Lag / PCA / Parity (if multi-asset/derivatives).
4. Finish with `research/forensics/[YOUR_FOLDER]/README.md`: verified facts, null findings (proved absent), and concrete trading/modeling implications.
```

---

## Prompt 2 — Build the Analysis Interface (MVP HTML or Full Dashboard)

```text
Read `docs/ANALYSIS_TEMPLATE.md` (Parts A, B, and C) and `FINDINGS.md`.

Build a fast, read-only local analysis interface over our dataset(s) and run results (read through `sf-harness ledger`, `leaderboard` and `diagnose`, never by listing `runs/`). Load data only through `problem.load_split("dev")` (its `train_df` + `test_df` are train + dev); never open `data/` directly or read, slice or plot select or holdout rows (AGENTS.md rule 1).
- Follow the exact Dual-Output contract: precompute cached JSON/NPZ/Parquet artifacts + compact `AGENT_REPORT.md` so both humans and agents inspect identical numbers.
- Implement every applicable view from Part B of `docs/ANALYSIS_TEMPLATE.md`:
  1. Overview & Auto-Anomaly Badges (with Branch Gate verdict)
  2. Synced "Manhattan" Market Timeline (Price + Rolling-σ + Spread/Depth + Activity + Regimes/Jumps)
  3. Horizon & Dynamics (Vol Signature, Variance Ratio, Multi-scale ACF, Impact Decay G(τ), Latency Decay)
  4. Anomaly/Bot Hunter (if LOB/ticks) OR Cross-Asset Lead-Lag / Parity Matrix (if multi-asset/derivatives)
  5. Execution Physics (FIFO queue fills, conditional maker markouts, cancel-race curve / fee breakeven)
  6. Strategy Diagnostics (PnL Decomposition `Net = Entry/Spread + Carry - Fees - Penalty`, Inventory + limits + histogram, Markout-by-horizon split by maker/taker/send-site, order outcomes & lifetimes)
  7. Regime Scorecard & Click-to-Microscope (bounded raw event replay around any jump or worst-losing window with `+latency` action arrows!)
  8. Oracle Headroom Waterfall, Pareto Frontier & Leave-One-Out Ablation
  9. Dataset / Run Diff
- [Choose: "Build Option 1 (fast self-contained Plotly HTML scripts `tools/forensics_report.py` + `tools/run_report.py`)" OR "Upgrade our React + ECharts + Flask dashboard per `$KB/second-foundation/05-frontend-upgrade-plan.md` (KB: see `README.md`)"].
- Verify exact PnL accounting identity (`spread_capture + carry - fees - penalty + terminal == final_pnl`) and benchmark build runtime.
```

---

## Prompt 3 — PnL Decomposition & Aspect-by-Aspect Oracle Headroom

```text
Read `AGENTS.md`, `FINDINGS.md`, `.agents/skills/sf-setup/SKILL.md` (step 2, Ceiling), and the KB page `wiki/analyses/oracle-headroom-methodology.md` (`python3 "$KB/kb.py" read ...`, see `README.md`).

Take our current best causal baseline (`[BASELINE_RUN_ID]`). The harness has two built-in oracle runs, both dev only, without the causality probe and off the leaderboard: `oracle` (truth as the action) and `oracle_signal: true` (truth as our signal, optionally with `noise_sd`); `sf-harness waterfall --from <baseline_run_id>` runs them as one ranked table (L1, L1+noise, level vs shape, L2). Any other truth-reading aspect (true regime, true tail event, true move at horizon `h`) is a throwaway copy of the baseline under `sf_harness/strategies/` with the class attribute `ORACLE = True`, which makes it an oracle run too; add each with `--aspect sf_harness.strategies.<module>:<Class>` (it runs with the baseline's params and is flagged BAN below 5% of the ceiling). A relaxed cap, penalty or fee lives in the adapter's `score()`, not in a strategy: compute it under `research/oracles/`, label it `RETROSPECTIVE` (never a run claim), and if it matters, ask Eval to add it to the adapter. The decomposition must sum to the baseline's mean in `sf-harness ledger`.

Deliver two tables in `research/oracles/HEADROOM.md` (with the run ids, and `RETROSPECTIVE` on research-only rows) and append the top-ranked aspects as `HYPOTHESIS` entries to `FINDINGS.md`:
1. **Exact PnL Decomposition:** `Net = Entry/Spread + Holding Carry - Fees - Penalties + Terminal`, split by natural regimes, action/send-site, maker/taker, plus the top 5 worst losing windows/events.
2. **Single-Aspect Oracle Table:** Swap ONE input at a time on the baseline with offline truth (keeping execution, latency, and costs realistic):
   - True current level / fair value
   - True future move across 4–5 horizons `h` (identifies optimal holding horizon!)
   - True short-term drift / velocity only
   - True regime label
   - True tail event / jump / auction outcome
   - Relaxed position cap / zero penalty / zero latency / zero fee (bottleneck check)

Rank by `+Δ` and explicitly mark components with `<5%` headroom so we BAN further time spent on them.
```

---

## Prompt 4 — Orthogonal Brainstorm + Clean-Slate Wildcard (Anti-Anchoring)

### Variant A — Domain Specialist
```text
Read `AGENTS.md`, `FINDINGS.md`, `docs/IDEA_MENU.md`, and `research/oracles/HEADROOM.md`.
You own ONLY the `[SCOPE: e.g. state_estimator | tail_events_and_sizing | volatile_regime | calm_queue | cross_asset | target_engineering | execution_costs]` lane.

Rules:
1. Do NOT propose ±10% tweaks to existing thresholds. Pick high-leverage structural ideas from `docs/IDEA_MENU.md` matched to our biggest measured headroom.
2. If a mechanism is an irreducible coupled package (e.g., armed condition + confirmation + sizing + fast dedicated exit), design and test the COMPLETE package together.
3. Implement behind one flag per mechanic in `DEFAULTS` (all off prints `[IDENTICAL]`), run each through `sf-experiment`, and report regime-split PnL (`diagnose`), worst event, reversal/placebo check, and `perturb` stability.
```

### Variant B — Clean-Slate Wildcard (ZERO Incumbent Code!)
```text
You are our Clean-Slate Wildcard architect. Do NOT read our existing strategy code (`sf_harness/strategies/*`, except `template.py`, the skeleton to copy).
Read ONLY:
1. `AGENTS.md` (rules), `TODO.md` and `sf_harness/problems/<problem>.py` (costs, constraints, objective)
2. `FINDINGS.md` and `research/forensics/*/README.md` (verified data facts)
3. `research/oracles/HEADROOM.md` (measured headroom)
4. `docs/IDEA_MENU.md`

If we started from scratch right now with zero legacy code, what is the cleanest, structurally strongest strategy architecture for this exact market and objective?
Prototype it as a new file `sf_harness/strategies/<idea>.py`, gate it against Exploit's clean core without overlays (`sf-harness eval --zone dev --baseline <clean_core_run_id>`), and report where it beats or complements the incumbent.
```

---

## Prompt 5 — Anti-Plateau & Anti-Conservatism Red-Team Push

```text
Stop tuning existing parameters. Red-team our current strategy (`[FILE]`) ruthlessly:

1. **Structural mismatch:** Compare our code against `FINDINGS.md` and `docs/IDEA_MENU.md`. What signal or constraint are we distorting by averaging, ignoring, or reacting to too late?
2. **Payoff & constraint math:** Re-read exact fee, penalty, headroom, and scoring code. Are we treating a soft penalty as a hard wall, leaving headroom unused, or trading a negative-EV regime? Compute exact break-even EV (`gross_edge - penalty - exit_slippage`) numerically — do NOT reject bold ideas qualitatively!
3. **Worst-loss microscope:** Inspect the 5 worst losing windows/trades at finest resolution. What exact mechanical sequence caused each loss?
4. Prototype 2 structurally distinct fixes (not threshold nudges) and test the highest-EV one through `sf-experiment` (one flag, all off prints `[IDENTICAL]`, one gated dev eval).
```
