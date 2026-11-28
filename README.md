# sf-harness

A minimalist quant and forecasting research harness with hard guardrails on evaluation, causality, and statistical testing, plus fast CLI diagnostics for agents.

## Layout

- `sf_harness/`: generic core (`eval`, `ablate`, `waterfall`, `diagnose`, `stress`, `leaderboard`, `discover`, `perturb`, `freeze`, `ledger`, `selfcheck --problem <p>`, `live` = bid every market day with a fallback; `--exchange replay` dry-runs dev days).
- `sf_harness/problems/`: thin problem adapters (`auction_sim.py` synthetic practice problem, `template.py` for a new problem).
- `sf_harness/strategies/`: baselines (`zero`, `naive`, `oracle` = ceiling, dev only), `template.py` (signal/act + flags), `robust.py` (`walk_forward`, `causal_fill`). Put your strategies here (`cp template.py mine.py` -> `sf_harness.strategies.mine:CandidateStrategy`), because `uv run` does not add the cwd to `sys.path` and `freeze` snapshots `sf_harness/`.
- `SETUP_DECISIONS.md`: assumptions to confirm and gate knobs to set at the start of each problem.
- `docs/`: reference the skills point to: `IDEA_MENU.md` (techniques by archetype), `PROMPTS.md` (forensics, oracle headroom, clean-slate and red-team prompts), `ANALYSIS_TEMPLATE.md` (analysis modules and dashboard spec).
- `.agents/skills/`: `<name>/SKILL.md` skills (`sf-discover`, `sf-setup`, `sf-experiment`, `sf-debug`, `sf-swarm`, `sf-robustness`, `sf-live`). `.claude/skills` and `CLAUDE.md` are symlinks to `.agents/skills` and `AGENTS.md`.
- `runs/`, `data/`: anchored to the main git checkout, so every `git worktree` shares one ledger and one budget (`SF_HARNESS_HOME` overrides).
- `runs/summary/`: compact (~3 KB) per-run JSON summaries (conflict-free in git, portable baselines across machines).
- `runs/artifacts/`: gitignored granular predictions and timestamps used by `diagnose`.
- `final/<run_id>/`: `freeze` output (copy of `sf_harness/`, params, `FINAL.json`, `submission.<ext>`).

## Strategy Lab dashboard

```bash
(cd dashboard/web && npm ci && npm run build)
uv run python dashboard/server.py
```

