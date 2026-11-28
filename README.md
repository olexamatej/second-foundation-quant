# sf-harness

A minimalist quant and forecasting research harness with hard guardrails on evaluation, causality, and statistical testing, plus fast CLI diagnostics for agents.

## Layout

- `sf_harness/`: generic core (`eval`, `ablate`, `diagnose`, `stress`, `leaderboard`, `discover`, `perturb`, `freeze`, `ledger`, `selfcheck --problem <p>`).
- `sf_harness/problems/`: thin problem adapters (`auction_sim.py` synthetic practice problem, `template.py` for a new problem).
- `sf_harness/strategies/`: baselines (`zero`, `naive`, `oracle` = ceiling, dev only), `template.py` (signal/act + flags), `robust.py` (`walk_forward`, `causal_fill`). Put your strategies here (`sf_harness.strategies.mine:MyStrategy`), because `uv run` does not add the cwd to `sys.path` and `freeze` snapshots `sf_harness/`.
- `docs/`: reference the skills point to: `IDEA_MENU.md` (techniques by archetype), `PROMPTS.md` (forensics, oracle headroom, clean-slate and red-team prompts), `ANALYSIS_TEMPLATE.md` (analysis modules and dashboard spec).
- `.agents/skills/`: `<name>/SKILL.md` skills (`sf-discover`, `sf-setup`, `sf-experiment`, `sf-debug`, `sf-swarm`, `sf-robustness`). `.claude/skills` and `CLAUDE.md` are symlinks to `.agents/skills` and `AGENTS.md`.
- `runs/`, `data/`: anchored to the main git checkout, so every `git worktree` shares one ledger and one budget (`SF_HARNESS_HOME` overrides).
- `runs/summary/`: compact (~3 KB) per-run JSON summaries (conflict-free in git, portable baselines across machines).
- `runs/artifacts/`: gitignored granular predictions and timestamps used by `diagnose`.
- `final/<run_id>/`: `freeze` output (copy of `sf_harness/`, params, `FINAL.json`, `submission.<ext>`).

## Quickstart

```bash
uv sync
S=sf_harness.strategies.mine:MyStrategy   # cp sf_harness/strategies/template.py sf_harness/strategies/mine.py

# 0. Scorer parity: the adapter's known-answer checks (organisers' example PnL to the cent)
uv run sf-harness selfcheck --problem auction_sim

# 1. Profile train+dev data (select & holdout excluded) -> runs/discovery/<problem>/DISCOVERY.md
uv run sf-harness discover --problem auction_sim

# 2. Experiment on dev (GATE[dev] is advisory; exit code 3 on FAIL, 0 on PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone dev
uv run sf-harness eval --problem auction_sim --strategy $S --zone dev --baseline <naive_id>

# Every gated eval prints `VERDICT: t vs req | shrink_Δ (tried #N) | MDE`; t < req = noise.
# Several flags at once: base + each flag alone + all -> one table
uv run sf-harness ablate --problem auction_sim --strategy $S          # add each flag
uv run sf-harness ablate --problem auction_sim --strategy $S --drop   # leave-one-out (needs flags set True in DEFAULTS)

# 3. Inspect where candidate won/lost (drop-top-5, half-split, regimes, extras, residual bias/ACF/feature corr, worst 5 days)
uv run sf-harness diagnose <naive_id> <cand_id>

# 4. Ceiling (dev only, off the leaderboard): truth as the action, then truth as the signal + our execution
uv run sf-harness eval --problem auction_sim --strategy oracle --params '{"noise_sd": 8}'
uv run sf-harness eval --problem auction_sim --strategy $S --params '{"oracle_signal": true}'

# 5. Robustness before any select query
uv run sf-harness stress --problem auction_sim --strategy $S    # NaN / outlier / zero features / partial day
uv run sf-harness perturb --problem auction_sim --strategy $S   # jitters non-zero numeric DEFAULTS ±15%

# 6. Promote on select (naive at defaults, ungated = free baseline; champion `*` = latest select GATE: PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone select
uv run sf-harness eval --problem auction_sim --strategy $S --zone select --baseline <select_naive_id>
uv run sf-harness leaderboard                                    # grouped by (problem, zone) + budgets

# 7. Freeze: replays from final/<run_id>/sf_harness only, asserts score parity, then refits on all
#    labelled data and predicts the organisers' test file (adapter `load_submission_split`) -> submission.<ext>
uv run sf-harness freeze <champion_run_id>
```

## Guardrails (automatic)

- **Causality probe.** On every run, the future after the middle period is shifted by 1e4 and predictions up to it must not move. Columns in `split.feature_cols` count as known one period ahead (day-ahead); every other numeric column (target, clearing/scoring columns) is unknown from the current period. An adapter must list every column known at gate closure in `feature_cols`. `--no-causality-check` works on dev only.
- **Budgets.** Select has 10 queries and holdout has 2 per problem, counted from `runs/summary/` in `SF_HARNESS_HOME` (not `--runs-dir`). Only a registry built-in (`zero`, `naive`) at defaults without `--baseline` is a free baseline; your own strategy always costs a query.
- **Oracle runs** (`oracle`, `oracle_signal: true`). Dev only, no causality probe, and excluded from the leaderboard and `tried #N`.

## Knowledge base (optional)

Curated quant concepts and past post-mortems live in `github.com/olexamatej/my-quant`. Clone it anywhere, set `KB=<path>`, and query it read-only:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope wiki --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope hackathon --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" read wiki/analyses/hackathon-archetypes-and-blindspots.md
```

Key pages: `wiki/analyses/hackathon-archetypes-and-blindspots.md` (archetypes, technique catalog), `wiki/concepts/market-forensics-and-regimes.md` (forensics, real-vs-synthetic gate), `wiki/analyses/oracle-headroom-methodology.md` (PnL decomposition, single-aspect oracles), `wiki/concepts/state-space-and-censored-filtering.md` (Kalman and Bayesian filtering), `wiki/concepts/payoff-and-constraint-optimization.md` (soft vs hard caps, penalty break-even).
