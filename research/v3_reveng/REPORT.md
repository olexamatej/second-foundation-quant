# Leader Reverse-Engineering Report (`v3_reveng`)

*Data: local `data/market_index/live.sqlite3` (`mode=ro`, 14,616 h through `2026-08-31`), 391 live DA curves (`2025-07-31..2026-08-25`), and live `/screen/data` (371 joined 60 MW days through `2026-08-05`). Script: `research/v3_reveng/run_reveng.py`.*

## 1. Key Findings

### A. Live `DA_WEIGHTS` did NOT change — provider skill inverted against them
Regressing zero-price renewable supply (`-490 < p <= 0`) and inflexible demand (`p >= 1199`) on `F1..F4` across all 4 eras (`2025-08` through `2026-08`):
- **Solar DA weights:** `[0.35–0.37, 0.07–0.09, 0.36–0.37, 0.19–0.21]` (matches frozen `[0.366, 0.069, 0.377, 0.188]`).
- **Wind DA weights:** `[0.63–0.65, 0.22, 0.08, 0.08–0.11]` (matches frozen `[0.664, 0.212, 0.054, 0.070]`).
- **Load DA weights:** `[0.25, 0.25, 0.27, 0.23]` (matches frozen equal weights).

Meanwhile, live provider errors permanently inverted relative to the 2023–24 archive (`F1` was best in 2023–24, worst live):
- **2025-08..12 (3,672 h):** `wind (F1−DA)` corr with physical error = **`−0.351`** (`corr(spread) = +0.144`); `wind (F2/F3/F4 − DA)` = **`+0.265..+0.322`** (`corr(spread) = −0.107..−0.126`); `solar (F1−DA)` = `+0.215` (`spread −0.170`), `solar (F3−DA)` = `−0.196` (`spread +0.181`).
- **2026-01..08 (5,832 h):** `wind (F1−DA)` = **`−0.206`**, `wind (F2/F4−DA)` = **`+0.185 / +0.173`**; `solar (F2−DA)` = **`+0.133`** (`spread −0.059`), `solar (F3/F4−DA)` = `−0.114 / −0.099`; `load (F2−DA)` = `+0.030` (`spread +0.061`), `load (F1−DA)` = `−0.033` (`spread −0.067`).

### B. Why `fritezovane opice` (+2.42M @60 MW, Sharpe 3.45) crushes us (+1.18M)
- On the top 15 divergence days (`+72k..+159k` EUR swings), our frozen 2023–24 `v2` held the **wrong sign** on massive wind/solar surprise days (`2026-06-26` `−83k vs +76k`, `2026-01-22` `−94k vs +58k`, `2026-06-13` `−40k vs +82k`, `2025-09-14` `−78k vs +30k`, `2026-04-05` `−35k vs +40k`).
- In `2026-04..08`, even on the 105 days with `NIGHT_OFF_UTC` active (`n_own == 18`), `fritezovane opice` (`+13.3k/d`) and `Els` (`+14.0k/d`) still beat us (`+7.4k/d`) by `+5.9k..+6.5k/d` — the gap is primarily daytime model calibration & execution, not nights.

### C. Gate-legal `D−1 00–11 UTC` physical & crowd persistence
- `D−1 morn e_solar → D e_solar`: `corr = +0.287 (t = +3.69)` in 2025 and **`+0.271 (t = +4.13)`** in 2026.
- `D−1 morn e_load → D e_load`: `+0.149 (t = +1.86)` in 2025 and **`+0.163 (t = +2.42)`** in 2026.
- `D−1 morn crowd residual → D crowd residual`: `+0.230 (t = +2.92)` in 2025 and **`+0.407 (t = +6.54)`** in 2026.

### D. Field order books are 100% two-sided around clearing
- Across all 4 eras (`2025-08` through `2026-08`), **100.0%** of hours have `≥60 MW` of team-sized limit orders (`<= 60.1 MW`) on **both** sides within ±50 EUR of clearing (in `2026-05..08`: avg **1,084 MW / 71.1 sell orders** and **1,250 MW / 161.1 buy orders**), flattening average `|ΔDA(180 MW)|` from `1.47` down to **`0.98 EUR/MWh`**.
