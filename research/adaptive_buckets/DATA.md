# adaptive_buckets: Data (draft)

Build: `.venv/bin/python -I research/adaptive_buckets/build.py` writes `data/adaptive_buckets/panel.parquet`, plus
`shat_log_pretilt.parquet` (the audit trail of the tilt removal). The harness is in `lib.py`. The checks are in
`sanity.py`, with output in `out_sanity.txt`. Inputs are read-only. No game API, no SSH.

## Panel
- One row per complete (day, h), UTC delivery hour.
- A complete day has 24 settled spreads and Ŝ on all 18 day hours 06–23.

| column | meaning |
|---|---|
| `y`, `da` | realised spread, DA price (EUR/MWh) |
| `n` | our logged net MWh. It is 0 in hist |
| `S_pre` | gate Ŝ **before** the shape/jump tilts. Use this |
| `S_log` | Ŝ as logged (post-tilt in r3 from 03-08). For audit only |
| `z` | midnight wind jump z per day: (provider-mean forecast(D,00) − forecast(D−1,23) − 300)/2300 |
| `shape14` | live `hour_shape()`: mean over D−15..D−2 (days with ≥20 settled h, ≥7 such days) of y_h − day mean |
| `dtype` | 0 workday, 1 Saturday, 2 Sunday or holiday (a holiday on a Saturday counts as 2) |
| `is_hol` | holiday flag |
| `dow` | weekday 0–6 |
| `strategy`, `tilt_src` | live log rows only |

## Eras
The era is set by date. The krejzac `cap_mw` says 20 for 2025-11-03..11-30, but our net reaches 60 MW there, so that
label is a mislabel and those days count as r2.

| era | cap | dates | days | holidays / Sat / Sun+hol days |
|---|---|---|---|---|
| hist | 180 (scored) | 2023-07-01..2024-12-30 | 549 | 25 / 76 / 102 |
| r1 | 20 | 2025-01-01..2025-07-30 | 211 | 9 / 29 / 38 |
| r2 | 60 | 2025-07-31..2026-11-22 | 474 | 19 / 67 / 86 |
| r3 | 180 | 2026-11-23..**2027-04-04** | 133 | 6 / 18 / 25 |

**Why r3 stops at 04-04.**
- The krejzac mirror has spreads to 2027-06-28, and the released curves reach 2027-06-17.
- Gate Ŝ exists locally only to 2027-04-04. After that the live writer moved to the VM, and the VM's
  `shat_final.jsonl` is reachable only over SSH.
- The VM dashboard API was tried with read-only GETs, cached in `data/adaptive_buckets/vm/`. It gives the gate brief and
  the submitted orders, but the bot signal is `internal_signal: null, "not_persisted"`.
- From 04-05 the orders come from the netted book + R_hat blend ladder, so Ŝ cannot be recovered from them.

## Sources
- **Spreads, DA, our net, cap:** krejzac mirror `data/krejzac/days/*.json` (909 days, 2025-01-01..2027-06-28).
- **Wind forecasts for z:** VM `rounds/*/analysis` CSVs cached in `data/opp180_jump/` (to 2027-06-29). Hist uses the
  archive `prices_hourly` `wind_forecaster_1..4`.
- **Ŝ:**
  - r1/r2 up to 2026-06-28: `data/dayside3_field/hourly.parquet` `s`. It matches `deep_audit/r4_E2` `s_final` (corr 0.999)
    and the overlapping live log (corr 0.997).
  - 2026-06-29..2027-04-04: `runs/live/shat_final.jsonl`, using the last aligned row per day.
  - hist: `data/dayside2_size/hist.parquet` `S`.
- **Hist spreads:** archive `prices_hourly` 2023-07..2024-12. There are no teams, so `n` = 0.

## S_pre reconstruction
- `bot/strategy.py` shifts the logged Ŝ by `tilt_mw·2K/β`, where `tilt_mw = SHAPE·shape_h + JUMP·z·w(h)` on all 24 h.
- The strategy name tells which tilts were on. The local log only ever has:
  - `shape14x2`: 03-08..03-10 and 03-19..04-04.
  - `jump20`: 03-29..04-04.
  - No `njump` row.
- β comes from the `-b…` tag (0.025 on every tilted row). K = 0.0195.
- **Shape values:**
  - Where the bot printed "hour shape:" in `runs/live/bot.out` (03-19..04-04), the printed shape agrees with our
    recomputed shape14 within its 1 EUR rounding on 100 % of hours. We subtract the exact recomputed value.
  - 03-08..03-10 has no printed line, so the recompute is used there.
- **Jump:** z is taken from the bot's printed z. It matches ours within 0.004. 03-29 printed "off", so no jump was
  removed that day.
- **Check:** we regress (Ŝ − `v2rb_shat` pre-overlay Ŝ) on [1, shape14, z·w].

  | | shape coefficient | jump coefficient |
  |---|---|---|
  | S_log | 3.10 | 18.95 |
  | S_pre | 0.00 | −0.02 |
  | expected tilt | 3.12 | 31.2 |

  - The S_log jump coefficient sits below the expected 31.2 only because 03-29 was off.
  - corr(Ŝ, v2rb) rises from 0.25–0.37 (S_log) to 0.99 (S_pre) on the tilted days.
  - No shape or jump residue is left.

## Holidays (`build.holidays`, the same set as `research/e180_calendar/cal.py`)
- **CZ:** 1-1, Good Friday, Easter Monday, 5-1, 5-8, 7-5, 7-6, 9-28, 10-28, 11-17, 12-24, 12-25, 12-26.
- **DE nationwide, added:** 10-3, Ascension (Easter +39), Whit Monday (Easter +50).
- Weekend holidays still get `is_hol`, and they count as dtype 2.
- This is not the bot's 5-date `HOLIDAY_LOAD_ADJUSTMENT` set.

## Caveats
- The proxy books ignore the holiday load shift, the R_hat blend, HB14 ladder fills and limit prices. BUY_OFF is none.
- r3 proxy book vs logged live PnL: corr 0.08. This is expected, because live traded a different book (β 0.10 → 0.05 →
  0.025, night off, buy block).
  - The proxy of the book that was live at the time (β from the name, S_log, night 0) has corr **0.988** with
    `pnl.jsonl`.
  - Σn·y reproduces the logged PnL exactly (corr 1.000).
- `n` comes from the krejzac mirror. Hist has no impact term from our own logged net.
- Re-clear: the released curves cover 607 of the r2+r3 days, all 133 r3 days among them. The curve DA matches the
  actual DA (median |Δ| 0).
- Live days dropped as incomplete (missing Ŝ or hours): 2026-03-17..03-21 and 2026-10-03. r1 has 8 days without shape14 (the start) and 1 day without z.
