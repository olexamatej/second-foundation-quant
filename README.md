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

## Nuclear-aware day-ahead forecast

Generate hourly day-ahead price forecasts for an archived delivery day.

```bash
uv run python -m bot.nuclear_day_ahead --archive-day 2024-06-01
```

The command prints CSV with the baseline price, nuclear-aware price, and
announced available nuclear MW for each delivery hour. For a captured live
round, use `--brief opening-brief.json --spreads settled-spreads.csv`. Supply the
opening outlook and the gate-time outage feed in the brief's `_notices` list.
The spreads CSV needs `delivery_utc` and `spread` columns. The command uses
only spreads settled by the brief's gate and requires the historical archive
under `data/history` to fit the model. This command produces forecasts for
analysis only.

## Strategy Lab dashboard

```bash
(cd dashboard/web && npm ci && npm run build)
uv run python dashboard/server.py
```

Open [Strategy Lab](http://127.0.0.1:8766). The **Trh** tab defaults to seven
UTC delivery days and offers 1-, 7-, 14-, and 30-day windows. Switch between
live results and the zero-team archive, or choose a date to pin the end of
the window. Zoom the linked price, spread, and auction volume charts together.
The daily table opens hourly detail and shows how many hours have a published
spread. The hourly spread profile averages those published values across the
selected days. Live data refresh every five seconds while the tab is visible.
**Testy strategií** shows harness runs. Select two tests to compare them.

Open **Analýza dne** from the navigation or from a live day in **Trh**. It starts
on the newest day with published settlement and lets you inspect the biggest
winning and losing hours, the filled position, and a model-based breakdown of
the spread. **Pokrytí dat** shows the current archive and live date ranges.
See the [dataset analysis](research/dataset_analysis.md) for the captured feeds
and the cutoff rules for replay.

Under **Výsledky botů**, select the team's published live PnL or import one JSON file
per bot or backtest. Selected results appear alongside the market charts
and in the daily and hourly tables. Positive and negative hours are counted
from available results. The team's live series represents the account's
actual fills across the selected period.

Choose **Dny nasazení** in the live market view to jump to the recorded
rollout of `bot/strategy_v0.py` and `bot/strategy_v2.py`. Each version shows
team PnL for the rounds it handled. **Testy strategií** shows harness evaluations.
Use **Zobrazit ukázkové testy** to see the synthetic `auction_sim` examples. To compare alternative bots
on the same hours, import their evaluated hourly results using the format below.

```json
{
  "name": "bot-v2 replay",
  "hours": [
    {"delivery_utc": "2025-01-05T07:00:00Z", "pnl_eur": -42.5, "net_energy_mwh": -20}
  ]
}
```

Use one row per UTC delivery hour. `net_energy_mwh` is optional and signed
(buys positive, sells negative). Leave out hours with unknown PnL and use zero
for measured zero PnL. Imported results stay in the open market view.

The dashboard reads `data/market_index/live.sqlite3` by default. To use
another index, pass `--market-db /path/to/live.sqlite3` or set `SF_MARKET_DB`.

`data.zip` is the organizers' starter kit. Download the separate historical
archive using the [kit's download guide](kit/04_client-guide.md#download-historical-data)
and place it under `data/history`. The dashboard accepts either an extracted
directory containing `prices_hourly/*.parquet` or the downloader's parent
directory containing a single checksum-named archive folder. To use a download
elsewhere or pick one archive explicitly, run
`uv run python dashboard/server.py --history-dir /path/to/extracted/archive`.

## Live market index

On the hackathon VM, [read live data](docs/INFRASTRUCTURE.md#read-live-data-as-a-teammate)
or [export a pinned snapshot](docs/INFRASTRUCTURE.md#work-with-a-pinned-snapshot)
through the team watcher. For local development, run these commands.

```bash
uv run --env-file .env python bot/index_market.py watch
uv run python bot/index_market.py snapshot --game GAME_ID --competition-round r2
```

The watcher prints the game ID and stores published round briefs and hourly
`/data` updates in `data/market_index/live.sqlite3`. It uses read-only API calls
and verifies or reuses the organizer archive in the background. Run one watcher
per database. Use `watch --once` for a smoke test, or increase `watch --interval`
if teammates are sharing the key. Run the export command while the watcher runs.
It prints the directory of the published snapshot under
`data/market_index/snapshots`.

```python
from datetime import date
from pathlib import Path
from sf_harness.market_index import MarketSnapshot

snapshot = MarketSnapshot(Path("data/market_index/snapshots/SNAPSHOT_ID"))
history = snapshot.history("prices_hourly", columns=["delivery_utc", "spread_eur_mwh"])
live = snapshot.live_market(date(2025, 7, 31), date(2025, 8, 8), competition_round="r2")
briefs = snapshot.live("briefs", competition_round="r2")
```

The readers yield Arrow batches. `history` accepts an Arrow filter and reads
the pinned organizer shards in place. Keep the verified archive available and
unchanged. Pass `archive_root` if you move it. Live timestamps are UTC, date
ranges are half-open, and `seen_by` replays the latest day version captured by
that wall-clock timestamp. Live settlement includes team price impact. The
archive contains zero-team outcomes. Use `include_boundary=True` to also read
the historical cutoff day's API rows, identified by a null source round, and
reconcile them by product if you combine them with the archive.

Round 1 (`r1`) covers live delivery days before July 31, 2025 UTC. Round 2
(`r2`) starts on July 31, 2025, the first 60 MW delivery day. Round 3 (`r3`)
starts on November 23, 2026, the first 180 MW delivery day. The snapshot flag
scopes the exported releases, hourly rows and briefs and records the window
in the manifest. The archive reference is shared across rounds. Omit
the flag for a full snapshot. Pass `competition_round=` to either live
reader to select a round from an existing snapshot, or to the SQLite readers
`latest_market`, `latest_own_results` and `latest_oracle_context`.

The `releases` and `briefs` snapshot tables retain the captured payloads. The
current live view filters voided days and hides old versions during recovery
until the watcher rechecks those days. The watcher retries incomplete dates
and fills missing hourly windows from the archive cutoff. Briefs are captured
while rounds are observed open. The SQLite reader `latest_market` exposes the
current live view immediately after commit.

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
