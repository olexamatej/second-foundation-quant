# Fresh SF research data (shared by all SF threads)

> **⚠ 2026-11-29 05:05 UTC: do NOT use sf-vm / 10.77.42.1 or the game API for data.** The VM crashed at ~04:51. Live runs LOCALLY now (sf-bot); never start the VM `second-foundation-bot` (two writers = 409). The game API shares its rate limit with the live bot (429 at 05:04).
> Read data ONLY from the read-only mirror: index `https://sf.krejzac.cz/api/agent/v1` (read first), R3 CSV `https://sf.krejzac.cz/api/agent/v1/rounds/r3/analysis?format=csv`, teams `/api/agent/v1/teams`, market `https://sf.krejzac.cz/api/market/days` and `/api/market/range` (no `/agent/v1`).
> Bid curves are not on the mirror: use `data/sf_shadow/curves/`; at most a one-off GET day-ahead-curves (≥2 s apart, never in a loop, stop on 429). The VM sections and `refresh.sh` below are **obsolete**.

Last refresh: **2026-11-29 04:19 UTC** (wall clock). At that point the R3 CSV held rows through simulated **2027-07-18**, settled through **2027-07-17 11:00**. The live strategy was `…-holiday-load-rhatu0.55` (1dc4ceb).
The game runs one simulated day per 20 s round, so this data goes stale within minutes. Re-run the refresh before quoting any numbers.

> **2026-11-29 05:05 UTC, user's instruction: do not use the VM or the game API for data.**
> The VM crashed at about 04:51, and live now runs LOCALLY (sf-bot). The game API shares its rate limit with the live bot, which got 429 at 05:04.
> - Data comes only from the read-only mirror https://sf.krejzac.cz/api/agent/v1. Read its index first.
>   - R3: `rounds/r3/analysis?format=csv`
>   - Teams: `teams`
>   - Market: `https://sf.krejzac.cz/api/market/days` and `/api/market/range`, without `/agent/v1`.
> - `refresh.sh` below (ssh sf-vm) and the `10.77.42.1` dashboard are off limits.
> - The mirror has no bid curves. The existing ones are in `data/sf_shadow/curves/`, up to 2027-07-30.
>   - Do not run `fetch_curves.py` in bulk. At most, make a one-off GET of a single day, ≥2 s apart, and stop on 429.

## Refresh

```bash
cd ~/projects/personal/second-foundation-quant
bash research/fresh_data/refresh.sh
```

- The script is read-only on the VM and makes no game API calls.
- It needs `ssh sf-vm` with `sudo -n`.
- It prints the last row, the last settled hour and the live strategy name, and writes `/tmp/sf_r3x/fresh/REFRESHED`.

## Paths

### Local, on the dev machine, after a refresh

| what | path | notes |
|---|---|---|
| R3 hourly CSV (dashboard export) | `/tmp/sf_r3x/data/r3.csv` | Same columns as `/dashboard/api/agent/v1/rounds/r3/analysis?format=csv`. |
| R2 CSVs | `/tmp/sf_r3x/data/r2_*.csv` | Static. Loaded with R3 by `/tmp/sf_r3x/data/load.py`. |
| traded Ŝ log (all days) | `/tmp/sf_r3x/fresh/shat_all.jsonl` | Local `runs/live/shat_final.jsonl` (to 2027-04-04) + VM copy (from 04-05). |
| v2rb Ŝ log | `/tmp/sf_r3x/fresh/v2rb_all.jsonl` | Local + VM. |
| VM pnl / leaderboard | `/tmp/sf_r3x/fresh/pnl_vm.jsonl`, `lb_vm.jsonl` | VM copies are complete from 2025-01-01. |
| bot logs | `/tmp/sf_r3x/fresh/alllog.txt` | Local `bot.out` + VM `journalctl -u second-foundation-bot`. The VM part alone is in `vm_journal.txt`. |
| per-day live hour shape | `/tmp/sf_r3x/fresh/live_shape.json` | Day → {hour: €}. `{}` means shape was off that day (6 days after the VM move). JSON keys are strings. |
| harness base (pre-tilt Ŝ) | `/tmp/sf_r3x/fresh/h/base.parquet` | Built by `prep.py` in that directory (see below). It is not rebuilt by `refresh.sh`. |

### On the VM (`sf-vm`)

| what | path |
|---|---|
| sqlite snapshot | `/tmp/sfdb/live.sqlite3`, an online `backup()` of `/srv/hackathon/apps/market-index/data/live.sqlite3` |
| CSV export | `/tmp/sfdb/r3.csv` |
| live logs | `/srv/hackathon/apps/second-foundation-quant/runs/live/{shat_final,v2rb_shat,pnl,leaderboard}.jsonl` |

## Rebuild the harness base

```bash
cd /tmp/sf_r3x/fresh/h && ~/projects/personal/second-foundation-quant/.venv/bin/python prep.py
```

Run it from that directory, because the scripts load siblings by relative path.

## Gotchas

- **`shat_final` is post-tilt.** It logs Ŝ after the shape and jump tilts, and at night under njump it logs the jump alone. Pre-tilt Ŝ = `s_post − (2·shape + jumpMW·z·w)·1.56`, using the live shape for the day from `live_shape.json`.
  - Checked at the 04:19 refresh: the regression slope is 1.557 (expected 1.56), the placebo slope is 0.005, and night z matches live exactly on 414 hours.
- **The dashboard API may return 500 "disk I/O error".** Its container cannot read `/market-index`. The VM disk is fine. `refresh.sh` avoids the API by exporting from the sqlite snapshot.

## Day-ahead bid curves: none after 2027-04-04

Checked on 2026-11-29. The only curves are the local `data/orders_decode/curves` + `data/sf_shadow/curves` (2025-05-16..**2027-04-04**). Every VM source was checked and none has post-April curves:

- **market-index sqlite** (`games`, `releases`, `hourly`, `briefs`):
  - `releases` payloads hold `market`, `outlook`, `own_results` and `realised_fundamentals` only. Zero rows contain `cumulative_supply`.
  - `briefs` hold outlook and constraints only. Zero curve rows.
- **market-index `data/history/bf318d…/day_ahead_curves`**: pre-game history only, 2023-01..2024-12 (24 monthly parquets).
- **bot**: the journal never mentions curves, and `runs/live` has no curve files.
- **the VM's SF repo**: `data/sf_shadow/curves` and `data/orders_decode/curves` are empty.
- **filesystem**: a search for `curves_2027-0[5-7]*` / `*curves*2027*` found nothing, either on the VM or locally.

Getting newer curves would take a game API call (`research/sf_shadow/run.py`). Research does not make such calls, so curve re-clear tests end at 2027-04-04.

## Update 2026-11-29 ~04:50 UTC: curves after 04-04 are available over GET

The game API `day-ahead-curves` (GET, `GameClient.get_day_ahead_curves`) serves the released curves day by day:

- They are fetched up to **2027-07-30**. The next day is not released yet.
- Requests further ahead fail with 422 ("on or before the reference round's delivery day").
- The files are local and not committed: `data/sf_shadow/curves/curves_2027-04-05.json` .. `curves_2027-07-30.json`.
  They use the same format as the earlier files, so `research/rhat_mm_verify/reclear.py` `curves()` picks them up.
- Fetcher: `research/fresh_data/fetch_curves.py`. It makes one GET per day, at least 2.1 s apart, and skips days already on disk.
  Do not re-run it in bulk: see the warning at the top. Only one day at a time, stop on 429.

This supersedes the section above for the re-clear range.
