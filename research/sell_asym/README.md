# sell_asym: asymmetric clipping of the day-mean long exposure (fix attempt for one-sided SELL days)

Research only. Nothing in `bot/` was edited. No game-API call, no ssh, no `refresh.sh` / `fetch_curves.py`.
Pre-registration: `PREREG.md` (10 configs, written before any grid PnL was computed).

**Data cutoffs** (local files from the 04:39 UTC refresh, newer than the task's "~08-05"):
r3.csv settled to **2027-09-21**; krejzac mirror to **2027-09-15**; rd frame to 2027-09-23; curves used to **2027-08-31**
(re-clear). `base.parquet` rebuilt by an unchanged copy of `prep.py` into `/tmp/sf_asym/h/` (shared copy untouched).

## What is new vs dayside*/opp180*
Earlier kills were all *sign/direction* layers (overlay, commit, bias, leader copy, crowd κ) or *symmetric* shrinks
(C3, S1, M1/M2). This tests only **payoff asymmetry**: cut/clip the *long* side of the gate-known day mean `qbar`
(24 h mean of the master target `q_live`), cap or scale the buy ladder, or pull down a too-high R_hat centre level,
each against the mirror (short-side cut) and symmetric controls. No new signal; the trigger is the sign of our own book.

## 1. Premise check: are sell days fat-tailed? No.
Daily mean spread (24 h), `out_diag0.txt`:

| era | n | sd | skew | p5 / p95 | mean of bottom / top decile |
|---|---|---|---|---|---|
| arch23 | 365 | 32.5 | −0.26 | −58 / +52 | −61 / +52 |
| arch24 | 365 | 37.3 | −0.29 | −67 / +57 | −71 / +60 |
| r1 | 211 | 38.5 | +0.28 | −67 / +67 | −68 / +68 |
| r2 | 480 | 37.3 | −0.07 | −58 / +65 | −64 / +68 |
| r3 ..04-04 | 133 | 45.7 | +0.12 | −72 / +71 | −77 / +79 |
| r3 04-05..07-30 | 117 | 40.0 | +0.01 | −59 / +63 | −68 / +70 |
| r3 07-31..09-15 | 47 | 40.8 | +0.27 | −65 / +65 | −72 / +75 |

Only the archive has mild negative skew; live eras are symmetric or right-skewed. Our realised book (krejzac
`our_net_mwh`, r3 04-05..07-30): sell days −3.4k/d, but buy days +16.5k/d with the *same* long share (0.59 vs 0.62).
The May–Jun sell-day loss is the symmetric mirror of buy-day gains, not a fat long-side tail.

## 2. Linear proxy (`proxy.py`, `out_proxy.txt`), Δ vs master target book, K 0.0195 (K 0.03 same signs)
Book: day `clip(0.641·S + 2·shape14 + 80·z·w)`, night `40·z`. Archive has S = 0.

| id | HIST arch+r1+r2 (1419 d) | r2 | r3 all (303 d) | r3 OOS 07-01..07-30 | sell / buy days (2025+) |
|---|---|---|---|---|---|
| A1 LCAP20 | −464 (t −1.27) | −2094 (t −2.67) | −1633 (t −1.33) | −1073 (t −0.52) | +6.0k / −14.8k |
| A2 LCAP0 | −1024 (t −1.74) | −3934 (t −3.30) | −2894 (t −1.62) | −1761 | +12.4k / −28.3k |
| A3 LSH50 | −441 (t −1.50) | −1879 (t −3.17) | −1365 (t −1.53) | −819 | +6.3k / −14.0k |
| A4 SSH50 (mirror) | −1020 (t −3.54) | −1232 | −2012 (t −2.71) | −1781 | −12.1k / +5.4k |
| A5 SYM50 | −1461 (t −3.56) | −3110 | −3377 (t −2.93) | −2599 | −5.9k / −8.6k |
| A6 BUYCAP90 | −270 (t −1.64) | −845 | −303 (t −0.71) | −764 | +1.9k / −4.9k |
| A7 BUY75 | −373 (t −2.01) | −1254 (t −3.28) | −747 (t −1.39) | −1039 | +4.6k / −9.5k |
| A8 SYMCAP20 | −1688 (t −3.31) | −3493 | −4422 (t −2.87) | −3454 | −6.3k / −10.3k |

Long-side cuts win on sell days but lose ~2x that on buy days in every live era. Only the archive (S = 0, shape+jump
book) is mildly positive (t ≤ 1.7).

## 3. Curve re-clear (`reclear.py`, `out_reclear.txt`), Δ vs CUR = UNI55 book, k 0.02
CUR = R_hat convex MM (module pinned at 86cfa43, ladder 12..62) centred at r_hat + 0.55·q_live, 24 h. Self-check:
OWN re-clear reproduces DA in 100 % and fills in 99.7 % of 3,576 hours. k 0.0087 / 0.028 give the same signs.

| id | 04-05..07-30 (117 d) | ex5 | OOS 07-01..07-30 (30 d) | extra 07-31..08-31 (32 d) | sell / buy days |
|---|---|---|---|---|---|
| CUR level | +8,360 (t 1.60) | +1,706 | +9,537 | +8,409 | −0.4k / +21.4k |
| A1 LCAP20 | −1,217 (t −1.08) | −2,417 | −771 (t −0.35) | +4,514 (t 1.58) | +3.5k / −8.9k |
| A2 LCAP0 | −2,988 (t −1.51) | −4,876 | −2,560 | +6,234 | +11.1k / −23.4k |
| A3 LSH50 | −1,307 (t −1.41) | −2,258 | −1,101 | +2,929 | +5.0k / −10.6k |
| A4 SSH50 | −330 (t −0.42) | −1,258 | −1,092 | +269 | −5.3k / +4.2k |
| A5 SYM50 | −1,637 (t −1.36) | −2,856 | −2,193 | +3,198 | −0.4k / −6.4k |
| A6 BUYCAP90 | −658 (t −0.30) | −3,819 | −1,617 | −1,626 | +19.1k / −17.3k |
| A7 BUY75 | −201 (t −0.18) | −1,797 | −691 | −651 | +9.7k / −8.5k |
| A8 SYMCAP20 | −1,561 (t −1.16) | −3,117 | −2,029 | +3,776 | +0.7k / −5.5k |
| A9 RLSH50 | −563 (t −0.45) | −2,118 | +858 (t 0.50) | −3,073 (t −1.62) | +6.8k / −11.0k |
| A10 RLCAP10 | −933 (t −0.45) | −3,805 | +4,452 (t 1.03) | −3,711 (t −1.22) | +10.4k / −15.4k |

## Verdict: all 10 KILL. No live change proposed.
- Tier A: no candidate has hist t ≥ 2 (best A1 hist −1.27, live −1.08). Tier B z = (t_hist + t_live)/√2 is
  negative for all (A7 −1.55, A1 −1.66, A3 −2.06, A6 −1.37; A9/A10 have no gate R_hat on history and live t < 0).
- Long-cut positives on 07-31..08-31 (+2.9..+6.2k) are one month with t ≤ 1.6, opposite to July and to history.
- **Mechanism.** The day-mean payoff is symmetric: spread day-means are not skewed, and our long days lose on sell days
  exactly what they earn on buy days. Any asymmetric cut is a weak short bias plus size loss; static short already
  died (B4short2). The sell-day gap is a direction-skill gap (54 % vs 62–65 %), which payoff shaping cannot close.
- Newly dead (do not retest): long-only/short-only day-mean caps or shrinks, buy-ladder caps/scales, R_hat level caps
  vs DA_{D-1}, symmetric |qbar| clip.

Reproduce: `kz.py` (krejzac → /tmp/sf_asym), `diag0.py`, `proxy.py`, `reclear.py` (needs `/tmp/sf_asym/h/base.parquet`).
