# sf-harness

Minimalist quant / forecasting research harness: hard guardrails on evaluation, causality, and statistical truth; fast CLI "eyes" for agents; zero ceremony.

## Layout

- `src/` — generic core (`eval`, `ablate`, `diagnose`, `doctor`, `leaderboard`, `discover`, `perturb`, `freeze`, `ledger`, `selfcheck`)
- `src/problems/` — thin problem adapters (`auction_sim.py` synthetic practice problem, `template.py` for Saturday's task)
- `src/strategies/` — baselines & candidates (`zero`, `naive`, `oracle` = ceiling, search only, or load dynamically via `pkg.module:Class`)
- `.agents/skills/` — Agent Skills (`<name>/SKILL.md`): `sf-decide`, `sf-explore`, `sf-debug`, `sf-robustness`. `.claude/skills` and `CLAUDE.md` are symlinks to `.agents/skills` and `AGENTS.md`.
- `runs/summary/` — compact (~3 KB) per-run JSON summaries (conflict-free in git, portable baselines across machines)
- `runs/artifacts/` — gitignored granular predictions/timestamps used by `diagnose`

## Quickstart

```bash
cd sf-harness
uv sync

# 1. Profile train+search data (select & holdout excluded) -> runs/discovery/<problem>/DISCOVERY.md
uv run sf-harness discover --problem auction_sim

# 2. Explore on search (GATE(info) is advisory; exit code 3 on FAIL, 0 on PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone search
uv run sf-harness eval --problem auction_sim --strategy pkg.mod:MyStrategy --zone search --baseline <naive_id>

# Every gated eval prints `SIGNAL: t vs req | shrink_Δ (tried #N) | MDE`; t < req = noise.
# Several flags at once: base + each flag alone + all -> one table
uv run sf-harness ablate --problem auction_sim --strategy pkg.mod:MyStrategy          # add each flag
uv run sf-harness ablate --problem auction_sim --strategy pkg.mod:MyStrategy --drop   # leave-one-out

# 3. Inspect where candidate won/lost (drop-top-5, half-split, regimes, extras, residual bias/ACF/feature corr, worst 5 days)
uv run sf-harness diagnose <naive_id> <cand_id>

# 4. Promote on select (naive at defaults, ungated = free reference; champion `*` = latest select GATE: PASS)
uv run sf-harness eval --problem auction_sim --strategy naive --zone select
uv run sf-harness eval --problem auction_sim --strategy pkg.mod:MyStrategy --zone select --baseline <select_naive_id>

# 5. View leaderboard grouped by (problem, zone) + zone budgets
uv run sf-harness leaderboard

# 6. Perturbation stress test (jitters strategy.DEFAULTS + overrides by ±15%)
uv run sf-harness perturb --problem auction_sim --strategy pkg.mod:MyStrategy
uv run sf-harness ablate --from <champion_run_id>                 # leave-one-out on the champion
uv run sf-harness doctor --problem auction_sim --strategy pkg.mod:MyStrategy # NaN / outlier / zero features / partial day

# 7. Ceiling (search only, off the leaderboard): truth as the action, then truth as the signal + our execution
uv run sf-harness eval --problem auction_sim --strategy oracle --params '{"noise_sd": 8}'
uv run sf-harness eval --problem auction_sim --strategy pkg.mod:MyStrategy --params '{"oracle_signal": true}'
```
