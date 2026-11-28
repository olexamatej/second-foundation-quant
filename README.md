# sf-harness

Minimalist quant / forecasting research harness: hard guardrails on evaluation, causality, and statistical truth; fast CLI "eyes" for agents; zero ceremony.

## Layout

- `sf_harness/` — generic core (`eval`, `ablate`, `diagnose`, `doctor`, `leaderboard`, `discover`, `perturb`, `freeze`, `ledger`, `selfcheck --problem <p>`)
- `sf_harness/problems/` — thin problem adapters (`auction_sim.py` synthetic practice problem, `template.py` for Saturday's task)
- `sf_harness/strategies/` — baselines (`zero`, `naive`, `oracle` = ceiling, search only), `template.py` (signal/act + flags), `robust.py` (`walk_forward`, `causal_fill`). Put your strategies here (`sf_harness.strategies.mine:MyStrategy`): `uv run` does not add the cwd to `sys.path`, and `freeze` snapshots `sf_harness/`.
- `.agents/skills/` — Agent Skills (`<name>/SKILL.md`): `sf-discover`, `sf-explore`, `sf-experiment`, `sf-debug`, `sf-swarm`, `sf-robustness`. `.claude/skills` and `CLAUDE.md` are symlinks to `.agents/skills` and `AGENTS.md`.
- `runs/`, `data/` — anchored to the main git checkout, so every `git worktree` shares one ledger and one budget (`SF_HARNESS_HOME` overrides).
- `runs/summary/` — compact (~3 KB) per-run JSON summaries (conflict-free in git, portable baselines across machines)
- `runs/artifacts/` — gitignored granular predictions/timestamps used by `diagnose`
- `final/<run_id>/` — `freeze` output: copy of `sf_harness/`, params, `FINAL.json`, `submission.<ext>`

## Quickstart

```bash
cd sf-harness
uv sync
S=sf_harness.strategies.mine:MyStrategy   # cp sf_harness/strategies/template.py sf_harness/strategies/mine.py

# 0. Scorer parity: the adapter's known-answer checks (organisers' example PnL to the cent)
uv run sf-harness selfcheck --problem auction_sim

# 1. Profile train+search data (select & holdout excluded) -> runs/discovery/<problem>/DISCOVERY.md
uv run sf-harness discover --problem auction_sim

# 2. Explore on search (GATE(info) is advisory; exit code 3 on FAIL, 0 on PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone search
uv run sf-harness eval --problem auction_sim --strategy $S --zone search --baseline <naive_id>

# Every gated eval prints `SIGNAL: t vs req | shrink_Δ (tried #N) | MDE`; t < req = noise.
# Several flags at once: base + each flag alone + all -> one table
uv run sf-harness ablate --problem auction_sim --strategy $S          # add each flag
uv run sf-harness ablate --problem auction_sim --strategy $S --drop   # leave-one-out (needs flags set True in DEFAULTS)

# 3. Inspect where candidate won/lost (drop-top-5, half-split, regimes, extras, residual bias/ACF/feature corr, worst 5 days)
uv run sf-harness diagnose <naive_id> <cand_id>

# 4. Ceiling (search only, off the leaderboard): truth as the action, then truth as the signal + our execution
uv run sf-harness eval --problem auction_sim --strategy oracle --params '{"noise_sd": 8}'
uv run sf-harness eval --problem auction_sim --strategy $S --params '{"oracle_signal": true}'

# 5. Robustness before any select query
uv run sf-harness doctor --problem auction_sim --strategy $S    # NaN / outlier / zero features / partial day
uv run sf-harness perturb --problem auction_sim --strategy $S   # jitters non-zero numeric DEFAULTS ±15%

# 6. Promote on select (naive at defaults, ungated = free reference; champion `*` = latest select GATE: PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone select
uv run sf-harness eval --problem auction_sim --strategy $S --zone select --baseline <select_naive_id>
uv run sf-harness leaderboard                                    # grouped by (problem, zone) + budgets

# 7. Freeze: replays from final/<run_id>/sf_harness only, asserts score parity, writes submission.<ext>
uv run sf-harness freeze <champion_run_id>
```

## Guardrails (automatic)

- **Causality probe** on every run: the future after the middle period is shifted by 1e4 and predictions up to it must not move. Columns in `split.feature_cols` count as known one period ahead (day-ahead); every other numeric column (target, clearing/scoring columns) is unknown from the current period. So an adapter must list every column known at gate closure in `feature_cols`. `--no-causality-check` works on search only.
- **Budgets**: select 10 / holdout 2 per problem, counted from `runs/summary/` in `SF_HARNESS_HOME` (not `--runs-dir`). Only a registry built-in (`zero`, `naive`) at defaults without `--baseline` is a free reference; your own strategy always costs a query.
- **Oracle runs** (`oracle`, `oracle_signal: true`): search only, no probe, off the leaderboard and `tried #N`.

```bash
uv run --frozen python -m unittest discover -s tests -t .   # adversarial guard tests + freeze + CLI e2e
```
