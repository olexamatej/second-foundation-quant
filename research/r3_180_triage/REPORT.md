# R3 (180 MW) Loss Diagnosis & SHB21 Single-Lever Mitigation

*Date: 2026-11-29 · Scope: Full live dataset `2025-01-01..2027-02-21` (782 days: 365d 2025 + 326d 2026 R2 + 91d R3 180 MW).*

## 1. Diagnosis (Fresh R3 180 MW)
- **Wind signal fully crowded out:** In R3, wind forecaster deviations (`F1..F4 − DA_view`) keep physical skill (`r(act − DA) = ±0.28..0.31`) but have **`r(spread) = -0.014..+0.013`** (~0.00).
- **Crowd tax correlation:** `r(Ŝ, fund) = +0.325`, but `r(Ŝ, crowd_residual) = -0.520` (`-0.685` night, `-0.632` evening, `-0.540` midday).
- **Primary euro leak:** Midday (`09–14 UTC`) lost **`-102.9k EUR`** (`mean(Ŝ) = +13.7` vs `mean(spread) = -12.5`, crowd residual `-19..-29 EUR/MWh`) and evening (`19–23 UTC`) lost **`-53.0k EUR`**.

## 2. Candidate: `SHB21` (`bot/strategy_v2rs_shb21.py`)
Single-lever, strictly gate-causal (`delivery_end <= gate_utc`) per-UTC-hour 21-day trailing mean `spread − Ŝ_base` adjustment (`k = 0.50`, clipped to `±30 EUR/MWh`, min 5 settled days per hour), keeping `SIZE_BETA = 0.05` and all other live flags unchanged.
- **Hot-reload bootstrap:** Seeds `_SHAT_BASE` from existing pre-SHB rows in `runs/live/shat_final.jsonl` + dedicated `runs/live/shat_hb21_base.jsonl` (zero cold-start delay, zero feedback loop).
- **1-line rollback:** `SHAT_HOUR_BIAS_DAYS = 0` (bit-for-bit identical to `bot/strategy.py`).

## 3. Impact-Aware Evaluation (`eval_full_live.py`, `K_self ∈ {0.0087, 0.020, 0.028}`)

| Slice | Current `b=0.05` | `+ SHB21 (k=0.50)` | Paired Δ (`K=0.020`) | t-stat | ex-top-5 | H1 Δ / H2 Δ | Months `+/-` | Sharpe | MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **2025 live (365d)** | `+730.1k` | `+782.3k` | `+143 €/d` | `+0.73` | `-45.5k` | `+72 / +214` | `5/7` | `3.66→3.59` | `-76.5k→-87.9k` |
| **2026 R2 60 MW (326d)** | `+342.0k` | `+427.0k` | `+261 €/d` | `+1.15` | `+4.9k` | `+402 / +119` | `7/4` | `1.16→1.40` | `-131.8k→-142.1k` |
| **R3 180 MW (91d)** | `-21.1k` | `+142.7k` | **`+1,801 €/d`** | **`+2.31`** | **`+74.8k`** | **`+1,087 / +2,499`** | **`4/0`** | **`-0.22→+1.32`** | **`-172.1k→-151.2k`** |
| **ALL LIVE (782d)** | `+1,051.0k` | `+1,352.0k` | **`+385 €/d`** | **`+2.40`** | **`+192.1k`** | **`+121 / +648`** | **`15/11`** | **`1.72→2.08`** | **`-172.1k→-151.2k`** |
| **ALL LIVE (clip ±30)** | `+1,051.0k` | `+1,338.8k` | **`+368 €/d`** | **`+2.47`** | **`+191.1k`** | — | — | **`+2.08`** | **`-148.0k`** |

### R3 Hour-Block Attribution (91d, `K_self = 0.020`)
- Morning `06–08`: `+109.7k → +117.0k` (`+7.3k`)
- Midday `09–14`: `-102.9k → +25.5k` (**`+128.4k`**)
- Afternoon `15–18`: `+25.0k → +28.4k` (`+3.4k`)
- Evening `19–23`: `-53.0k → -28.2k` (**`+24.8k`**)

### Crowd-Overshoot Stress (R3 91d, `K_self = 0.020`)
- `×1.0`: `Δ = +1,801 €/d (t +2.31)`
- `×1.7`: `Δ = +1,970 €/d (t +2.55)`
- `×2.5`: `Δ = +2,163 €/d (t +2.81)`

## 4. Killed Alternatives (Full 782d Live)
- `dz20 (b=0.05)`: `-409 €/d (t -2.27, 9/17 months)` — R3 overfit.
- `soft_dz15 (b=0.10)`: `-395 €/d (t -2.18, 8/18 months)` — R3 overfit.
- Hardcoded `midday_buy_off (09–14)`: `-942 €/d (t -2.02)` on R2 Aug–Nov.
- Day-mean `Ŝ` demean (`α = 0.5 / 1.0`): `-230 / -658 €/d` on R3.
- Night on (`00–05 UTC`): `-211 €/d` on R3.
