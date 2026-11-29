# lead180_size: sizing and impact at 180 MW

Research only. No game API calls, no SSH, nothing under `bot/` was touched, no live change.
Data: krejzac mirror (refreshed 2026-11-29, r3 = 101 settled days 2026-11-23..2027-03-03), `runs/live/pnl.jsonl`,
`runs/live/shat_final.jsonl`, `research/sf_r5_nh/out/shat_full.parquet` (S_hat 2025-01..2026-08),
`data/dayside2_size/hist.parquet` (archive 2023-07..2024-12). The Lufy `rounds/r3/competitors` endpoint returned
`disk I/O error` and does not publish rival hourly positions anyway, so it was not used.

Scripts (run in order): `leaders.py` → `sizing.py` → `luck.py`. Outputs: `out_leaders.txt`, `out_sizing.txt`,
`out_luck.txt`. Cached tables are in `data/lead180_size/`.

## Method
- **Rival size from day PnL.** `eff_mw` = sd(team day PnL) / sd(full_buy day PnL) · cap. `fb_beta` is the slope on
  full_buy. `ours_beta` is the slope on a sign(S_hat)·cap book over hours 06-23. Alpha is the intercept of
  pnl ~ sbook + full_buy. Concentration is the top-5-day share and ex-top-5 PnL. Win rate and payoff are also reported.
- **Own sizing proxy (linear, hourly).** y_ex = y + K·q_logged strips our logged impact. pnl(q) = q·(y_ex − K·q),
  with K = 0.0195 (own) and K = 0.036 as a stress, which prices our extra MW like the field's −3.6 €/MWh per 100 MW.
  The field is held fixed, so its impact is already in y. Common rules: hours 00-05 off; buy-off 10-13 on r3 only,
  because it is live there. Caps are 20/60/180, and the "@180" rows rerun hist and r2 at cap 180.
  The proxy assumes a full fill at DA. It has no ladder prices, so it is an upper-level proxy and not a re-clear.
- **Optimal linear β** = slope of y_ex on S_hat, because q* = E[y|S]/(2K) = b·S/(2K). β is the bot's estimate of b.

