# STATE.md — 180 MW Endgame Snapshot

**Final result (2026-11-29).** Team Bahňáci.cz (`bahnaci.cz`) finished **2nd overall** at the Second Foundation Quant Hackathon. The standings and bot configuration below document an in-competition snapshot. See the [project overview](README.md) for the final recap.

*Last updated: 2026-11-29 02:15 UTC (03:15 CET) · Round 583 · Delivery day `2026-08-05` · 180 MW starts `03:00 UTC / 04:00 CET` (720 rounds, 79.7% of total MW-rounds).*

## 1. Deployed Bot During the Endgame
- **Selector:** `bot/strategy.py` → `v2rs-kguard-nosolar-thermal-nuc-h13-nonight-q60` (+ `HB14` per-UTC-hour `DA−D̂` bias enabled in `1b2ef60`)
  - Core model: frozen 2023–2024 linear Ridge (`bot/_v2_core.py`, `cutoff = min(gate, 2024-12-31)`) + lag-1 (`v2r`) + per-hour `D̂` bias (`v2rd`, 14d) + 10d EWMA drift (`v2rb`, `K=0.5`, solar off) + nuclear return (`thermal_merit`) + H13 split ladder (`v2rs`, `WEAK_S=13`).
  - **HB14 evidence at 60 MW.** Re-clearing the actual orders with only their limit prices shifted by the reconstructed HB14 correction added an estimated **€62,086 over 30 live days** (Aug 10–Sep 8, 2026), or **€2,070/day** at realised-impact K = 0.02. The dev gate returned **FAIL / NOISE**. Removing the five best days gave **−€822/day** across the remaining 25. [Experiment](research/_archive/hb14_single_writer/README.md#conditional-estimate--positive-dev-gate-fail--noise) · [Verified run](runs/summary/20261129T025536Z_dev_hb14_conditional_f8d38e.json)
  - **Active guards:** `NIGHT_OFF_UTC = 00–05 UTC`, `QMAX_MW = 60.0` (intentional defensive cap managed by ramsay for the 180 MW transition).
  - **Single writer:** runs on ramsay's machine. Never start `bot/run.py` or call write endpoints elsewhere.

- **2026-11-29 06:05 UTC — summer solar leg `-sb12` pushed (c473f59), awaiting ramsay's pull.** C2_12 (`bot/solar_bias.py`) adds `clip(−12·b3·w_h, ±60)` MW in months 4–9, where b3 is the D−4..D−2 mean 08–15 UTC realised − DA-view solar. It is a market-order increment netted into the unified ladder. Realised solar is captured from round data through a `merge_live` tap, so no restart is needed. The leg starts about 2–3 rounds after the reload. Rollback: `SOLAR_BIAS_GAIN = 0.0`. [Re-clear evidence](research/s_c2_reclear/README.md) · [integration tests](research/summer28_solar/README.md)

## 2. Live Standings & Gap (Round 582, `hackathon.ana.secfo.dev/screen/data`)
- **#8 / 21 (`bahnaci.cz`):** `+2,082,072 EUR`
- **Leaders:** `#1 Els Quantre Fantàstics` (`+3.16M`), `#2 fritezovane opice` (`+3.03M`, 60 MW Sharpe `3.45`, lowest corr to us `0.53–0.59`), `#3 Gaians` (`+2.73M`).
- **Gap to #1:** `−1.08M EUR` = **`~1,500 EUR/day`** over the 720 rounds at 180 MW. Completely recoverable if we close the structural edge gap.
- **Where we lose at 60 MW (360d):** Wind days (`+3.5k/d` vs top-3 `+7.2..7.8k/d`), one-sided buy days (`−2.7k/d` vs `Gaians +7.0k`, `fritez +3.0k`), one-sided sell days (`+6.8k/d` vs `Els +15.2k`).

## 3. Verified Live Market Physics (2025–2026)
- **Dual price impact confirmed:** `K_total ≈ 0.028–0.029 EUR/MWh/MW` (`k_DA ≈ 0.0086`, `k_RT ≈ 0.0195–0.022`). At 60 MW, `corr(Ŝ, crowd) ≈ 0.77`, crowd taxes **54–58%** of the `v2` slope (`K_br · slope ≈ 0.54`).
- **2026 forecaster skill inversion:** In live `2026-05..07`, **`F2` is best on all three technologies** (solar `MAE 1239` vs `F4 1505`; load `MAE 648` vs `750–781`; solar/load `R²(actual - da_view)` jumped 4× to `0.11 / 0.09`). Wind `da_view` bias rose to `+931 MW` (`−17.8 EUR/MWh`), while crowd residual averaged `+11.1 EUR/MWh`.
- **Live order books evolved:** `2026-08-04` curves show `150–185` team-sized buy orders and `43–78` sell orders within ±50 EUR of clearing (dense limit ladders, not just floor/cap market orders).
- **180 MW risk:** If crowd scales ~1.7–2.4× at 180 MW, consensus `Ŝ`-following crosses `tax_share > 1.0` and flips to negative EV (`−10k..−29k/day` uncapped).

## 4. Confirmed Dead-Ends (Do Not Re-Test)
Full archive: [docs/FINDINGS_ARCHIVE.md](docs/FINDINGS_ARCHIVE.md).
- Solar geometry overlay (`SF_V2RB_SOLAR`): negative live (`hit 36.6%`).
- Daily `wind_level` overlay: lost live (`−3.9k/d`, `t −2.50` in Aug–Sep refresh).
- Naive online refit directly on noisy crowded `spread` (`wrong_side_fix`, `sf60_refit`): overfits regime shifts.
- Flat inverse-MSE provider weights (`sf_r6_pv`), uncertainty size cuts (`sf_r6_un`), edge deadzones, sell-haircut, lag-1 full-day switch, crowd-fade on 60 MW, single-parameter thermal scale-up (`sf_r6_th`), weak-`Ŝ` flips for decorrelation (`sf_r7_rk`: hurts EV and raises corr).

## 5. Active 180 MW Workstreams & Canonical Data
- **Canonical live dataset:** build once with `.venv/bin/python scripts/build_canonical_live.py` → `data/canonical/{live_hourly,team_daily}.parquet` (reads `data/market_index/live.sqlite3` read-only, `data/orders_decode/curves/`, and `/screen/data`).
- **Active research:**
  - `research/v3_reveng/`: reverse-engineering `fritezovane opice`, `Els`, `2Good2BeTrue`, live `DA_WEIGHTS` drift, and two-sided curve fingerprints.
  - `research/v3_proto/` + `bot/strategy_v3_clean.py`: clean-slate `v3` (live-calibrated physical `actual - DA_live_view` Ridge+GBDT, commodity-anchored `R̂`, two-sided fair-value ladders, `s_common` vs `s_alpha` split).
  - `research/sf_r6_180/`: live 180 MW monitor (`tax_share`, `corr(Ŝ, spread)`, curve re-clear).
