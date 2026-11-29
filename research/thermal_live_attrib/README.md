# thermal_live_attrib: nuclear overlay on/off on live days with gate-time feeds

Result: KILL as a live-validated edge (FINDINGS.md `thermal-nuc-live-feeds`). On minus off: full live -90 EUR/day (t -1.05), Sept-onward +30 (t 0.22); archive +669 (t 3.22) not replicated.

`market_full` briefs carry no `_forecasts`/`_notices`, so the overlay returns exact zeros there and the base falls back to the no-extras model. This panel attaches retrospective GET-only feeds, filtered per gate, to `wind_tail_replay`'s live panel (observed-price fills, no re-clearing).

1. Pull feeds: `research/scripts/live_impact/fetch_feeds.py 2026-02-09` (forecasts `[D, D+1)`, notices `[D-1, D+1]` like `bot/run.py:140`).
2. `build_feeds.py FORECAST_DIR NOTICE_DIR` writes `sf_harness/problems/_thermal_live_feeds.py` (hourly-mean forecasts, verified against `forecast_runs_hourly` on raw rows).
3. `submit.py {full,sept} {on,off}` sends dev jobs with a job-scoped registry (`thermal_live_full`, `thermal_live_sept`); the shared registry is untouched.

Runs: full on `20261129T005357Z_dev_thermal_nuc_attrib_dbf66a`, off `..._d52bd6`; Sept on `..._d07293`, off `20261129T005401Z_dev_thermal_nuc_attrib_229f66`. The full run's Sept slice equals the Sept run exactly.

## Extension to 2026-04-24 and vintage audit
`vintage_audit.py` compares the pulled forecast runs with the gate-time `outlook` captured in each round brief (public failover API): the latest pre-gate run (lead 1 h) matches the capture exactly (mean abs diff 0.000 MW, 100% of cells within 0.1 MW) on 150 audited days (74 new, 76 old); leads 9 and 17 are earlier runs and cannot be verified from the capture. Matrix arms are submitted with `submit.py ARM,ARM,...` from one bundle (`code_sha256` equal).
