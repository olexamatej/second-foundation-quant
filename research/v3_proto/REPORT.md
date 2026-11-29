# Clean-Slate Strategy v3 Prototype & 180 MW Verification (`v3_proto`)

*Data: local `data/market_index/live.sqlite3` (`mode=ro`, live through `2026-10-12`), 412 live 60 MW days with real DA curves (`2025-07-31..2026-09-15`, 9,888 h). Scripts: `research/v3_proto/run_proto.py`, `research/v3_proto/verify_mm.py`. Standalone candidate: `bot/strategy_v3_clean.py`.*

## 1. Root Findings (Why Frozen `v2` Bleeds & How `v3` Fixes It)

1. **Frozen `v2` DA anchor is off by 24.17 EUR/MWh live:**
   - `d_cal` (frozen 2023–24 `D̂` + 7d bias): **24.17 EUR/MWh RMSE** on 412 live days.
   - `d_live_hb14` (live recency-weighted DA Ridge, `hl=30d`, + 14d per-UTC-hour bias): **13.57 EUR/MWh RMSE** — nearly **half the error**, unlocking tight two-sided fair-value quoting.
2. **Live physical imbalance training doubles spread correlation:**
   - Training directly on crowd-free live `realised_fundamentals` (`actual − DA_view`) + gate-legal `D−1 00–11 UTC` physical persistence raises `corr(fund)` from `+0.233` (`s_v2rb`) to **`+0.300`** (`s_r120`) and `corr(spread)` from `+0.049` to **`+0.091`** (`+0.171` in 2025, `+0.038` in 2026).
3. **Crowd eats 76.5% of frozen `v2rb` edge (`slope(resid ~ s_v2rb) = −0.765`):**
   - At 180 MW, every one-sided strategy (`LIVE_v2rs_q60`, `base_v2rs_180`, `v3_ens_180`) flips negative (`−3k` to `−29k EUR/day`) if the crowd scales 1.7×–2.5×.

## 2. Real Live-Curve Re-Clear at 180 MW (`412 live days`, `2025-07-31..2026-09-15`)

### Base World (`M = 1.0`) — All 3 `k_RT` Values + Paired Stats vs `LIVE_v2rs_q60`

| Candidate | Avg \|MW\| | `k=0.0087` | `k=0.020` | `k=0.028` | 2025/d | 2026/d | Δ vs Q60 (`k=0.02`) | `t` | ex-top-5 | Mo +/− | Sharpe | MaxDD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE_v2rs_q60` | 31.2 | +2,817 | +2,656 | +2,542 | +5,894 | +796 | 0 | 0.00 | 0 | — | 1.68 | −420k |
| `v2rb_mm12_24h` (bad `d_cal` anchor) | 39.4 | +2,654 | +1,961 | +1,470 | +3,714 | +953 | −696 | −0.52 | −1,622 | 7+/8− | 0.94 | −770k |
| `v3ens_mm12_hb14` (`cd=0.0, m=12`) | 39.1 | **+7,334** | **+6,534** | **+5,968** | **+12,851** | +2,904 | **+3,878** | +1.78 | **+1,805** | 11+/4− | 2.60 | −737k |
| `v3r120_mm16_24h` (`cd=0.0, m=16`) | 27.6 | +6,134 | +5,670 | +5,341 | +9,938 | **+3,217** | +3,013 | +1.74 | +1,355 | **12+/3−** | **3.02** | −450k |
| `v3blend_mm12_24h` | 27.6 | +5,886 | +5,493 | +5,216 | +9,933 | +2,943 | +2,837 | **+2.01** | +1,670 | 11+/4− | **3.14** | −433k |
| **`v3_uncr35_mm12_hb14` (default)** | **34.8** | **+6,587** | **+5,878** | **+5,375** | **+11,050** | **+2,905** | **+3,221** | **+1.44** | **+1,173** | **12+/3−** | **2.56** | −646k |
| **`v3_uncr50_mm10_hb14`** | **41.4** | **+6,821** | **+5,869** | **+5,195** | **+11,613** | **+2,568** | **+3,213** | **+1.26** | **+912** | **11+/4−** | **2.25** | −795k |

### 180 MW Crowd-Scaling Stress (`k_RT = 0.02 / 0.028`, EUR/day)

| Candidate (@180 MW) | `M = 1.0` (flat) | `M = 1.7` (cal ×2) | `M = 2.5` (cal ×3) |
|---|---:|---:|---:|
| `LIVE_v2rs_q60` | +2,656 / +2,542 | −2,954 / −3,059 | −8,756 / −8,852 |
| `base_v2rs_180` | +2,301 / — | −13,376 / — | −29,337 / — |
| `v3ens_mm12_hb14` | **+6,534 / +5,968** | +1,532 / +1,002 | −1,604 / −2,107 |
| **`v3_uncr35_mm12_hb14` (default)** | **+5,878 / +5,375** | **+2,966 / +2,475** | **+1,956 / +1,461** |
| **`v3_uncr50_mm10_hb14`** | **+5,869 / +5,195** | **+3,548 / +2,872** | **+3,855 / +3,155** |

## 3. Standalone Module Verification (`bot/strategy_v3_clean.py`)
- `warm()` completes in `4.39 s`; cached `decide()` runs in **`~152 ms`** per 24-hour round (`480 orders` = 10 buy + 10 sell per hour, **0 crossings**, strict `180 MW` per-side compliance).
- Controlled via env vars without code changes: `SF_V3_CROWD_DISCOUNT` (`0.35`), `SF_V3_HALF_SPREAD` (`12.0`), `SF_V3_SPAN` (`50.0`), `SF_V3_QMAX`, `SF_V3_NIGHT_OFF` (`0`).
