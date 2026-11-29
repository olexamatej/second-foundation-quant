# e180_datrend: DA-price-level trend as an increment over the live book

Read-only research. No game API calls, no SSH, `bot/` not touched. Follows up `research/lead180_trend`
(da_dev_lin hist t 4.82, da_chg_lin r3 t 2.35, both on r3 to 2027-03-02, overlay on our *logged* net).

Run order: `fetch.sh` (GET-only VM agent API `rounds/r2|r3/analysis`, month by month, into `data/e180_datrend/`),
`.venv/bin/python -I build.py` (hourly table), `.venv/bin/python -I evaluate.py` (writes `out_evaluate.txt`, `grid.csv`).

## Data

- archive 2023-24 (`data/history/*/prices_hourly`, 731 days), r2 2025-07-31..2026-11-22 (480 days),
  r3 2026-11-23..2027-04-29 settled (157 days, incl. **57 days after the lead180_trend window**, 03-03..04-29).
- S_hat: `runs/live/v2rb_shat.jsonl` + `shat_final.jsonl` (to 2027-04-04). The r2 gap 2025-07-31..11-08 is filled from
  `data/shat_full.parquet` `s_v2r` (corr 1.000 with the log on 2424 overlapping hours). Archive and r3 days after
  04-04 (24 days) have no S_hat: there the base book is shape + jump only (r3 split reported below).

## Method

Live book proxy (bot/strategy.py @ e2fc631), cap 180 in every era:
`h 06-23: pre = 0.641*S_hat + 2*shape14_h + 40*z*w(h)`; `h 00-05: pre = 20*z`; `q = clip(pre, ±180)`; hours 10-13
`q = 0 if q > 0` (BUY_OFF). shape14 = mean (y_h − day mean) over D-15..D-2; z = (provider-mean wind fc D 00:00 − D-1 23:00
− 300)/2300; w = 1 / 0.5 / 0 for 00-11 / 12-17 / 18-23.
Candidate: `pre + o`, `o = M * clip(signal / sd(signal, previous 60 days), ±1)`, then same clip and BUY_OFF.
Day PnL `Σ q*y − K*q²`; increment = new − base; K ∈ {0.0195, 0.03}. Linear proxy: the crowd's reaction to our extra MW is
not modelled.

Signals (gate-legal: DA of D-1 is known at the D gate, no realised spread used; sign fixed in advance, + = DA up → long):

| name | definition | shape |
|---|---|---|
| chg_d | mean_h DA(D-1) − mean_h DA(D-2) | day-level, flat |
| dev_d | mean_h DA(D-1) − mean daily DA(D-31..D-2) | day-level, flat |
| chg_h | DA_h(D-1) − DA_h(D-2) | per hour |
| dev_h | DA_h(D-1) − mean DA_h(D-31..D-2) | per hour |

Pre-registered grid, nothing else tried: 4 signals × M ∈ {cap/12 = 15, cap/6 = 30 MW} × hours {00-23, 06-23} × 2 K.

## Results (K 0.0195, hours 00-23; full grid in `out_evaluate.txt`)

Increment EUR/day (t). r3 months: Nov, Dec, Jan, Feb, Mar, Apr (to 04-29).

| cell | hist | r2 | r3 | r3 ex-top-5 | r3 worst day | r3 h1 / h2 | r3 months (k/d) | z | tier |
|---|---|---|---|---|---|---|---|---|---|
| chg_d M15 | +445 (1.5) | +568 (1.6) | +1772 (2.1) | +129k | −27.6k | +1.7k / +1.9k | +6.9 +0.5 +0.7 +4.1 +1.2 +1.2 (6/6) | 2.6 | B |
| chg_d M30 | +772 (1.3) | +1089 (1.5) | +3458 (2.0) | +242k | −55.3k | +3.2k / +3.7k | 6/6 | 2.4 | B |
| dev_d M15 | +1442 (4.8) | +637 (1.8) | +634 (0.7) | −38k | −31.5k | +0.0k / +1.3k | +1.6 +0.0 −0.9 +3.7 +1.7 −1.5 (4/6) | 3.9 | B nominal |
| dev_d M30 | +2768 (4.6) | +1179 (1.6) | +1202 (0.7) | −87k | −61.3k | | 3/6 | 3.8 | B nominal |
| chg_h M15 | +338 (1.7) | +364 (1.4) | +1109 (2.0) | +87k | −21.5k | +1.1k / +1.1k | +6.1 +0.1 +0.7 +2.7 +0.8 −0.1 (5/6) | 2.6 | B |
| chg_h M30 | +589 (1.4) | +640 (1.2) | +2112 (1.9) | +158k | −41.3k | | 5/6 | 2.4 | B |
| dev_h M15 | +1180 (4.8) | +590 (2.1) | +609 (1.0) | −5k | −19.0k | +0.5k / +0.8k | +3.0 −0.3 +0.2 +2.7 +1.0 −1.1 (4/6) | 4.1 | B nominal |
| dev_h M30 | +2254 (4.6) | +1066 (1.9) | +1144 (1.0) | −20k | −38.3k | | 4/6 | 3.9 | B nominal |

