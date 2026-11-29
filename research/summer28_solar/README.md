# summer28_solar: summer solar R̂ shift for the 2028 summer

> **Deployed instead (c473f59, user's choice 2026-11-29):** the C2_12 solar-bias leg from `research/s_c2_reclear` (exact curve re-clear PASS_A), in `bot/solar_bias.py`, wired through `bot.strategy._with_solar_bias`. The leg is active in months 4–9 and is tagged `-sb12`. Rollback: `SOLAR_BIAS_GAIN = 0.0`. `test_solar_bias.py` reproduces the research legs exactly on summer 2027: 2,265 of 2,265 hours, with a difference of 0 MW. Exact netting puts the net position within 0.06 MW of book + leg, clipped. The combined R̂ shift below (`bot/solar_summer.py`) is **not** wired. Its provider-reweight half belongs to a family that `research/t_solar_hunt` killed on exact re-clear.

Research only. Nothing live changed. The candidate module is `bot/solar_summer.py`, which is OFF unless `SF_SOLAR_SUMMER > 0`. This is a separate study from `research/summer_solar/`, which another agent owns.

Data: the mirror's R1/R2/R3 analysis CSVs (2025-01-01..2028-04-03) plus the 2023–24 archive. They load through `load.py` into `/tmp/ss28/work`, and every script reads from there. No curves exist on this machine, so all PnL figures here are a **fixed-price, linear-impact proxy**: an increment to the realised net positions of `q·(spread − K·(net+q))`. That makes them diagnostic only under AGENTS rule 4.

## What summer looks like (180 MW, `diag1.py`, `diag4.py`)
- R3 summer 2027 averaged €6.8k/day. Winter 2027 averaged €14.3k/day and Q1 2028 €14.4k/day. The bot versions differed between those periods, so this comparison is confounded.
- In summer, solar error (actual − DA view) is the dominant daytime driver. Its correlation with the spread is −0.62 in 2023, −0.69 in 2024, −0.69 in 2025, −0.75 in 2026 and −0.75 in 2027. The slope is about −0.017 €/MWh per MW (`diag2.py`).
- The hourly shape bias is the same every summer. Forecasts are too low at 05–07 UTC, too high at 09–13 UTC and too low again at 15–18 UTC. Mean spreads follow it. The live per-hour EWMA bias already covers the mean shape.

## Signals tested (walk-forward, live summers 2025/26/27, archive 2023/24 sign check)
| Signal | Physical skill | Spread residual | Verdict |
|---|---|---|---|
| Provider deviation `β·(p−dav)`: p1 good, p3 anti-informative in live only (`diag3.py`) | corr(ŝ, err) 0.09–0.17 | −0.07..−0.13 | weak alone (`overlay.py`: t<1, ex5<0) |
| Under-dispersion `dav − EWMA5(dav)`, i.e. the S8 family (`calib.py`) | corr 0.09–0.30 | −0.05/−0.12/−0.15/−0.14/−0.08 | consistent sign; prior HOLD |
| D−1 morning error persistence (`persist.py`) | corr 0.10–0.16 | ≈0 | KILL: already priced |
| **Combined `COEF_ANOM·f_anom + COEF_PROV·f_prov`** (`combo.py`) | — | — | **HOLD / opt-in bet** |

Combined, as an R̂ shift clipped to ±15 € and mapped at about 5 MW per € (ladder density at 180 MW, 1/3 of that at 60 MW). Each row is a proxy increment to actual positions, at K = 0.02:

| Summer | €/day | t | ex-top-5 | Monthly signs |
|---|---:|---:|---:|---|
| 2023 archive | +442 | 1.40 | +44 | 5/6 + |
| 2024 archive | +522 | 1.85 | +223 | 5/6 + |
| 2025 live 20/60 MW | +390 | 1.83 | +56 | 5/6 + |
| 2026 live 60 MW | +384 | 1.02 | −61 | 3/6 + |
| 2027 live 180 MW | +1,672 | 1.11 | +222 | 3/6 + (Apr +7.6k, May −3.9k, Jun +9.9k, Jul −5.1k, Aug +2.9k, Sep −1.0k) |

- z across the five summers is 3.2. The sign is the same at K = 0.0087 and K = 0.028.
- **Against:** Jul–Sep 2027, the newest summer quarter, averaged about −€1.1k/day. 2026 ex-top-5 is negative. There is no curve re-clear. The current R̂ arch/v2 models already respond to dav, using archive coefficients, so some of this effect may already be counted.

Walk-forward coefficients are stable (€/MWh per MW):

| Fitted on | f_anom | f_prov |
|---|---:|---:|
| 2025 | −0.0050 | −0.0028 |
| 2025–26 | −0.0056 | −0.0136 |
| 2025–27 (used) | −0.0040 | −0.0085 |

## Module and parity
- `bot/solar_summer.py` persists the per-hour dav and ŝ to `runs/live/solar_summer_hist.json`. On a cold start it seeds from read-only live.sqlite3 briefs. It needs 7 prior days, otherwise it returns 0.
- `parity.py` checks the module against the pandas research formula on May–Aug 2027. Correlation is 0.99994 and the largest difference is €0.37, which comes from the 30-day history truncation. The shift SD is €6.6.
- Proposed integration, not applied: in `strategy_rhat_mm.decide_unified`, set `extra = extra + solar_summer.shift_eur(brief, times, store=store_load)` and run with `SF_SOLAR_SUMMER=0.5` or `1.0`. Rollback: `SF_SOLAR_SUMMER=0`.
