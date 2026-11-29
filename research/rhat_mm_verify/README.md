# rhat_mm_verify: adversarial review of the R̂ convex two-sided MM (commit 966ec86)

Read-only review. No API writes, no bot/ edits, no service touched. Code: `reclear.py`, full output: `out_reclear.txt`.

**Verdict: HOLD as a full replacement of the live book.** At 180 MW the MM ladder is a real, causal, robust edge
over what actually traded, but it fails the 60 MW 2025 half, its first 180 MW half is not significant
(t 0.91, ex-top-5 negative), and the window is only 84 days.

## Data actually used
- The agent API `rounds/r3/analysis` returned `{"error":"disk I/O error"}` (2026-11-29 03:54 UTC). It also serves no DA curves.
- There is no `live.sqlite3` on this machine, so the teammate's `verify_rhat_mm.py` cannot run here. Their numbers were not reproduced 1:1.
- Re-clear window: released curves (`data/orders_decode/curves` ∪ `data/sf_shadow/curves`) for **2025-07-31..2027-02-14**.
  That includes **84 real 180 MW days (2026-11-23..2027-02-14)**, out of the 127 the teammate claims.
- Forecasts, DA and settlement come from the GET round-data caches (`/tmp/sfrefit/rd_*.json`, to 2027-03-27).
- Our own book is stripped order by order from `runs/live/pnl.jsonl`. Self-check: re-clearing our logged book reproduces the
  actual DA in 100% of hours (60 MW 6,534 h; 180 MW 1,512 h) and our net fill in 99.8–99.9%.
- PnL per hour is `q·(R − k·(q − q_own) − cp)`, hours 06–23.
- Stress follows `sf_wind180`: `R' = R − (m−1)·0.029·crowd_h`. `crowd_h` = decoded team fills (`orders_decode.extract_day`, ambiguous fills excluded) minus our logged fill.

## Checks
| # | Check | Result |
|---|---|---|
| 1 | Causality | **PASS**. The bias uses settled hours with `t+1h ≤ gate`. The D−1 morning settlement is released before the gate (FINDINGS_ARCHIVE: the live bot reads market data before the brief). The verify contract masks `spreads` the same way. `recent_spreads` is shift(2). The v2 training end is 2024-12-31 11:00, and the arch Ridge is fit on the 2023-01..2024-12 archive only. No parameter history is visible on the branch (one commit). The module comment says the constants were "verified on 97 real 180 MW curves", so they were selected in-sample. The sensitivity grid below is a plateau, not a knife edge. |
| 2 | Re-clear | **PARTIAL**. Their script cannot run here (no sqlite). My independent re-clear of MM_cap180 on 84 days at k 0.02 gives **+6,906/d** (their 127-day figure is +4,929). The baselines differ: theirs is a synthetic β0.05 book, mine is the logged live book, **−1,374/d**. |
| 3 | Gates | 180 MW Δ vs live, k 0.02: **+8,280/d, t 2.32, ex5 +2,922**. Halves: H1 +4,956 (t 0.91, ex5 −4,505), H2 +11,605 (t 2.52). k 0.0087/0.028: Δ +8,692 / +7,989, t 2.43 / 2.24. Stress Δ: ×1.7 +8,192 (t 2.21), ×2.5 +8,090 (t 1.98). In absolute terms the book goes negative at ×2.5 (−8,777/d; cap120 −5,569/d), but live loses more (−16,867/d). 60 MW curves at a 180 cap vs the logged 60 MW book: 2025 **−2,011/d (t −0.69)**, 2026 +838/d (t 0.51). As a standalone book it is positive every year: +4.3k (2025) and +3.3k (2026). The 2023-24 pre-period was **not run** (time). |
| 4 | vs live now | Baseline = the logged book. That book changed during the window (β 0.10→0.05→0.025, hour shape, wind jump), so the current book itself is not replayed. Combining live + MM (MM in the per-side room left, crossing tranches dropped) adds only **+164/d (t 0.25)**. Live uses 1200/−500 market orders, so every opposite-side MM tranche crosses and is dropped. Replacing beats combining. |
| 5 | Operational | The ladder uses ≤10 tranches per side and per-side caps (floor), and by construction buys < R̂ < sells. Latency was not re-measured (no briefs locally; the teammate reports 90 ms median). Risks: (a) on cold start or any exception it falls back to `strategy_v2rs.decide`, an **uncapped** v2rs book (q up to 180 MW), not the current selector. (b) `decide()` overwrites `v2rd._DHAT` and `_v2rb_core._live` with plain-v2 values, which corrupts the current book's caches for rollback. (c) Its own residual cache needs about 3 days before the arch blend switches on. |

## Parameter plateau (180 MW, k 0.02, Δ vs live)
M_START/M_END/POWER: 10/60/1.5 +8,280 t2.32 · 5/60 +8,727 t2.35 · 20/60 +7,932 t2.38 · 10/40 +11,092 t1.92 ·
10/90 +5,473 t1.74 · p2.5 +7,352 t2.24. Every neighbour is positive.

## If the team overrides the HOLD
Use cap 120 (`SF_RHAT_QMAX=120`): it has the smaller drawdown and the best stress result (×2.5 Δ +11,299, t 3.07).
Fix the fallback and the cache side effects first. See the review reply for the exact diff.
