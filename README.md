# Bahňáci.cz · Second Foundation Quant Hackathon 2026

**🥈 2nd place overall** · Prague, 28–29 November 2026

We built an automated trader for a simulated electricity market. Our bot forecast the difference between the day-ahead auction price and the realised price, then placed hourly limit orders. The competition ranked teams by cumulative trading PnL in EUR.

[Strategy Lab dashboard](https://sf.krejzac.cz/#/pnl) · [Screenshots](#dashboard-gallery) · [Run it locally](#run-strategy-lab-locally) · [Official event](https://quant.hackathon.hiring.second-foundation.eu/) · [Competition kit](kit/02_game-description.md) · [Research log](FINDINGS.md) · [Contributors](#contributors)

[![Strategy Lab results tab showing Bahňáci.cz in second place](docs/strategy-lab.webp)](#strategy-lab)

## Strategy Lab

Strategy Lab grew alongside the trader. We used it to inspect individual settlements, compare strategies, and keep up with our PnL after the public scoreboard froze.

| View | What you can inspect |
| --- | --- |
| [**Naše PnL**](https://sf.krejzac.cz/#/pnl) | Final placement, cumulative team PnL from recorded results, recent round changes, and Bahňák, our animated woodcock. |
| [**Trh**](https://sf.krejzac.cz/#/market) | Linked charts for day-ahead and realised prices, spreads and auction volumes. Browse 1, 7, 14 or 30 delivery days and open the hourly table. |
| [**Analýza dne**](https://sf.krejzac.cz/#/day) | Hourly fills, PnL, and a model-based attribution of the spread. |
| [**Týmy**](https://sf.krejzac.cz/#/teams) | Team PnL and rankings from the organisers' scoreboard by delivery day or across a selected window. |
| [**Oracle**](https://sf.krejzac.cz/#/oracle) | Estimated PnL ceiling, captured share and missed opportunities. |
| [**Weather**](https://sf.krejzac.cz/#/weather) | Forecast errors for wind, solar, load and thermal availability, plus provider comparisons. |
| [**Testy strategií**](https://sf.krejzac.cz/#/) | Saved evaluations, metrics, and side-by-side comparisons of two runs. |
| [**Puzzles**](https://sf.krejzac.cz/#/puzzles) | The team's write-ups for the side challenges. |

The [VPN instance](http://10.77.42.1/dashboard/#/pnl) serves the team's data. The [public mirror](https://sf.krejzac.cz/#/pnl) offers read-only browsing. See the [Strategy Lab API guide](docs/STRATEGY_LAB_API.md) for programmatic access and [infrastructure notes](docs/INFRASTRUCTURE.md) for deployment and data access.

### Dashboard gallery

The market, day analysis, weather and oracle views use captured rounds from the 20 MW phase. The strategy comparison shows a saved development replay. Select a screenshot to open it at full size.

| Market | Day analysis |
| --- | --- |
| [![Hourly market prices, spreads, auction volume and team PnL](docs/strategy-lab/market.webp)](docs/strategy-lab/market.webp) | [![Hourly PnL, biggest wins and losses and a settlement breakdown](docs/strategy-lab/day-analysis.webp)](docs/strategy-lab/day-analysis.webp) |

| Weather | Oracle |
| --- | --- |
| [![Rolling implied spread and wind and solar forecast errors](docs/strategy-lab/weather.webp)](docs/strategy-lab/weather.webp) | [![Cumulative team PnL against the oracle ceiling and ranked missed opportunities](docs/strategy-lab/oracle.webp)](docs/strategy-lab/oracle.webp) |

| Strategy comparison | Puzzles |
| --- | --- |
| [![Paired strategy results, gate checks and cumulative PnL difference](docs/strategy-lab/strategy-comparison.webp)](docs/strategy-lab/strategy-comparison.webp) | [![Side-challenge workspace with the original puzzle board](docs/strategy-lab/puzzles.webp)](docs/strategy-lab/puzzles.webp) |

### Run Strategy Lab locally

The project uses Python 3.13+ with [uv](https://docs.astral.sh/uv/) and Node.js 24 for the frontend build, as in the repository's Dockerfile.

```bash
uv sync --locked
(cd dashboard/web && npm ci && npm run build)
uv run python dashboard/server.py
```

Open [Naše PnL](http://127.0.0.1:8766/#/pnl) for the competition result or [Testy strategií](http://127.0.0.1:8766/#/) for the checked-in evaluation summaries. In the strategy tests view, enable **Zobrazit ukázkové testy** to see synthetic examples. These views open without game credentials.

- **Market and team views** read the captured SQLite index at `data/market_index/live.sqlite3`. Use `--market-db /path/to/live.sqlite3` or `SF_MARKET_DB` to point at another copy. Teammates can [read or export a pinned snapshot](docs/INFRASTRUCTURE.md#read-live-data-as-a-teammate) from the indexer.
- **Historical market** reads the organisers' [separate archive](kit/04_client-guide.md#download-historical-data) under `data/history`. Use `--history-dir /path/to/archive` for an extracted archive with `prices_hourly/*.parquet` or its parent when it contains a single checksum-named archive.
- **Naše PnL** loads the scoreboard backfill and score log from `runs/live/own_pnl_board.json` and `runs/live/own_pnl.jsonl`, when available. The final placement is visible on a fresh checkout.

In **Trh → Výsledky botů**, overlay the team's recorded results or import one JSON file per bot or backtest. Use one record per UTC delivery hour. `net_energy_mwh` is optional and signed, with purchases positive and sales negative. Omit hours with unknown PnL.

```json
{
  "name": "bot-v2 replay",
  "hours": [
    {"delivery_utc": "2025-01-05T07:00:00Z", "pnl_eur": -42.5, "net_energy_mwh": -20}
  ]
}
```

## The trading challenge

Each round represented one simulated delivery day. At the gate (12:00 UTC on D−1), the available inputs included wind, solar, and load forecasts, plant outage notices, and commodity prices. Orders competed with generators, consumers and other teams in the hourly auction. For each filled position, `PnL = signed MWh × (realised price − day-ahead price)`.

| Phase | MW cap per hourly product and side | Round clock |
| --- | ---: | --- |
| Opening and early trading | 20 MW | 30 min opening round, then 60 s |
| Midgame | 60 MW | 30 s |
| Endgame | 180 MW | 20 s |

The final four hours of the [scheduled competition](kit/03_competition-start.md#schedule-and-rules) carried about 80% of the scheduled volume capacity (MW cap × rounds). At those sizes, bids could move the auction price and the team's position could move the realised price. A good spread forecast could still produce a losing trade if the crowd took the same side.

## From forecast to order book

1. **Estimate the physical imbalance.** The [v2 model](bot/_v2_core.py) uses Ridge models and the market's day-ahead view to estimate misses in wind, solar, load and thermal availability. Bias corrections use settled data available by the gate.
2. **Size and price the book.** The [strategy selector](bot/strategy.py) combines the spread model with overlays, including an intraday shape adjustment and a signal from the midnight discontinuity in wind forecasts. Its 180 MW code uses a [realised-price estimate and convex limit ladder](bot/strategy_rhat_mm.py) to price orders around fair value.
3. **Replay the auction.** [Re-clearing](bot/_v2_backtest.py) recalculates auction prices and fills on the published curves. Candidate execution changes are also tested with realised self-impact at several assumptions. The 2023–24 archive has no competing teams, so live replays are the reference for crowd effects.

The [data audit](research/dataset_analysis.md), [limit ladder re-clears](research/rhat_mm_verify/README.md), and [experiment log](FINDINGS.md) record the evidence and the ideas we dropped. [STATE.md](STATE.md) preserves an in-competition operations snapshot.

## Repository map

| Path | Role |
| --- | --- |
| [`bot/`](bot/) | Forecasting, bidding, execution and market-impact code. |
| [`sf_harness/`](sf_harness/) | Evaluation CLI, problem adapters, baselines, causality checks and promotion gates. |
| [`dashboard/`](dashboard/) | React, TypeScript and ECharts frontend with a Python HTTP API. |
| [`eval_hub/`](eval_hub/) and [`deploy/`](deploy/) | Remote evaluation queue and service definitions. |
| [`research/`](research/) and [`runs/summary/`](runs/summary/) | Research notes and compact evaluation records. |
| [`kit/`](kit/) | Organisers' rules, data formats, and API client. |

## Try an offline evaluation

The synthetic `auction_sim` problem works on a fresh checkout without a market database or archive.

```bash
uv sync --locked
uv run sf-harness selfcheck --problem auction_sim
uv run sf-harness eval --problem auction_sim --strategy naive --zone dev
uv run sf-harness leaderboard
```

Use [`strategies/template.py`](sf_harness/strategies/template.py) to implement your own strategy and pass it as `module:Class` with `--strategy`. Compare it on dev with `--baseline <run_id>` and use `diagnose <baseline_id> <candidate_id>` to see which periods drive the difference. See the [harness glossary](GLOSSARY.md) for gates, diagnostics, and the select and holdout query budgets. The [evaluation hub runbook](docs/INFRASTRUCTURE.md#remote-metacentrum-eval-hub) covers shared runs.

For market research, `market_historical` uses the organisers' archive and `market_full` adds complete settled live days from the SQLite index. The [canonical data builder](scripts/build_canonical_live.py) assembles the live analysis tables from captured data. See [AGENTS.md](AGENTS.md) for the gate-time availability rules and single-writer policy.

<details>
<summary>Read a pinned market snapshot</summary>

The [indexer runbook](docs/INFRASTRUCTURE.md#work-with-a-pinned-snapshot) covers exporting a snapshot. Keep the matching organisers' archive available for the historical reader.

```python
from datetime import date
from pathlib import Path
from sf_harness.market_index import MarketSnapshot

snapshot = MarketSnapshot(Path("data/market_index/snapshots/SNAPSHOT_ID"))
history = snapshot.history("prices_hourly", columns=["delivery_utc", "spread_eur_mwh"])
live = snapshot.live_market(date(2025, 7, 31), date(2025, 8, 8), competition_round="r2")
briefs = snapshot.live("briefs", competition_round="r2")
```

The readers yield Arrow batches. Dates are UTC and ranges are half-open. The `seen_by` argument pins the captured revision to a wall-clock observation time. Snapshot manifests record the competition window. R1 is the 20 MW phase, R2 starts on delivery day 2025-07-31 at 60 MW, and R3 starts on 2026-11-23 at 180 MW.

</details>

<details>
<summary>Generate a nuclear-aware day-ahead forecast</summary>

```bash
uv run python -m bot.nuclear_day_ahead --archive-day 2024-06-01
```

With the archive under `data/history`, this prints hourly baseline prices, nuclear-aware prices and announced available nuclear MW. For a captured brief, use `--brief opening-brief.json --spreads settled-spreads.csv`. The brief's `_notices` contains gate-time outage notices and the CSV accepts `delivery_utc` and `spread` columns. The forecast uses spreads that settled by the brief's gate.

</details>

## Contributors

[@TheRamsay](https://github.com/TheRamsay) · [@LufyCZ](https://github.com/LufyCZ) · [@olexamatej](https://github.com/olexamatej) · [@Padi142](https://github.com/Padi142)
