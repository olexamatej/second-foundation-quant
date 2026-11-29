# Crowd-Free `R_hat` Convex Two-Sided Market Making (`bot/strategy_rhat_mm.py`)

## Why
On the first 90–127 settled 180 MW rounds (`2026-11-23..2027-03-29`):
1. The 180 MW crowd over-prices the fundamental spread signal (`slope(resid ~ s) ≈ -0.88..-1.03`), leaving one-sided directional strategies near flat (`LIVE_beta05`: `+90 EUR/d`, `LIVE_beta10`: `-119 EUR/d`).
2. `HB14` computed against `DA` (`DA - D_hat`) tracks the crowd's distortion (`gamma = slope((R - R_hat) ~ (DA - R_hat)) = 0.928`), turning `MM` around `d_v2_hb14 + s_v2rb` negative (`-1,779 EUR/d`).
3. Anchoring strictly to crowd-free **Realised Price (`R`)** — using 14-day strictly causal per-UTC-hour `R - r_raw` residual bias (`t + 1h <= gate`) on a 50/50 blend of frozen `v2` (`d_v2 + s_v2r`) and a frozen 2023–24 physical Ridge (`r_arch`) — cuts adverse selection `gamma` from `0.928 -> 0.760` and unlocks `+10.6..+12.9 EUR/MWh` SELL edge when `DA >= R_hat + 20` and `+4.4 EUR/MWh` BUY edge when `DA <= R_hat - 20`.

## Verified 1:1 Re-Clear (`research/rhat_mm/verify_rhat_mm.py`)
Re-cleared on exact live DA curves (stripping our historical `own_mw`) with `bot/strategy_rhat_mm.py` directly:

### Real 180 MW Curves (`n = 127 d: 2026-11-23..2027-03-29`)
| Candidate | `\|MW\|` | `k=0.0087` | `k=0.020` | `k=0.028` | `Δ vs LIVE_β05` | `t` | `ex-top5` | `Sharpe` | `MaxDD` | `180MW Tot` | `Buy / Sell` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE_beta05` | 10.6 | `+164` | `+90` | `+37` | `+0` | `0.00` | `+0` | `+0.13` | `-151k` | `+11,400` | `+65k / -54k` |
| `LIVE_beta10` | 21.2 | `+178` | `-119` | `-330` | `-209` | `-0.18` | `-1,596` | `-0.09` | `-316k` | `-15,120` | `+103k / -118k` |
| **`RHAT_MM_cap180`** | **24.5** | **`+5,601`** | **`+4,929`** | **`+4,453`** | **`+4,839`** | **`+1.77`** | **`+1,311`** | **`+2.61`** | `-301k` | **`+625,926`** | **`+189k / +437k`** |
| **`RHAT_MM_cap120`** | **16.5** | **`+3,957`** | **`+3,653`** | **`+3,438`** | **`+3,563`** | **`+1.98`** | **`+1,259`** | **`+2.87`** | **`-196k`** | **`+463,963`** | **`+152k / +312k`** |
| `RHAT_MM_v2only` | 26.1 | `+4,712` | `+3,960` | `+3,427` | `+3,870` | `+1.33` | `+58` | `+1.95` | `-326k` | `+502,870` | `+137k / +366k` |
| `RHAT_MM_24h` | 29.1 | `+6,153` | `+5,407` | `+4,880` | `+5,318` | `+1.85` | `+1,607` | `+2.73` | `-309k` | `+686,745` | `+232k / +454k` |

### All Live Curves (`n = 579 d: 2025-07-31..2027-03-29`, `@180 MW`)
| Candidate | `\|MW\|` | `k=0.0087` | `k=0.020` | `k=0.028` | `Δ vs LIVE_β05` | `t` | `ex-top5` | `Sharpe` | `MaxDD` | `PosMo` | `BeatLive` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE_beta05` | 9.9 | `+911` | `+845` | `+799` | `+0` | `0.00` | `+0` | `+1.34` | `-151k` | `14/21` | `0/21` |
| **`RHAT_MM_cap180`** | **16.0** | **`+3,734`** | **`+3,374`** | **`+3,119`** | **`+2,529`** | **`+2.91`** | **`+1,755`** | **`+2.68`** | `-301k` | **`16/21`** | **`15/21`** |
| **`RHAT_MM_cap120`** | **10.7** | **`+2,620`** | **`+2,457`** | **`+2,342`** | **`+1,612`** | **`+2.64`** | **`+1,090`** | **`+2.89`** | **`-196k`** | **`16/21`** | **`14/21`** |
| `RHAT_MM_v2only` | 18.1 | `+4,054` | `+3,605` | `+3,287` | `+2,760` | `+2.97` | `+1,933` | `+2.56` | `-326k` | `16/21` | `14/21` |

## Contract & Safety Verification
- `warm()`: `9.9 s` (fits frozen 2023–24 physical Ridge once; zero `live.sqlite3` or network dependency).
- `decide(brief, spreads)` on 25 real 180 MW briefs: **90.6 ms median** (`165.5 ms` max), `341` orders/round, **`0` `bot.run.clip()` drops**, **`0` self-crossings**.
- **Zero cold-start:** seeds `_V2_RAW` from existing live `v2rd._DHAT` + `_v2rb_core.store()`, trading `RHAT_MM_v2only` (`t=+2.97`) on Round 1 and automatically blending in `r_arch` after 3 settled rounds (`72 h`), persisting to `runs/live/rhat_mm_raw.jsonl`.
- **1-line wiring in `bot/strategy.py` (untouched in this PR to avoid merge conflicts):**
  ```python
  from bot import strategy_rhat_mm
  # In decide(): return strategy_rhat_mm.decide(brief, spreads)
  # Optional conservative cap: SF_RHAT_QMAX=120 (or 90)
  ```