- Hours 06-23 only is weaker for every cell (chg_d M15: r3 +1274, t 1.7): the night book gains from the overlay too.
- K 0.03 changes little (chg_d M15: hist t 1.4, r3 +1715 t 2.0, z 2.4).
- r2 by year (M30): chg_d 2025 −276 (t −0.3) / 2026 +1734 (1.8); dev_h 2025 −64 / 2026 +1600 (2.1).
- Day-shuffle placebo (500 perms within era, M15): chg_d p = 0.048 hist / 0.032 r2 / 0.018 r3; dev_d 0.000 / 0.024 /
  0.236; chg_h 0.032 / 0.048 / 0.030; dev_h 0.000 / 0.020 / 0.118.
- **Fresh out-of-sample, r3 03-03..04-29 (57 days, after lead180_trend):** chg_d M15 +837 (t 0.54, ex5 −75k, 58% days +);
  chg_h +137 (0.15); dev_d −419 (−0.32); dev_h −400 (−0.46). The r3 t of chg_d rests mostly on Nov and Feb.
- r3 split by S_hat log: chg_d M15 +1669 (t 1.77, n 133) with the exact book, +2346 (1.23, n 24) after 04-04.

Signal level, corr(day signal, day mean spread) t: chg_d hist 1.66 / r2 1.00 / r3 1.76; dev_d 5.98 / 2.25 / 0.52.
Per-hour signals carry no within-day information (within-day corr ≤ 0.036 in every era): the per-hour versions are just
noisier day-level bets, so per-hour DA change is not better than day-flat.

Overlap with the live book (r2+r3, hours 06-23): chg_d corr with S_hat 0.01 (hourly) / 0.01 (day), with shape tilt 0.00,
with jump z 0.16, with base-book day-mean q 0.17. dev_d: S_hat 0.11 / 0.14, shape 0.01, jump 0.11, book q 0.19. Small overlap;
chg is nearly orthogonal to S_hat and to the shape tilt.

## Verdict

- **chg_d (day-flat DA change) at cap/12: PASS Tier B** (hist t 1.5, r3 t 2.1, z 2.6, positive in all three eras, all
  six r3 months positive incl. Mar/Apr, r3 ex-top-5 +129k, placebo p < 0.05 in each era, robust to K and to the night/day
  split). Not Tier A (hist t < 2). Weak spot: on the 57 fresh days it is only +0.8k/day (t 0.5, ex5 negative), so the
  expected gain is a small +0.5..+1.5k/day, not the +1.8k r3 mean. cap/6 doubles risk (worst day −55k) for no better t.
- chg_h: same family, noisier, Apr slightly negative. Not preferred (KILL as separate rule).
- dev_d / dev_h: strong archive (t 4.8) and r2 (≈2), but r3 t ≤ 1.0, r3 ex-top-5 negative and the fresh 57 days negative.
  The formal Tier B z passes only on the archive. Fails Tier A (ex-top-5 < 0). PROMISING at best; do not add now.

Concrete config (if adopted; needs the user's explicit OK, it changes orders):
`o_D = 15 MW * clip((mean_h DA(D-1) − mean_h DA(D-2)) / sd_60d, −1, 1)`, flat over all 24 products (incl. the night
jump book), added to the per-hour tilt before the cap clip and before BUY_OFF; sd_60d = std of the same daily signal over
the previous 60 days. Implementation check before use: the D-1 DA prices must be in the gate-time `spreads` frame
(`da` column, spread still NaN). Rollback: M = 0.
