# sf_r2_fc: live forecast runs backfilled; forecasts do not explain the leaders' edge. VERDICT: nothing deployable

Read-only: GET calls only, no orders sent, no sf-* service touched. Raw data is in `data/live_forecasts/` and is not committed.

## 1. Backfill: possible (so the logger patch from task 2 is not needed)
- `get_forecasts(d, d+1)` serves **past** delivery days for the whole live game (checked 2025-01-01..2025-10-30 so far; `fetch_fc.py` keeps running to 2026-01-25). Each day has 3456 rows: 3 techs × 4 forecasters × 3 runs × 96 quarter-hours.
- Runs are issued at **D−2 19:00, D−1 03:00 and D−1 11:00 UTC** (lead 17, 9 and 1 h before the gate). These are exactly the runs `bot/features.gate_inputs` uses. **The API serves no post-gate runs**: `dropped_post_gate` = 0 on every day, and `issue_check.csv` confirms max issue ≤ gate. `create_date_utc` is kept on every row. Outage notices are kept only if `published_utc ≤ gate`.
- Files: `data/live_forecasts/<day>.json` (raw), `live_runs.parquet` (tidy rows), `live_feat.parquet` / `hist_feat.parquet` (hourly features). The history archive has the same three runs (`data/history/*/forecasts`), and `feats.py` builds both datasets with the same code.

## 2. Features (gate-legal; DA_WEIGHTS blend of the 4 forecasters per run)
- `<t>_lvl`: latest run (r1).
- `<t>_d9`: r1 − r9 (latest vs previous run).
- `<t>_d17`: r1 − r17 (vs the D−2 evening run).
- `t` ∈ {solar, wind, load, res}, where res = load − wind − solar.
- `res_dod`: res r1(D) − res r1(D−1, same hour).
- `res_anom` / `wind_anom`: r1 minus the trailing 7-day same-hour mean of earlier days' r1.

## 3a. Leaders' decoded direction (re4 panel, 05-16..10-15, day-grouped 5-fold logistic regression)
| team | days | sign(Ŝ) acc | CV Ŝ | CV Ŝ+fc | CV public | CV public+fc | day-paired t (public+fc − public) | opp-Ŝ share | €/MWh on opp-Ŝ hours | flip AUC: abs(Ŝ) only | flip AUC: fc+Ŝ |
|---|---|---|---|---|---|---|---|---|---|---|---|
| aLLMonds | 123 | .744 | .743 | **.801** | .791 | .825 | **2.35** | .26 | **+5.7** | .73 | .54 |
| gex | 132 | .763 | .763 | **.809** | .774 | .811 | **2.74** | .24 | **+3.3** | .69 | .54 |
| Els | 76 | .788 | .791 | .814 | .799 | .826 | 2.42 | .21 | −3.6 | .73 | .56 |
| nahé opice | 134 | .776 | .767 | .782 | .788 | .796 | 0.88 | .22 | +0.4 | .72 | .59 |
| Mixstars | 75 | .751 | .824 | .858 | .841 | .857 | 1.25 | .25 | −2.7 | .70 | .73 |
| 2Good | 65 | .618 | .846 | .831 | .850 | .839 | −0.84 | .38 | −1.4 | .61 | .79 |
| us | 65 | .945 | .946 | .945 | .950 | .944 | −1.03 | .06 | +11.0 | .91 | .50 |

Reading:
- Forecast features add **+4–6 pp** of predictability for aLLMonds and gex beyond Ŝ. That is significant: day-paired t 2.4–2.7.
- They do **not** pick out the profitable hours where those leaders oppose Ŝ. For those hours (+5.7 / +3.3 €/MWh) the flip AUC from forecast features is 0.54, against 0.69–0.73 from |Ŝ| alone. The leaders flip mostly when |Ŝ| is small.
- So the leaders' edge on opposing hours is **not** in public wind, solar or load forecasts.

## 3b. Realised spread beyond our Ŝ (OLS s ~ Ŝ + z(f), day-clustered t)
| feature | hist 550 d: t beyond Ŝ | hist Nov–Jan (153 d) | live 03-15..10-14 (215 d) |
|---|---|---|---|
| wind_d9 | −1.10 | −1.10 | **+1.61** |
| res_d9 | +1.03 | +1.44 | −0.79 |
| res_dod | −1.55 | −1.25 | −0.13 |
| wind_anom | +0.81 | +1.23 | +1.80 |
| load_lvl | −0.80 | −2.10 | −0.44 |
| res_lvl | −0.01 | −1.50 | −1.03 |

- Raw, the features are strong on history (res_d9 t 7.1, wind_d9 −5.5). **Ŝ already absorbs all of it.**
- No feature has |t| ≥ 2 beyond Ŝ on history. Live has 215 d with Ŝ (corr(s, Ŝ) 0.14 live vs 0.29 history). The signs of the revision features flip between history and live.
- **Nov–Jan live cannot be tested beyond Ŝ:** the local Ŝ log ends 2025-10-14, and spreads after 10-15 cover only 6 days (re7 `mkt.jsonl` → 01-07 overlaps poorly). The history Nov–Jan column is the only seasonal check: there load_lvl/solar_lvl give −2.1/−1.8, so nothing robust.

## 3c. Ŝ corrections Ŝ' = Ŝ + k·f/σ_hist (book H13, leaders60 gate engine on history; live = re4 proxy q = clip(Ŝ'/2K0, ±60)·s)
| candidate | hist engine Δ k€ / t / ex-top5 | hist proxy t | live 2025 proxy Δ / t / ex-top5 (215 d) | live 60 MW (76 d) Δ / t | tier |
|---|---|---|---|---|---|
| res_dod k=−1 | +121 / **2.01** / +53 | 1.59 | −63k / −1.04 / −118k | −86k / −1.73 | **fails A and B** (sign flips on live) |
| res_dod k=−2 | +222 / 1.99 / +106 | 1.73 | −148k / −1.27 / −237k | −161k / −1.70 | fails |
| wind_anom k=+1 | +75 / 1.41 / +22 | 0.44 | +8k / 0.21 / −47k | +15k / 0.64 | fails B (z = 1.15) |
| wind_anom k=+2 | +101 / 1.00 / +8 | 0.32 | −17k / −0.23 / −102k | +15k / 0.40 | fails |

`res_dod` by history quarter (k=−1): 23Q3 −12, 23Q4 +8, 24Q1 +34, 24Q2 +26, 24Q3 −1, 24Q4 +66 k€. Base (H13) is 7947k.

## Ranked candidates
1. **None deployable.** `res_dod` passes history (t 2.0, ex-top5 +) but loses on live 2025 (t −1.0 overall, −1.7 at 60 MW). This is the same history-only pattern as the earlier level/lag rules.
2. `wind_anom` k=+1: same sign on history and live but z = 1.15. Park it.
3. Research value: the backfill and `feats.py` now give gate-legal live forecast runs for all of 2025, so future work no longer needs to treat forecasts as missing. What remains open is Ŝ for Nov–Jan live: recompute Ŝ offline from these runs plus the outlook, since the local Ŝ log ends 10-14.

## Files
`fetch_fc.py` (GET backfill), `feats.py`, `resid.py` (3b), `leaders.py` (3a), `bt_fc.py` (history gate engine), `live_proxy.py`, plus the CSV outputs.
