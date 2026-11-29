# C7 — Live numbers (our PnL, leaderboard, fills, sizes, strategy)

Collector C7, data cut ≈ 2026-11-29 01:45 UTC (real time). Read-only. No 180 MW round has run yet (180 MW starts 03:00 UTC), so every "phase" below is **20 MW** or **60 MW**.
All EUR figures are per simulated delivery day (= one round). Per-day t = mean / (std/√n). "Sharpe" = mean/std per day (not annualised).

**Scripts** (all in `/tmp/audit_c7/`, run with `uv run python` from the repo root): `load2.py` (loader), `a2.py` (phase/strategy/month/hour/side/best-worst), `a3.py` (log vs dashboard check, per-team matrix), `a4.py` (per-team phase rates, trajectory, implied MW), `a5.py` (fills, limits, |ŝ| buckets, size use), `a6b.py` (live leaderboard, strategy segments), `a7.py` (direction accuracy). `a1.py` is superseded (local-only, 328 rounds).

## 0. Data coverage and caveats (read first)

- `runs/live/pnl.jsonl` (local, 334 rounds) only holds rounds the **local** bot wrote: sim 2025-01-01..04-16 (re-run at the start) and 2025-11-09 onward. The VM (down since 23:50 UTC 28 Nov) wrote the rest. I merged in the VM copy `research/live60_diag/data/vm/pnl.jsonl` (262 rounds, pulled 23:26 UTC; identical to local on all 106 overlapping days, max diff 0). Merged log: **490 rounds, 2025-01-01..2026-06-24**.
- **Not in any log with per-hour detail: 52 sim days** (2025-09-20..2025-11-08 = 50 days, plus 06-25/06-26 that landed after my copy). Their PnL is known only from the dashboard daily series (`data/krejzac/overview_all.json`, `our_pnl_eur`): −65,767 EUR over these 52 days. The dashboard daily PnL matches my log on all 490 days (max diff 1.5e-11).
- Dashboard total through 06-25 (541 settled days incl. gap): **+1,632,534 EUR**; my 490-round log sums to 1,670,086. Day 06-26 is partial (12 settled hours, −28.2k); it is in the dashboard's per-team tables below (all teams alike).
- Phase assignment for log rows = by real submit time (20 MW before 23:00 UTC, 60 MW 23:00–03:00 UTC). This equals sim ≤ 2025-07-30 → 20 MW, sim ≥ 2025-07-31 → 60 MW. The dashboard's `cap_mw` label disagrees for sim 2025-11-03..11-28 (it says 20); our logged order sizes in 11-09+ are 60 MW-sized (max 6.0 MW × 10 tranches), so I trust the order data. Not investigated further.
- The strategy name on a row is the code running at the real time of that round, not a property of the sim date; segments below are different sim periods, not paired comparisons.
- Hypothetical "unfilled" PnL ignores our own price impact (K_REAL ≈ 0.0195 EUR/MWh per MW of position, so a full 60 MW position ≈ 1.2 EUR/MWh).

## 1. PnL by phase

| phase | rounds | total EUR | mean/day | std/day | t | Sharpe/day | hit (days>0) | fill rate (MW) | filled MWh | EUR/MWh |
|---|---|---|---|---|---|---|---|---|---|---|
| 20 MW (logs) | 211 | 900,843 | 4,269 | 12,548 | 4.94 | 0.34 | 0.68 | 0.73 | 71,783 | 12.55 |
| 60 MW (logs) | 279 | 769,243 | 2,757 | 35,354 | 1.30 | 0.08 | 0.55 | 0.79 | 268,585 | 2.86 |
| 60 MW (dashboard, all 330 days incl. gap and partial 06-26) | 330 | 731,691 | 2,217 | 33,891 | 1.2 | 0.07 | ~0.5 | – | – | – |
| 180 MW | 0 | – | – | – | – | – | – | – | – | – |