Open [Strategy Lab](http://127.0.0.1:8766). The **Trh** tab shows the
organizers' historical day-ahead and settlement prices, spreads, and auction
volumes by UTC delivery day. **Přehled** and **Srovnání** show harness runs.

`data.zip` is the organizers' starter kit. Download the separate historical
archive using the [kit's download guide](kit/04_client-guide.md#download-historical-data)
and place it under `data/history`. The dashboard accepts either an extracted
directory containing `prices_hourly/*.parquet` or the downloader's parent
directory containing a single checksum-named archive folder. To use a download
elsewhere or pick one archive explicitly, run
`uv run python dashboard/server.py --history-dir /path/to/extracted/archive`.

## Quickstart

```bash
uv sync
S=sf_harness.strategies.mine:CandidateStrategy   # cp sf_harness/strategies/template.py sf_harness/strategies/mine.py, then implement signal()

# 0. Scorer parity: the adapter's known-answer checks (organisers' example PnL to the cent)
uv run sf-harness selfcheck --problem auction_sim

# 1. Profile train+dev data (select & holdout excluded) -> runs/discovery/<problem>/DISCOVERY.md
uv run sf-harness discover --problem auction_sim

# 2. Experiment on dev (GATE[dev] is advisory; exit code 3 on FAIL, 0 on PASS or IDENTICAL)
uv run sf-harness eval --problem auction_sim --strategy naive --zone dev
uv run sf-harness eval --problem auction_sim --strategy $S --zone dev --baseline <naive_id>

# Every gated eval prints `VERDICT: t vs req | shrink_Δ (tried #N) | MDE`; t < req = noise.
# Several flags at once: base + each flag alone + all -> one table
uv run sf-harness ablate --problem auction_sim --strategy $S          # add each flag
uv run sf-harness ablate --problem auction_sim --strategy $S --drop   # leave-one-out (needs flags set True in DEFAULTS)

# 3. Inspect where candidate won/lost (drop-top-5, half-split, regimes, extras, residual bias/ACF/feature corr, worst 5 days)
uv run sf-harness diagnose <naive_id> <cand_id>

# 4. Ceiling (dev only, oracle rows off the leaderboard): L0 / L1 / L1+noise / level vs shape / L2 + aspects, ranked
uv run sf-harness waterfall --problem auction_sim --strategy $S     # or --from <run_id>; --aspect module:Class (ORACLE = True copy)

# 5. Robustness before any select query
uv run sf-harness stress --problem auction_sim --strategy $S    # NaN / outlier / zero features / partial day
uv run sf-harness perturb --problem auction_sim --strategy $S   # jitters non-zero numeric DEFAULTS ±15%

# 6. Promote on select (naive at defaults, ungated = free baseline; champion `*`: see GLOSSARY.md)
uv run sf-harness eval --problem auction_sim --strategy naive --zone select
uv run sf-harness eval --problem auction_sim --strategy $S --zone select --baseline <select_naive_id>
uv run sf-harness leaderboard                                    # grouped by (problem, zone) + budgets

# 7. Freeze: replays from final/<run_id>/sf_harness only, asserts score parity, then refits on all
#    labelled data and predicts the organisers' test file (adapter `load_submission_split`) -> submission.<ext>
uv run sf-harness freeze <champion_run_id>
```

## Guardrails (automatic)

- **Causality probe.** Each numeric column of the future after a cutoff period (at 1/3 and 2/3 of the test) gets independent per-row noise of size 1e3–1e4, and predictions up to the cutoff must not move (NaN positions included). It runs on every select/holdout eval; on dev it is skipped when the same code (`sf_harness/` + strategy file) with the same params already passed. Columns in `split.feature_cols` count as known one period ahead (day-ahead); every other numeric column (target, clearing/scoring columns) is unknown from the current period. An adapter must list every column known at gate closure in `feature_cols`. `--no-causality-check` works on dev only.
- **Budgets.** Select has 10 queries and holdout has 2 per problem, counted from `runs/summary/` in `SF_HARNESS_HOME` (not `--runs-dir`). Only a registry built-in (`zero`, `naive`) at defaults without `--baseline` is a free baseline; your own strategy always costs a query, including a run that crashes, times out or fails the probe.
- **Oracle runs** (`oracle`, `oracle_signal: true`, `ORACLE = True`). Dev only, no causality probe, and excluded from the leaderboard and `tried #N`. A `--no-causality-check` run is not an oracle: it counts in `tried #N` and shows `[no-probe]` on the leaderboard.

## Knowledge base (optional)

Curated quant concepts and past post-mortems live in `github.com/olexamatej/my-quant`. Clone it anywhere, set `KB=<path>`, and query it read-only:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope wiki --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" search "TOPIC" --scope hackathon --limit 6
PYTHONDONTWRITEBYTECODE=1 python3 "$KB/kb.py" read wiki/analyses/hackathon-archetypes-and-blindspots.md
```

Key pages: `wiki/analyses/hackathon-archetypes-and-blindspots.md` (archetypes, technique catalog), `wiki/concepts/market-forensics-and-regimes.md` (forensics, real-vs-synthetic gate), `wiki/analyses/oracle-headroom-methodology.md` (PnL decomposition, single-aspect oracles), `wiki/concepts/state-space-and-censored-filtering.md` (Kalman and Bayesian filtering), `wiki/concepts/payoff-and-constraint-optimization.md` (soft vs hard caps, penalty break-even).
