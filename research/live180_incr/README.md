# live180_incr: what each recent live change adds to the current book

The baseline is the current live book (master `e2fc631`): SIZE_BETA 0.025, no buys 10-13 UTC, shape14 at 2 MW/EUR,
wind jump at 40 MW/z by day and 20 MW/z in the night book. Every number below is a paired delta against that book.
No API writes were made and nothing in `bot/` changed. Scripts: `incr.py` (gives `out_incr.txt` and `out_incr.csv`) and
`oos.py` (gives `out_oos.txt`).

**Data.** VM `rounds/r3/analysis` was fetched on 2026-11-29 at 03:55 UTC in monthly chunks (the full request returns
`disk I/O error`). Settled spreads run to 2027-05-07. The local live Ŝ log (`runs/live/shat_final.jsonl`) stops at
**2027-04-04**, because the writer moved to the VM at 03:44, so r3 = **2026-11-23..2027-04-04 (133 days)**. Pre-r3 is
2025-07-31..2026-11-22 (475 days), using the VM r2 CSVs, re-scored at cap 180.

**Two scoring methods.**
- *Proxy:* pnl_h = q·(y + k·q_us) − k·q², with our own logged impact removed.
- *Re-clear:* uses the released DA curves. Our filled net is removed as a price taker, the book is added as a price
  taker, and pnl = q·(DA + y − DA′ + k·q_us − k·q).
  - It covers all 475 pre-r3 days but only 84 r3 days (to 2027-02-14).
  - The curve reproduces the actual DA price (median and p90 |Δ| = 0).
  - It uses market orders, not the live limit ladder.

## Results (k = 0.02; 0.0087 and 0.028 change nothing qualitatively, see `out_incr.txt`)

Each value is EUR/day (t). "Δ" means LIVE minus the arm, so a positive value means the live change earns money.

| item | pre-r3 proxy | r3 proxy | r3 re-clear (84 d) | ex-top-5 r3 proxy | months +/− (pre; r3) | zB (proxy / rc) |
|---|---|---|---|---|---|---|
| 1. drop the 10-13 buy block (arm − LIVE) | **+1787 (3.35)** | +443 (0.74) | +33 (0.07) | −514 | 13/4; 3/2 | +2.89 / +2.38 |
| LOO SIZE_BETA 0.025 (vs 0.05) | −1076 (−3.34) | −697 (−0.67) | +384 (0.35) | −1805 | 3/14; 3/3 | −2.84 / −2.15 |
| LOO buy block | −1787 (−3.35) | −443 (−0.74) | −33 (−0.07) | −1186 | 4/13; 2/3 | −2.89 |
| LOO shape tilt | −233 (−0.72) | **+2739 (2.87)** | +3648 (3.49) | +1481 | 6/10; 4/2 | +1.52 / +1.88 |
| LOO jump (day + night) | **+2761 (3.66)** | **+6881 (3.30)** | +6321 (2.59) | +4159 | 13/3; 5/1 | **+4.92** / +4.35 |
| of which: night jump book | +1008 (5.15) | +1173 (2.55) | +1188 (1.91) | +521 | 12/4; 4/2 | +5.45 |
| of which: day jump 40 vs 20 | +824 (2.58) | +2750 (3.25) | +2524 (2.61) | +1626 | 12/4; 5/1 | +4.12 |
| all four vs the pre-change book | +631 (0.59) | +8777 (2.96) | +10884 (3.24) | +5444 | 10/7; 5/1 | +2.51 |

**Buy block in detail.**
- On the old book (β 0.05, no shape or jump) and the window it was chosen on (r3 to 2027-02-04), I reproduce the
  commit's figure: +1.44k/day (t 1.8).
- It reverses afterwards: −0.6k/day over 02-05..04-04.
- Inside the current book it is −0.1k/day on the selection window and −0.9k/day after it. The shape tilt already takes
  most of the midday short. With shape off, the block costs r3 −1.0k/day (t −1.6).
- Variants all lose in both periods: 09-14, 10-11 and 12-13 give pre t −3.0..−3.3 and r3 t −0.4..−0.8.

**Out of sample** (`out_oos.txt`): r3 days after the data the commits were tuned on (02-17..04-04, n 47). Values are
LIVE minus arm, EUR/day.

| change | value (t) |
|---|---|
| jump | +7.1k (t 1.8) |
| day 40 vs 20 | +2.9k (1.8) |
| night book | +0.8k (1.4) |
| shape | +1.7k (0.9) |
| buy block | −1.2k (−0.8) |
| β 0.025 | −2.2k (−1.0) |

## Recommendations
1. **10-13 buy block: roll back** (`BUY_OFF_UTC = frozenset()`).
   - It loses pre-r3 (−1.8k/day, t −3.4, 13 of 17 months).
   - It adds nothing in r3 on top of the shape tilt (proxy −0.4k, re-clear −0.03k).
   - Its r3 gain existed only on the old book and on its own selection window.
   - Removing it passes Tier B: zB +2.9 proxy, +2.4 re-clear.
2. **Wind jump (day 40 and night 20): keep.** It is the only change with weight in both periods, it holds under
   re-clear, and it stays positive after the tuning window. zB 4–5.
3. **Shape tilt: keep, as an r3-regime bet.**
   - r3 shows +2.7k proxy and +3.6k re-clear (t ≈ 3).
   - Pre-r3 is −0.2k (t −0.7). That has the opposite sign but is not significant, so it fails strict Tier B
     (zB 1.5–1.9).
   - This matches lead180_reverse: the midday overbuy is new at 180 MW.
4. **SIZE_BETA 0.025: noise in r3.**
   - The r3 result is −0.7k proxy and +0.4k re-clear.
   - Pre-r3 favours 0.05 (t −3.3), but that is the R2 Ŝ-skill regime scored with no crowd scaling at 180 MW. That is
     not a reason to revert, per the no-recent-window-flip rule.
   - Leave it unless a crowd-stress re-clear says otherwise.