Hour-level hit rate (filled hours with edge>0): 20 MW 0.60, 60 MW 0.51. Day-level direction correct (sign of net filled MW = sign of day's mean realised−DA spread): 20 MW **0.62**, 60 MW **0.52**. Corr(day PnL, net MW × mean spread) ≈ 0.92–0.93 in both phases (PnL is almost entirely net-direction × spread).
Per-MWh edge fell 12.55 → 2.86 while size tripled and std per day rose 2.8×.

### By strategy label (merged logs, real-time code at the time)

| sim days | label | n | total EUR | mean/day | t | notes |
|---|---|---|---|---|---|---|
| 01-01..01-04 | v0 | 4 | 1,848 | 462 | 0.5 | cap-1200 buys |
| 01-05..03-27 | v2 | 82 | 345,865 | 4,218 | 3.0 | 20 MW, fill 0.69 |
| 03-28 | v2rb_no_dhat | 1 | 3,158 | – | – | |
| 03-29..05-23 | v2rs | 56 | 312,641 | 5,583 | 3.6 | 20 MW, fill 0.79 |
| 05-24..06-12 | v2rs-fuel-trailing | 20 | 121,180 | 6,059 | 3.0 | 20 MW |
| 06-13..06-23 | …-kguard-nosolar (fuel-trailing) | 11 | 30,652 | 2,787 | 0.6 | 20 MW |
| 06-24..07-22 | …-nosolar-wind-level | 29 | 72,930 | 2,515 | 0.9 | 20 MW |
| 07-23..08-28 | …-wind-level-thermal-nuc | 37 | 116,038 | 3,136 | 0.5 (60 MW part: 29 d, 103,468, t 0.48) | straddles 20→60 MW at 07-31 |
| 08-29..09-19 | v2rs-kguard-nosolar-wind-level-thermal-nuc | 22 | −72,205 | −3,282 | −0.4 | 60 MW |
| 09-20..11-08 | (not logged) | 50 | −65,767 (dashboard, incl. 06-25/26 = 52 d) | – | – | VM era |
| 11-09..12-14 and 01-09..01-25 | v2rs-kguard-nosolar-thermal-nuc | 53 | 344,116 | 6,493 | 1.27 | 60 MW, 12-01 = +81.8k |
| 12-15..12-27, 01-05 | …-thermal-nuc-nonight | 14 | 2,537 | 181 | 0.03 | 60 MW |
| 12-28..01-04, 01-06..01-08 | …-thermal-nuc-night20 | 11 | −11,860 | −1,078 | −0.13 | 60 MW; label not found in bot/ source |
| 01-26..03-04 | …-thermal-nuc-h13 | 38 | −40,134 | −1,056 | −0.17 | 60 MW, includes worst day −135k |
| 03-05..06-24 (**current**) | …-thermal-nuc-h13-nonight | 112 | 443,320 | 3,958 | 1.22 | 60 MW; last 60 rounds mean 4,274 (t 0.93); last 30 mean −945 (t −0.19) |

Fill rate by label (60 MW): 0.87 for plain thermal-nuc, 0.82 h13, 0.72 h13-nonight.

## 2. Breakdowns

### By sim month (logged days only; EUR)

| month | phase | n | total | mean/day | std | hit | fill | EUR/MWh |
|---|---|---|---|---|---|---|---|---|
| 2025-01 | 20 | 31 | 207,357 | 6,689 | 11,958 | 0.77 | 0.75 | 21.4 |
| 2025-02 | 20 | 28 | 128,521 | 4,590 | 9,715 | 0.64 | 0.59 | 16.4 |
| 2025-03 | 20 | 31 | 76,740 | 2,475 | 15,735 | 0.58 | 0.76 | 6.9 |
| 2025-04 | 20 | 30 | 197,310 | 6,577 | 10,801 | 0.73 | 0.82 | 16.9 |
| 2025-05 | 20 | 31 | 120,691 | 3,893 | 9,988 | 0.71 | 0.72 | 11.5 |
| 2025-06 | 20 | 30 | 172,848 | 5,762 | 12,469 | 0.77 | 0.73 | 16.8 |
| 2025-07 | 20 (30 d) + 60 (1 d, −43,784) | 31 | −46,407 | – | – | – | – | – |
| 2025-08 | 60 | 31 | 136,048 | 4,389 | 41,479 | 0.52 | 0.81 | 3.9 |
| 2025-09 | 60 | 19 | −61,001 | −3,211 | 33,188 | 0.47 | 0.80 | −2.9 |
| 2025-11 | 60 | 22 | 92,566 | 4,208 | 37,514 | 0.64 | 0.89 | 3.5 |
| 2025-12 | 60 | 31 | 207,016 | 6,678 | 25,009 | 0.52 | 0.84 | 6.6 |
| 2026-01 | 60 | 31 | −44,902 | −1,448 | 38,419 | 0.48 | 0.87 | −1.3 |
| 2026-02 | 60 | 28 | −134,825 | −4,815 | 33,388 | 0.57 | 0.80 | −4.4 |
| 2026-03 | 60 | 31 | 264,609 | 8,536 | 30,587 | 0.65 | 0.74 | 10.7 |
| 2026-04 | 60 | 30 | 100,720 | 3,357 | 39,981 | 0.60 | 0.72 | 4.5 |
| 2026-05 | 60 | 31 | 269,153 | 8,682 | 42,449 | 0.55 | 0.68 | 12.4 |
| 2026-06 (to 06-24) | 60 | 24 | −16,358 | −682 | 27,053 | 0.50 | 0.76 | −0.9 |

Dashboard monthly totals incl. unlogged days (us / mean of final top-5 / field median): Aug-25 136k / 363k / 230k; Sep-25 −0.5k / 83k / 32k; **Oct-25 −165k / −47k / −54k (not in logs)**; Nov-25 141k / 151k / 112k; Dec-25 207k / 361k / 308k; Jan-26 −45k / −26k / −45k; Feb-26 −135k / −51k / −64k; Mar-26 265k / −4k / 53k; Apr-26 101k / 118k / 39k; May-26 269k / 617k / 269k; Jun-26 (to 06-26) −80k / 27k / 14k.

### By side × phase

| phase | side | orders | ordered MW | filled MW | fill | PnL | EUR/filled MWh | hit |
|---|---|---|---|---|---|---|---|---|
| 20 | buy | 2,022 | 39,610 | 32,662 | 0.82 | 299,401 | 9.17 | 0.55 |
| 20 | sell | 2,955 | 58,176 | 39,121 | 0.67 | 601,442 | 15.37 | 0.64 |
| 60 | buy | 29,286 | 169,115 | 134,146 | 0.79 | 522,523 | 3.90 | 0.50 |
| 60 | sell | 29,206 | 169,175 | 134,439 | 0.79 | 246,720 | 1.84 | 0.52 |

60 MW buy vs sell PnL by month (k EUR): Aug-25 +252/−115; Sep −11/−50; Nov +118/−25; Dec +280/−73; Jan-26 −152/+107; Feb −106/−29; Mar +198/+67; Apr +16/+84; May +10/+259; Jun −77/+61. Net-long days (n=138) +306k (mean 2,215); net-short days (n=141) +464k (mean 3,287).

### By hour of day (UTC delivery hour; 60 MW phase: hours 00–05 traded on 144 of 279 days only, 06–23 on all 279)

| hr | 20MW PnL | 20 EUR/MWh | 60MW PnL | 60 EUR/MWh | 60 fill | 60 hit |
|---|---|---|---|---|---|---|
| 00 | 28,916 | 9.5 | −36,634 | −5.3 | 0.84 | 0.40 |
| 01 | 20,346 | 6.9 | −23,301 | −3.4 | 0.85 | 0.47 |
| 02 | 21,841 | 7.0 | −63,315 | −9.2 | 0.81 | 0.40 |
| 03 | 25,508 | 8.3 | −41,013 | −6.1 | 0.80 | 0.45 |
| 04 | 25,285 | 8.7 | −25,995 | −3.9 | 0.81 | 0.46 |
| 05 | 25,027 | 8.4 | −44,357 | −6.3 | 0.84 | 0.42 |
| 06 | 30,590 | 9.5 | 23,358 | 1.7 | 0.87 | 0.51 |
| 07 | 34,146 | 10.8 | 36,318 | 2.7 | 0.84 | 0.53 |
| 08 | 37,288 | 12.4 | 46,613 | 3.5 | 0.84 | 0.52 |
| 09 | 39,213 | 12.5 | 88,346 | 6.5 | 0.84 | 0.53 |
| 10 | 57,462 | 17.1 | 88,233 | 6.8 | 0.80 | 0.56 |
| 11 | 56,716 | 17.4 | 104,903 | 8.6 | 0.75 | 0.57 |
| 12 | 48,827 | 14.7 | 111,698 | 9.1 | 0.77 | 0.60 |
| 13 | 46,920 | 14.4 | 141,935 | 11.3 | 0.77 | 0.58 |
| 14 | 46,470 | 14.0 | 199,738 | 15.8 | 0.79 | 0.60 |
| 15 | 51,561 | 16.4 | 93,306 | 7.0 | 0.83 | 0.54 |
| 16 | 44,820 | 14.7 | 81,873 | 6.2 | 0.83 | 0.55 |
| 17 | 18,529 | 6.9 | 91,067 | 7.3 | 0.78 | 0.55 |
| 18 | 27,272 | 11.1 | 41,138 | 3.5 | 0.72 | 0.51 |
| 19 | 48,312 | 18.6 | −25,944 | −2.3 | 0.71 | 0.45 |
| 20 | 43,812 | 16.9 | −36,394 | −3.0 | 0.74 | 0.46 |
| 21 | 42,682 | 15.5 | −19,449 | −1.6 | 0.76 | 0.46 |
| 22 | 33,289 | 12.6 | −30,459 | −2.5 | 0.78 | 0.46 |
| 23 | 46,011 | 17.0 | −32,423 | −2.6 | 0.78 | 0.46 |

At 60 MW: hours 00–05 lost −234.6k, hours 19–23 lost −144.7k, hours 06–18 earned +1,148k. (Hours 00–05 were mostly traded before the `nonight` filter, i.e. 2025-07-31..12-14 and parts of Dec–Jan.) At 20 MW every hour is positive (all 24 hours 6.9–18.6 EUR/MWh).

### By |signal| (v2rb Ŝ before drift shift/thermal/h13; `v2rb_shat.jsonl`; joined on 73 % of rows, from sim 2025-03-15)

60 MW rows (hour-side level; EUR/MWh on filled MW):

| \|ŝ\| bucket | orders | fill | PnL | EUR/MWh | hit | side agrees with sign(ŝ) |
|---|---|---|---|---|---|---|
| 0–3 | 5,320 | 0.64 | −77,003 | −4.68 | 0.45 | 0.69 |
| 3–6 | 5,098 | 0.63 | 38,295 | 2.16 | 0.50 | 0.93 |
| 6–10 | 6,688 | 0.70 | 38,121 | 1.38 | 0.53 | 0.98 |
| 10–15 | 7,310 | 0.75 | 9,205 | 0.28 | 0.51 | 1.00 |
| 15–25 | 10,910 | 0.85 | 152,444 | 2.74 | 0.50 | 1.00 |
| 25–40 | 7,880 | 0.92 | 213,187 | 4.91 | 0.56 | 1.00 |
| >40 | 2,540 | 0.99 | 333,096 | 22.15 | 0.67 | 1.00 |

|ŝ|>15 = 698k of the joined 60 MW PnL (≈ all of it); |ŝ|<3 lost 77k. 20 MW rows show the same pattern: >40: 39.7 EUR/MWh, 25–40: 15.3, 15–25: 17.6, <10: 7–25 (small n).
Side is the sign of the final Ŝ (after drift shift etc.); it disagrees with sign(v2rb ŝ) in 4.6 % of rows, all with |ŝ|<15; those disagree rows earned +14.6k at 60 MW.

By |mean daily realised−DA spread| at 60 MW: |sp|>70: 32 days, +371k (mean 11,605); 40–70: 58 d, +120k; 20–40: 85 d, +89k; 10–20: 49 d, +48k; 5–10: 32 d, +56k; <5: 23 d, +85k. Direction-correct share by bucket 0.47–0.56 (≈ coin flip) in all buckets at 60 MW; at 20 MW 0.60–0.70 for |sp|>10.

### Best/worst days and concentration

| | top-5 days | share of phase total | total ex top-5 | total ex top-10 |
|---|---|---|---|---|
| 20 MW (211 d) | +181,377 | 20.1 % | 719,466 | 577,223 |
| 60 MW (279 d) | +497,722 | **64.7 %** | 271,521 | **−106,106** |
| All logged (490 d) | +497,722 | 29.8 % | 1,172,364 | 794,737 |

Bottom-5 days at 60 MW sum −510,798, i.e. ≈ cancel the top-5.

Top 10 (all 60 MW): 2026-05-08 +138,585 (net sell 724 MW, spread −164); 05-23 +98,196 (sell 882, −97); 03-01 +94,909 (sell 980, −83); 03-02 +84,185 (sell 1,086, −73); 2025-12-01 +81,847 (buy 1,440 = full book, +57); 2026-01-09 +81,258 (sell 1,026, −94); 2025-08-05 +76,346 (buy 1,008, +47); 2026-04-13 +73,714 (sell 694, −64); 2025-11-25 +73,312 (buy 1,195, +57); 2025-08-29 +72,997 (buy 1,399, +51).
Bottom 10: 2026-02-09 −135,202 (buy 1,087 MW, spread −121); 04-10 −122,232 (sell 990, +122); 01-22 −93,655 (sell 983, +94); 04-22 −81,902 (sell 870, +86); 2025-09-14 −77,807 (sell 1,095, +69); 2025-08-24 −73,223 (net sell 339, +57); 2025-11-20 −68,858 (buy 1,440, −48); 2026-05-14 −66,721 (sell 864, +51); 06-09 −55,842 (buy 1,020, −57); 05-29 −55,266 (net sell 422, +102).
Pattern: all 20 extreme days have |mean spread| 47–164. The top-10 are one-sided books on the right side of a big spread; the bottom-10 are one-sided books (net 340–1,440 MW) on the wrong side of a 48–122 spread. Both lists carry ≈ 775–1,440 filled MW per day (from the `fil_mw` column), so the swing between them is direction, not size.

## 3. Leaderboard trajectory

Source: `runs/live/leaderboard.jsonl` ∪ VM copy (150 snapshots, rank + top-5; `as_of` = sim noon), and per-team daily PnL for all 21 teams from `data/krejzac/days/*.json` (mirrored from the game dashboard; incl. partial 06-26). Per-team per-day numbers are PnL of the sim delivery day.

### Rank / gap over sim time (us vs #1 and #5; EUR)

| as_of (sim) | rank | us | leader | gap to #1 | gap to #5 (neg = we are above #5) |
|---|---|---|---|---|---|
| 2025-01-07 | 4 | 22,971 | Meow | 18,122 | −2,621 |
| 2025-01-19..02-11 | **1** | 182,833..306,164 | us | 0 | −61k..−123k |
| 2025-02-23 | 3 | 334,920 | Pastikari | 60,023 | −92,588 |
| 2025-03-18 | 3 | 324,763 | Pastikari | 77,788 | −77,152 |
| 2025-04-09 | 2 | 573,317 | Mixstars | 51,712 | −72,418 |
| 2025-05-13 | 1 | 610,487 | us | 0 | −112,630 |
| 2025-06-17 | 3 | 764,121 | Mixstars | 66,365 | −76,313 |
| 2025-07-10..08-06 | **1** | 915,927..1,048,607 | us | 0 | −95k..−131k |
| 2025-08-29 (+23 d at 60 MW) | **6** | 1,036,939 | aLLMighty aLLMonds | **282,012** | +365 |
| 2025-11-08 | 10 | 875,531 | aLLMonds | 771,311 | 199,747 |
| 2025-12-25 | 9 | 1,088,763 | gex | 786,820 | 378,742 |
| 2026-02-09 | 9 | 985,804 | gex | 780,817 | 388,125 |
| 2026-03-28 | 7 | 1,224,951 | Gaians | 567,925 | 224,001 |
| 2026-05-14 | 6 | 1,700,372 | Els | 604,278 | 78,057 |
| 2026-06-06 | 6 | 1,654,605 | Els | 959,822 | 138,556 |
| 2026-06-15 | 8 | 1,546,489 | Els | 1,127,816 | 313,731 |
| 2026-06-25 (latest) | **8** | 1,625,038 | Els Quantre Fantàstics 2,778,376 | **1,153,338** | **264,530** |

Rank counts over the 150 snapshots: #1 ×30, #2 ×20, #3 ×42, #4 ×5, #5 ×1, #6 ×6, #7 ×15, #8 ×20, #9 ×9, #10 ×2. Up to as_of 2025-08-06 (91 snapshots, 20 MW era plus the first days of 60 MW): #1 ×29, #2 ×19, #3 ×42, #4 ×1 (the very first snapshot); we were never below #4. After 2025-08-06 (59 snapshots): #1 ×1, #2 ×1 (both right after the switch), #4 ×4, #5 ×1, #6 ×6, #7 ×15, #8 ×20, #9 ×9, #10 ×2. In the 20 MW era gap-to-#5 was −59k..−138k whenever we were #1.

### Per-team EUR/round by phase (dashboard daily PnL; top 6 + us; field median of 21 teams)

| phase | rank 1 | 2 | 3 | 4 | 5 | 6 | us | field median |
|---|---|---|---|---|---|---|---|---|
| 20 MW, 211 d (to 07-30) | **us 4,269** | aLLMonds 4,136 | Mixstars 4,063 | Pastikari 4,001 | Els 3,952 | gex 3,562 | rank **1** | 2,815 |
| 60 MW, 330 d (07-31..06-26) | Els 5,911 | fritezovane 5,795 | Gaians 4,935 | aLLMonds 4,307 | 2Good2BeTrue 3,617 | Optimize 3,379 | **2,217, rank 13** | 2,999 |
| last 90 d | fritezovane 13,117 | Els 10,301 | Lož nemá nohy 7,744 | nahé op(i)ce 6,921 | aLLMonds 6,757 | – | 3,632, rank 12 | – |
| last 60 d | fritezovane 15,707 | Lož 12,426 | Els 12,406 | Gaians 8,640 | Meow 8,579 | – | 3,102, rank 14 | – |
| last 30 d | Meow 9,156 | fritezovane 8,518 | Els 7,960 | aLLMonds 6,594 | Watt Street 771 | – | −3,908, rank 19 | – |

Within 60 MW our 330-day t = 1.2 vs Els 2.7, fritezovane 2.9, Gaians 2.5, 2Good2BeTrue 3.2 (std 20.8k vs our 33.9k). Final totals (to 06-26): Els 2,670,762; fritezovane 2,597,982; Gaians 2,246,231; aLLMonds 2,188,447; 2Good 1,864,310; nahé op(i)ce 1,674,193; gex 1,669,688; **us 1,549,413 (rank 8)**.

### When we lost ground (us minus mean of final top-5, monthly; cumulative since Jan-25)

Jan-25 +181k, Feb −13k, Mar −61k, Apr +16k, May −28k, Jun +32k, Jul +8k (cum +135k at 07-31). Then: **Aug-25 −227k, Sep −84k, Oct −119k, Nov −11k, Dec −154k, Jan-26 −19k, Feb −84k, Mar +268k, Apr −18k, May −347k, Jun −107k** (cum −764k at 06-26). The five worst 30-day windows vs top-5 end 2026-05-30..06-13 (−357k..−344k). The decisive loss is Aug-2025 (first full month at 60 MW: −227k in 31 days, rank 1 → 5/6), then Oct–Dec 2025, Feb-26 and May–Jun-26. The one month we beat the top-5 at 60 MW was Mar-26 (+268k, when top-5 mean was −4k). Gap to #1 was 0 at 2025-08-14 and 1.15 M at 06-25.

Aggregate gap decomposition at 60 MW (Δ gap to #1): 0 → 1,152k over 330 days = −3.5k EUR/day vs the leader. Dashboard (`overview_all.json`) shows a −158k loss vs field median over 2026-05-10..06-07 (same size as Aug-25 −211k, Feb-26 −176k) — taken from the peer session's message, I did not recompute it.

## 4. Fills and limit prices

**Fill is a deterministic function of limit vs DA clearing price.** Of 63,469 logged order rows, 78.3 % fully filled, 21.6 % zero, 0.04 % partial. By `dist = side-sign × (limit − DA)` (positive = limit beyond DA, i.e. crossing):

| dist bucket (EUR) | 60 MW orders | fill | PnL | EUR/MWh filled | unfilled hyp. EUR/MWh | unfilled hyp. PnL |
|---|---|---|---|---|---|---|
| ≤ −20 | 3,270 | 0.00 | 0 | – | 7.59 | 138,164 |
| −20..−10 | 3,572 | 0.00 | 0 | – | 6.36 | 127,429 |
| −10..−5 | 2,552 | 0.00 | 0 | – | 2.66 | 38,233 |
| −5..0 | 3,019 | 0.00 | −234 | −4.26 | 1.12 | 19,127 |
| 0..5 | 3,541 | 1.00 | 53,503 | 2.66 | – | – |
| 5..10 | 3,728 | 1.00 | −63,914 | −2.97 | – | – |
| 10..20 | 8,466 | 1.00 | −10,941 | −0.22 | – | – |
| 20..50 | 20,621 | 1.00 | 96,349 | 0.80 | – | – |
| >50 | 9,723 | 1.00 | **694,480** | **12.00** | – | – |

(20 MW looks the same: fill 0.00 for dist ≤ −5, 1.00 for > 0; >50 bucket: 524 orders, +348k, 33.4 EUR/MWh.) So 90 % of 60 MW PnL (694k of 769k) comes from hour-sides where our limit was > 50 EUR beyond DA (high-conviction hours); the 0–50 EUR bucket nets +75k on 36k orders.

**Filled vs unfilled MW (hypothetical = signed realised−DA on unfilled MW, no own impact):**

| phase | filled MW EUR/MWh | unfilled MW EUR/MWh | unfilled hyp. PnL | realised PnL | realised + unfilled |
|---|---|---|---|---|---|
| 20 | 12.55 | 1.39 | 36,199 | 900,843 | 937,042 |
| 60 | 2.86 | **4.63** | **322,953** | 769,243 | 1,092,196 |
| 60 buy | 3.90 | 6.92 | 242,128 | 522,523 | 764,652 |
| 60 sell | 1.84 | 2.33 | 80,825 | 246,720 | 327,544 |
| 20 buy | 9.17 | −8.91 | −61,908 | | |
| 20 sell | 15.37 | 5.15 | 98,107 | | |

- 20 MW: skipping was **helpful** (filled edge exceeds unfilled by 12.97 EUR/MWh at day level, t 3.63, n 192) — passive limits filtered well.
- 60 MW: filled edge minus unfilled edge = −1.82 EUR/MWh at day level, **t −0.73 (n 268)** — no detectable favourable selection; point estimate says the orders that did not fill were better, especially buys (6.92 vs 3.90). By limit distance, unfilled ≤ −10 EUR beyond DA carried 7.6/6.4 EUR/MWh (265k hyp. PnL).
- 60 MW label comparison: h13-nonight (current): fill 0.72, filled 5.34, unfilled 7.53 EUR/MWh, unfilled hyp. +245k; thermal-nuc (no h13/nonight): fill 0.87, filled 5.38, unfilled 8.12 (+76k).
- Ladder halves (60 MW, hour-sides with exactly 10 tranches, n = 29,095 each): aggressive half (+OFF 20 / +10 EUR when |Ŝ|<13): fill **0.89**, PnL 416,660, filled 2.77 EUR/MWh, unfilled 7.11 (hyp. +130.9k); passive ladder half: fill **0.70**, PnL 356,285, filled 3.03, unfilled 3.73 (hyp. +191.3k). Per tranche rank: fill 0.89–0.90 for ranks 1–5, 0.69–0.71 for ranks 6–10; PnL per tranche ≈ 83k (ranks 1–5), 70–73k (6–10).
- Hour-level: fill rate is lowest 18–20 UTC (0.71–0.74 at 60 MW) and 17–22 UTC at 20 MW (0.61–0.68), highest 00–09 UTC at 60 MW (0.80–0.87).

## 5. Size utilisation

- Order size: at 20 MW one order per product-side (≈ 23.6 orders/day, 20 MW each); at 60 MW 10 tranches of ≤6.0 MW per product-side (≈ 210 orders/day: 164–240). Tranche count dist (60 MW hour-sides): 10 → 5,819; 2/4/6/8 → 72.
- Ordered MW over cap (hours with ≥1 order): **20 MW: 0.98; 60 MW: 0.96** (92 % of 60 MW hours have ≥ 90 % of cap ordered, 4 % have < 50 %). So we order ~full cap whenever we trade — sizing `q = min(cap, |Ŝ|/(2·0.0195))` equals cap for |Ŝ| ≥ 2.34 EUR (60 MW) and ≥ 0.78 (20 MW).
- Filled MW over cap (traded hours): 20 MW **0.72**, 60 MW **0.76** (by label: 0.84 plain thermal-nuc; 0.68 current h13-nonight). Over all 24 h × days (incl. no-order hours): ordered 0.97 (20 MW) / 0.84 (60 MW); filled **0.71 / 0.67**. Mean hours traded per day: 23.6 (20 MW), 21.1 (60 MW; current config trades hours 06–23 only → 18).
- Only one side per product is ever ordered (`abs net filled` = `filled` per hour).
- Leaders (dashboard-inferred `implied_avg_mw` = mean of |daily mean signed MW|, which nets intraday long/short; not comparable with our hour-level number): 60 MW phase — Els 34.7 MW (0.58 of cap), fritezovane 33.0, Gaians 31.4, aLLMonds 43.6 (0.73), 2Good2BeTrue 17.8, us 28.7 (0.48); field median 0.48 of cap. Share of days with |implied MW| ≥ 90 % of cap: aLLMonds 0.5, Els 0.3, fritezovane 0.2, Gaians 0.2, us 0.1. 20 MW phase — aLLMonds 16.8 MW (0.84), Els 14.7, Mixstars 13.8, gex 12.7, us 12.1; field median 0.56 of cap. Per-day std at 60 MW: us 33.9k vs Els 40.2k, Gaians 36.3k, fritezovane 36.4k, aLLMonds 46.0k, 2Good 20.8k — the leaders carry as much or more risk per day, not less.
- `research/rivals_live/REPORT.md` and `research/live_progress/REPORT.md` (data to sim 05-17 / 05-05, 20 MW era): leaders' PnL/day depends on being on the full side of the regime ("plný prodej" days: 10 teams had bit-identical PnL on 05-16/17); Mixstars/Els were not larger — cap is 20 MW per team.

## 6. Current live strategy (from `bot/strategy.py` → `strategy_v2rs` → `strategy_v2rb` → v2rd/v2r/v2)

Label: `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`.
1. **Signal Ŝ (EUR/MWh) = expected realised − DA spread per delivery hour**, built in layers (all in `bot/`): v2 ridge on forecast-vs-DA technology imbalances (wind, solar, load, thermal, returning outages; refit per gate, frozen model for live days) → v2r adds a lag-1 overlay (Ŝ += γ0 + γ1·mean spread of D−1 hours 00–11 UTC, refit per gate) → v2rb adds a level-drift shift = clip(0.5·EWMA(half-life 10 d) of daily mean (spread − Ŝ_v2r) over settled days ≤ D−2, ±15 EUR), needs ≥ 5 residual days, solar-geometry term **off** → + nuclear returning-outage merit-order adjustment (`THERMAL_MERIT=True`; fuel-limits and wind-level flags **off**). Side = sign(Ŝ): one side per product.
2. **D̂** (DA ridge forecast) + v2rd bias (mean DA−D̂ over the previous 7 d, ≥12 h, |bias| ≤ 100) anchors the limit prices.
3. **Size** q = min(cap, |Ŝ|/(2·K_REAL)), K_REAL = 0.0195 EUR/MWh per MW; cap is the exchange per-product-per-side limit (20/60/180 MW at the time of the round).
4. **Ladder:** n = `max_orders_per_side_per_product` tranches (1 at 20 MW; 10 at 60 MW as observed), each q/n MW (≥ 1 MW; floor to 0.001), limit_i = D̂(+bias) + sgn·(|Ŝ| − 2K·(i−½)·q/n), clipped to the price floor/cap. v2rs splits the book: round(n·0.5) tranches carry half of q shifted `OFF = 20` EUR/MWh more aggressive (limit further beyond DA) — **`WEAK_OFF = 10`** when |Ŝ| < `WEAK_S = 13` (H13); the other half sits on the plain v2 ladder. With n < 2 (20 MW era) it is the plain v2 ladder.
5. **Hour filter:** `NIGHT_OFF_UTC = {0,1,2,3,4,5}`: no orders for delivery hours 00–05 UTC at any cap (added after 60 MW data to sim 02-10 showed the block losing in 5/7 months; note says −2k EUR/day, t −2.2..−2.4, loss scales with cap; 550-day history without crowd says the opposite).
6. **Guards/fallbacks:** any exception in v2rb → v2rd → v2r → v2 → v1 → v0; recursion guard `_active`; `SF_V2RB_K=0` kill switch; D̂-bias outside bounds → plain D̂; no per-day loss stop, no position cap other than the cap, no |Ŝ| threshold (orders for every hour with Ŝ ≠ 0 apart from the hour filter).
7. Fill mechanics: orders are limits; **filled iff limit crosses DA clearing price** (section 4). So the ladder acts as a filter on |Ŝ| relative to (DA − D̂).

## Collector notes

- Data-gap: 52 sim days (2025-09-20..11-08 and 06-25/26) have no per-hour fills; I used the dashboard daily PnL (−65.8k) for them. Dashboard and logs agree to 1e-11 elsewhere.
- No 180 MW phase data yet; every number is 20 MW or 60 MW. 180 MW starts 03:00 UTC.
- Strong regime break at the 20→60 MW step: EUR/MWh 12.55 → 2.86, direction-correct days 62 % → 52 %, day std 12.5k → 35.4k, rank 1 → 13 in per-day mean (leaders at 60 MW: Els 5.9k, fritezovane 5.8k/day vs our 2.2k).
- 60 MW concentration is extreme: top-5 days = 65 % of the phase PnL, and the total ex top-10 days is −106k; hit rate 55 %, day-level direction 52 %.
- Money is made only in high-conviction hours: >50 EUR-beyond-DA orders +694k (12 EUR/MWh); everything else nets +75k. |ŝ|>15 ≈ all the PnL; |ŝ|<3 lost 77k.
- Hours 00–05 UTC lost 235k and 19–23 UTC lost 145k at 60 MW; 06–18 made +1,148k (20 MW: all hours positive). Nonight filter already in place for 00–05 since 03-05 (`h13-nonight`), 19–23 still traded.
- Fill is deterministic in limit vs DA; at 60 MW there is no measurable adverse selection (day-level t −0.73) and unfilled MW would have earned 4.6 EUR/MWh (323k hyp., no impact), mostly buys; at 20 MW filtering helped (t 3.6). Impact (K=0.0195/MW) not netted out of the hypothetical.
- We order ~96–98 % of cap every traded hour and fill 72–76 %: size is not the shortfall; leaders' inferred sizes (0.5–0.7 of cap) are no larger than ours; their per-day std is as high or higher.
- Strategy-label segments are different sim periods; none is a paired test. The label `night20` appears nowhere in `bot/*.py`.
- Peer message (Why-We-Outperform session) cited krejzac data: I used only the local mirror (`data/krejzac/`) read-only; its −158k/19 d figure is quoted, not recomputed.