## Leaders at 180 MW (r3, 101 days)
| team | total k€ | t | ex-top-5 k€ | win | payoff | eff_mw (r2→r3) | b on sign(Ŝ) book | alpha €/d (t) |
|---|---|---|---|---|---|---|---|---|
| Mixstars | +694 | 1.38 | **+76** | 0.61 | 0.92 | 39 → 48 | 0.27 | +5208 (1.50) |
| qs595 | +404 | 0.94 | −262 | 0.55 | 1.06 | 30 → 41 | 0.17 | +2005 (0.60) |
| Meow | +389 | 0.87 | −99 | 0.52 | 1.13 | 26 → 43 | 0.20 | +2932 (0.79) |
| Shift Happens | +381 | 0.48 | −593 | 0.46 | 1.11 | 39 → 75 | 0.40 | +3962 (0.65) |
| EQF (r2 #3) | +125 | 0.16 | −838 | 0.42 | 1.47 | 44 → 73 | 0.40 | +206 (0.04) |
| fritezovane opice (r2 #2) | +65 | 0.10 | −706 | 0.49 | 1.07 | 39 → 64 | 0.22 | +281 (0.05) |
| bahnaci.cz | −131 | −0.41 | −481 | 0.50 | 0.89 | 36 → **30** | 0.21 | −1023 (−0.57) |
| Gaians (r2 #1) | −424 | −0.99 | −840 | 0.44 | 0.95 | 40 → 41 | 0.26 | −3929 (−1.42) |

- **The r3 board is variance, not a measurable edge.** No team has t > 2. The mean |t| over 21 teams is 0.71,
  against ~0.80 for pure noise. Rank persistence from r3 H1 to H2 is Spearman −0.02 (r2 H1 to H2 was +0.60), and
  from r2 to r3 it is −0.02. Only Mixstars has positive ex-top-5 PnL. No team's alpha beyond sign(Ŝ) book + full_buy
  is significant, except nahé op(i)ce at −2.18. **This is why the r2 leaders are not the r3 leaders:** at 180 MW the
  common signal stopped paying (below), so the ranking reshuffled by luck and size.
- **Size.** The field scaled exposure by only a median 1.69x for a 3x cap: eff_mw went from 38 (0.64 cap) to 66
  (0.37 cap). Across the 21 teams, corr(eff_mw, total) = −0.37 and corr(eff_mw, |total|) = +0.33. The teams that
  scaled ~2.3-3.3x are mostly at the bottom (nahé op(i)ce 104 MW, Margin Call 106, U235 80, 2Good2BeTrue 85,
  Haminka 55). The top three stayed moderate at 41-48 MW, scaling 1.2-1.7x. Shift Happens (75) and Lambda (126)
  are the big-size exceptions, and both have negative ex-top-5. We are the smallest active book at 30 MW (0.84x of r2).
- **Everyone trades our signal.** Every team loads on the sign(Ŝ)·180 book (b 0.17-0.69, t 3-14). On days where it
  is defined, the leaders' implied MW correlates with our day-mean Ŝ at +0.55 to +0.83. This is a crowd on one signal.
- Payoff structure is symmetric for all leaders: win rate 0.46-0.61 and payoff 0.9-1.5. Nobody shows a
  "few big wins" profile, and the top-5-day share is above 1 for all except Mixstars (0.89).

## Our signal and β at 180 MW
Slope of y_ex on S_hat (hours 06-23, day-clustered t), which is the optimal linear β:

| era | days | slope | t | corr | day-mean slope | within-day slope |
|---|---|---|---|---|---|---|
| hist 2023-07..24-12 | 549 | 0.80 | 9.4 | 0.25 | 0.89 | 0.68 |
| r1 20 MW | 128 | 0.65 | 5.0 | 0.28 | 0.71 | 0.44 |
| r2 60 MW | 340 | 0.32 | 3.4 | 0.11 | 0.30 | 0.37 |
| **r3 180 MW** | 101 | **−0.06** | −0.34 | −0.02 | −0.08 | −0.02 |
| r3 by month | | Nov −1.19, Dec +0.52, Jan −0.03, Feb −0.60, Mar(3d) −1.08 | | | | |

**β = 0.05 (or 0.025) is not too small at r3. The point estimate for the optimal β is ≈ 0** (95 % upper bound ≈ 0.3).
The slope falls with the field's size: 0.80 → 0.65 → 0.32 → −0.06. This fits the confirmed crowd mechanism, and the
within-day part died as well. Edge by |Ŝ| bucket at r3, in €/MWh: <5 +3.6 (t 1.6), 5-10 +4.2 (1.4), 10-15 −6.7,
15-25 +2.6, 25-40 +1.2, ≥40 **−8.3** (t −0.9). At r2, ≥40 was +26.2 (t 4.5), and at hist +34.1. **The highest-conviction
hours lost the most**, which is where the whole field agrees with us.

## Sizing candidates (r3 proxy vs live β 0.025, K 0.0195; hist/r2 for the sign check)
| candidate | r3 Δ €/d (t) | r3 ex5 k€ | r3 halves t | hist Δ (t) | r2 Δ (t) | r3 Δ at K 0.036 | verdict |
|---|---|---|---|---|---|---|---|
| β 0.05 | +38 (0.04) | −103 | +1.12 / −0.98 | +2482 (8.30) | +1252 (2.67) | −130 | PROMISING at best: Tier B arithmetic z 5.9 holds only at K 0.0195, sign flips at K 0.036, r3 ex5 < 0. Not a fix |
| β 0.10 | −287 (−0.10) | −344 | +1.03 / −1.08 | +5648 (8.47) | +1737 (1.75) | −1126 | KILL (opposite sign) |
| β 0.2 / 0.4 / 1.0 | −998 / −1740 / −1728 | <0 | | ≫0 | >0 | worse | KILL |
| \|Ŝ\|² concentration (gross = β0.05) | −806 (−0.48) | −273 | | +2592 (7.37) | +1267 (2.76) | −1161 | KILL |
| top-4 / top-8 hours per day | −2 / +168 | <0 | | + | + | <0 | KILL |
| threshold \|Ŝ\|>15 | −79 (−0.09) | −103 | | +1730 | +942 | −232 | KILL |
| day conviction ×\|Ŝ̄\|/median (lag) | −451 (−0.16) | −422 | +1.28 / −1.34 | +4154 (6.52) | +1355 (1.81) | −1142 | KILL |
| day-agree 2x, others 0 | −778 (−0.25) | −398 | | +4910 (6.89) | +1228 (1.17) | −1581 | KILL |
| **flat 20 MW × sign(Ŝ)** | **+697 (1.48)** | **+17** | +0.96 / +1.12 | +1111 (5.11) | −32 (−0.10) | +649 (1.38), ex5 +12 | **PROMISING**: Tier A arithmetic passes, but it is a grid pick (flat15 hist t 1.34 fails, flat30 r3 ex5 −5k fails), r2 is null (H2 t −1.25), and it is proxy only |
| sign book, era gross-matched | +810 (1.36) | +12 | | +566 (3.27) | +75 (0.21) | +727 | not gate-legal (scale fitted on the era) |

r3 monthly Δ of flat20 vs β 0.025 in €/d: Nov −2, Dec +636, Jan +147, Feb +1221, Mar(3d) +4003. Larger β and
concentration lose in exactly the months where Ŝ is wrong (Nov, Feb): β 0.1 gives Nov −24.2k and Feb −6.2k per day.

## Conclusions
1. The leaders do not win by size or concentration. At r3, size predicts |PnL| and not PnL. The best teams stayed at
   ~40-50 MW, about 1.2-1.7x their r2 size. The 3x scalers lost. Nobody shows a significant edge after 101 days.
2. Our Ŝ has slope ≈ 0 at 180 MW, so **more size or more conviction concentration does not pay after impact**.
   Every variant that adds weight to high |Ŝ| hours or days is ≥ 0 on hist/r2 and < 0 on r3, which is a
   sign flip and KILL. This is the same regime break as the dayside studies, now at the sizing level.
3. **β: keep 0.025-0.05.** The data cannot separate the two at r3 (Δ +38 €/d, t 0.04). The hist preference for larger
   β comes from a crowd-free archive where the slope was 0.8. Do not raise β above 0.05.
4. **The only lead is flatter sizing**: a fixed ~20 MW × sign(Ŝ) instead of linear in |Ŝ|. It moves weight from
   high-|Ŝ| hours (crowded, dead at r3) to low-|Ŝ| hours (+3.6 to +4.2 €/MWh at r3). Before any proposal it needs a
   ladder re-clear on the actual bot (limit prices, partial fills) and a fresh-holdout check on days after 2027-03-03.
   It is grid-picked and r2-null, so treat it as a bet and not a verified edge. No live change without the user's OK.

Caveats: the proxy is linear with a full fill and no ladder (sum q_logged·y = −1326 €/d on r3 vs the β-book proxy
+170..+208, because the live book differed: β 0.10 early, ladder fills, buy-off added late). Impact K is uncertain,
so both K values are shown. Hist has no rivals. The r3 sample is 101 days and is dominated by one long December.
