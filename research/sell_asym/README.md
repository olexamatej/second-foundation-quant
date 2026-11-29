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

---

# Round 2 (2026-11-29): adaptive / convex asymmetry on the HEAD book, data to 12-11

Pre-registration: `PREREG_R2.md`, written before any grid PnL. Scripts: `r2_measure.py`, `r2_base.py`, `r2_proxy.py`,
`r2_reclear.py`. Outputs: `out_r2_*.txt`.

**What is new vs round 1 (A1–A10, all KILL)**:
- The base is the master HEAD book (ew5-nel-8-44, α 0.60, ladder 8..44, EWMA bias, extra wind/load jumps), not UNI55.
- Data runs further: the proxy goes to 12-11 and the re-clear to 09-21.
- Triggers are adaptive: trailing tail shape (B1/B2) and trailing own side payoff (B3).
- B4–B7 size day-mean conviction convexly or concavely, with mirror controls.
- B8–B10 skew one ladder side by price.

**Data cutoffs**:
- krejzac days to 2027-12-11. The proxy runs on mirror r3.csv to 12-09 (last complete days).
- Ŝ (pre-tilt) is available only to 09-21. It comes from the stale VM copy `/tmp/sf_r3x` and is used only for that history. After 09-21, S = 0 in the proxy.
- The re-clear uses curves 2027-04-05..09-21 (170 days, all 24 h). Sanity check: OWN re-clear vs logged fills has corr 1.0000 and mean|d| 0.03 MW.

## R2.1 Leak re-measure (krejzac, one-sided SELL days, us − Els)

| window | n | gap EUR/d | t |
|---|---|---|---|
| May–Jun | 13 | −64.8k | −3.31 |
| 04-05..06-30 | 17 | −66.1k | −4.23 |
| OOS 07-01..09-21 | 14 | +26.8k | +1.23 |
| OOS 09-22..12-11 | 14 | +63.5k | +2.15 |
| OOS 07-01..12-11 | 28 | +45.1k | +2.46 |
| r3 all | 71 | −5.9k (−1.1k per r3 day) | −0.51 |

The leak was a window effect of the old book, and it has reversed OOS. On OOS sell days we were net short −26 MW.

The daily mean spread skew is within ±0.3 in every era (r3 +0.09 [−0.12, +0.33]). The downside/upside semi-deviation
ratio is 0.93–1.09. On our realised r3 long days, losses are not fatter than wins: win +30.1k, loss −25.1k, skew +0.65.

## R2.2 Results

Δ vs master, EUR/day (t). The proxy is K 0.0195; K 0.03 gives the same signs. Re-clear k is 0.02; k 0.0087 and k 0.028 give the same signs.

| id | proxy HIST | proxy R3 all | proxy OOS 07-01..12-11 | re-clear 04-05..09-21 | re-clear OOS 07-01..09-21 | z | verdict |
|---|---|---|---|---|---|---|---|
| B1 SEMI_L | +304 (2.20) | +19 | 0 | 0 (never triggers) | 0 | 1.56 | KILL (inert in r3) |
| B2 SEMI_LS | +243 (1.69) | −12 (−0.26) | −73 | −133 (−1.03) | −273 | 0.47 | KILL |
| B3 SIDE | +233 (1.19) | −455 (−1.07) | −593 | +727 (1.06), ex5 −483 | +1586 (1.13) | 1.59 | KILL |
| B4 CVX15 | +973 (2.82) | +2562 (3.02) | +1407 (1.11) | −1398 (−1.01), ex5 −2935 | −2190 (−0.91) | 1.28 | KILL (live worse) |
| B5 CCV05 | −1267 (−3.38) | −3363 (−3.50) | −2250 | −234 (−0.16) | +234 | <0 | KILL |
| B6 LTAIL | −365 (−1.36) | −1513 (−2.01) | −557 | +744 (0.69), ex5 −881 | +2297 (1.21) | −0.47 | KILL |
| B7 STAIL | −902 (−3.45) | −1850 (−3.05) | −1693 | −978 (−1.04) | −2064 | <0 | KILL |
| B8 SKB4 | – | – | – | −218 (−0.47) | +515 (0.72) | – | KILL (diagnostic) |
| B9 SKS4 | – | – | – | −630 (−1.37) | −554 | – | KILL |
| B10 SKBL4 | – | – | – | −63 (−0.16) | +749 (1.29) | – | KILL |

z is (t_hist + t_reclear)/√2. Tier B needs z ≥ 2; no candidate reaches it.

**Asymmetry mirror tests**:
- Every long-side cut gains on sell days and loses about the same or more on buy days:
  - B6: re-clear sell +7.0k, buy −6.0k.
  - B8: re-clear sell +4.7k, buy −7.0k.
  - B6 proxy, R3: sell +3.9k, buy −10.7k.
- B6 beats its mirror B7 on the re-clear, but B6 alone is negative on history (t −1.36) and on full r3 (t −2.01). This is the same sign-timing trade seen in round 1, not a payoff asymmetry.

**B4 convex sizing**:
- On the proxy it is the only positive result: HIST t 2.82, R3 t 3.02.
- It gains on both buy and sell days. That makes it a size/convexity effect, like the earlier Ŝ×1.048 size tilts, not asymmetry.
- On the curve re-clear it loses: −1.4k/d, t −1.01, ex5 −2.9k, Aug −6.7k. Its proxy OOS 07-01..09-21 is also negative (−454, ex5 −3140).
- The linear proxy misses the extra price impact of 1.5× size in the real curves. Tier A fails on "live not worse".

## Verdict R2: all 10 KILL, no live change proposed

The sell-day leak is gone OOS (+45k/d vs Els, t 2.46). The market shows no fat-tail asymmetry. No adaptive, convex or
price-skew rule clears Tier A or Tier B. Any future change here needs the user's explicit OK.

The open lead is not asymmetry. It is size convexity under curve impact (B4 wins on the proxy and loses on the re-clear). If it is pursued, it should
be a separate pre-registered size study scored on the re-clear first.
