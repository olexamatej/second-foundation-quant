# Weekday and public holiday study

The archive covers 365 complete UTC delivery days from January 1 through December 30, 2024. The live snapshot covers 134 settled UTC delivery days from January 1 through May 14, 2025. The replay uses solar-enabled v2rs with one order and a 20 MW cap per product. The archive scorer clears against historical auction curves with modelled impact. The live shadow scorer fills at the observed clearing price.

- The weekday CSVs contain mean day-ahead and realised prices, mean signed and absolute hourly settlement spreads in EUR/MWh, and mean replay PnL in EUR/day. Spread is realised minus day-ahead.
- The hourly CSVs show mean spread by UTC hour and weekday.
- The holiday CSVs cover 250 canonical country and territory codes. The `pattern` column identifies codes with identical holiday dates within the panel. The effect columns estimate the change in daily market price or spread in EUR/MWh on public holidays, after controlling for weekday and year-month. The `r` columns give partial Pearson correlations. Four calendars have no observed holiday dates in each panel. P-values use a Newey–West variance estimate and require at least eight holiday dates and eight comparison dates. The Bonferroni adjustment covers both outcomes and deduplicates identical calendars within each panel. Sparse estimates and shared holiday dates limit interpretation.

Public and observed dates come from python-holidays 0.109. The release gives retrospective holiday dates and may include holidays announced after a historical gate. UTC delivery dates are used uniformly, including for jurisdictions with multiple time zones. The model flags modify only the final spread ridge. The seven-day flag adds day-of-week contrasts within each six-hour UTC block. The holiday flag adds the unweighted share of calendars observing a holiday in each block.

## Reproduce

Use the live market index to export released hourly prices and original gate briefs on the current history revision. The study input `data/market_index/calendar-live-2025-05-14.json` has SHA-256 `5d7732ea9b2a39238dc650c4fa1c5c558bbba2d9c062e7ff08b4086430d8110e`. See the [market index runbook](../../docs/INFRASTRUCTURE.md#live-market-indexer).

```sh
uv pip install --target /tmp/sf-calendar-deps holidays==0.109
export PYTHONPATH="/tmp/sf-calendar-deps${PYTHONPATH:+:$PYTHONPATH}"
export OPENBLAS_NUM_THREADS=1
export SF_SWARM_LIVE=data/market_index/calendar-live-2025-05-14.json
for panel in archive live; do
    .venv/bin/python -m research.scripts.calendar_study "$panel"
    .venv/bin/python -m research.scripts.calendar_study "$panel" --ablate
done
```

The baseline profiles are from archive run `20261128T214837Z_dev_v2rs_solar_e7335c` and live run `20261128T214837Z_dev_v2rs_solar_f22468`. See [FINDINGS.md](../../FINDINGS.md) for the replay decisions and run IDs.
