# sf-harness

Minimalist quant / forecasting research harness: hard guardrails on evaluation, causality, and statistical truth; fast CLI "eyes" for agents; zero ceremony.

## Layout

- `src/` — generic core (`eval`, `ablate`, `diagnose`, `doctor`, `leaderboard`, `discover`, `perturb`, `freeze`, `ledger`, `selfcheck`)
- `src/problems/` — thin problem adapters (`epf_de.py`, `auction_sim.py`, `template.py` for Saturday's task)
- `src/strategies/` — baselines & candidates (`zero`, `naive`, `lear`, `oracle` = ceiling, search only, or load dynamically via `pkg.module:Class`)
- `skills/` — decision playbooks: `decide` (always), `explore`, `debug`, `robustness`
- `runs/summary/` — compact (~3 KB) per-run JSON summaries (conflict-free in git, portable baselines across machines)
- `runs/artifacts/` — gitignored granular predictions/timestamps used by `diagnose`

## Quickstart

```bash
cd sf-harness
uv sync

# 1. Profile train+search data (select & holdout excluded) -> runs/discovery/<problem>/DISCOVERY.md
uv run sf-harness discover --problem epf_de_synth

# 2. Explore on search (GATE(info) is advisory; exit code 3 on FAIL, 0 on PASS)
uv run sf-harness eval --problem epf_de_synth --strategy naive --zone search
uv run sf-harness eval --problem epf_de_synth --strategy lear --zone search --baseline <naive_id>

# Every gated eval prints `SIGNAL: t vs req | shrink_Δ (tried #N) | MDE`; t < req = noise.
# Several flags at once: base + each flag alone + all -> one table
uv run sf-harness ablate --problem auction_sim --strategy pkg.mod:MyStrategy          # add each flag
uv run sf-harness ablate --problem auction_sim --strategy pkg.mod:MyStrategy --drop   # leave-one-out

# 3. Inspect where candidate won/lost (drop-top-5, half-split, regimes, extras, residual bias/ACF/feature corr, worst 5 days)
uv run sf-harness diagnose <naive_id> <lear_id>

# 4. Promote on select (naive at defaults, ungated = free reference; champion `*` = latest select GATE: PASS)
uv run sf-harness eval --problem epf_de_synth --strategy naive --zone select
uv run sf-harness eval --problem epf_de_synth --strategy lear --zone select --baseline <select_naive_id>

# 5. View leaderboard grouped by (problem, zone) + zone budgets
uv run sf-harness leaderboard

# 6. Perturbation stress test (jitters strategy.DEFAULTS + overrides by ±15%)
uv run sf-harness perturb --problem epf_de_synth --strategy lear
uv run sf-harness ablate --from <champion_run_id>                 # leave-one-out on the champion
uv run sf-harness doctor --problem epf_de_synth --strategy lear   # NaN / outlier / zero features / partial day

# 7. Ceiling: oracle reads the truth (search only, off the leaderboard)
uv run sf-harness eval --problem epf_de_synth --strategy oracle --params '{"noise_sd": 8}'
```

For real German day-ahead electricity prices (EPFtoolbox EPEX-DE, cached to `data/DE.csv` from Zenodo):
```bash
uv run sf-harness eval --problem epf_de --strategy naive --zone search
uv run sf-harness eval --problem epf_de --strategy lear --zone search --baseline <naive_id> --params '{"recal_every": 7, "use_arcsinh": true}'
```
