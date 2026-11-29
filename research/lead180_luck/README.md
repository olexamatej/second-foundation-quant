# lead180_luck: are the r3 (180 MW) leaders skilled or lucky?

Angle: a skeptic's look at luck and correlation. Read-only. No game API calls, nothing live changed, bot/ untouched.
Data: krejzac mirror (refreshed 2026-11-29, r3 = 101 settled days 2026-11-23..2027-03-03; also re-run on the
81-day window to 2027-02-11), `runs/live/pnl.jsonl` (our hourly book), and the 2023-24 archive `prices_hourly`.
The dashboard `rounds/r3/competitors` endpoint returned `disk I/O error` (one request), so it was not used.
Rivals' hourly positions are not published, so every behaviour below is inferred from daily PnL regressions.

Scripts: `panel.py` (builds `data/lead180_luck/{team_day,hours,days}.csv`), `luck.py [END]`, `regime.py`,
`behav.py`, `copy_test.py`. Outputs: `out_luck.txt` (101 d), `out_luck_to0211.txt` (81 d), `out_regime.txt`,
`out_behav.txt`, `out_copy.txt`.

## 1. Verdict: the r3 leaderboard looks like noise. r2 had real skill dispersion.

| test | r3 (101 d) | r3 (81 d) | r2 60 MW (452 d) |
|---|---|---|---|
| var of excess t across 21 teams (no skill gives about 1) | **1.09** | 1.17 | **2.52** |
| teams with \|t_excess\|>2 (null expects 1.0) | 1 | 1 | 5 |
| cross-team sd of totals vs sign-flip null, P(null ≥ obs) | 0.34 | 0.34 | - |
| top-1 total vs null p50 | 694k vs 956k (P 0.75) | 547k vs 801k (P 0.75) | - |

- **Null.** Each team keeps its own daily excess-vs-field noise, with signs flipped at random. That null produces
  a larger leader total than the observed one about 75 % of the time. The observed rank-4 total (381k) is at null P 0.28.
- **Ranks do not persist.** Spearman of team totals between full r3 months: Dec-Jan -0.07, Jan-Feb -0.30, Dec-Feb +0.13.
  In r2 the mean adjacent-month correlation was +0.08. Monthly totals are mostly noise at both caps.
- **r2 skill did not carry into r3.** Spearman of t_excess r2 -> r3 is **-0.04** (r1 -> r2 +0.30).
- **The board reshuffled in 20 days** (2027-02-11 -> 03-03). Shift Happens went #1 (+547k) -> #4 (+381k). qs595 went
  #7 (-70k) -> #2 (+404k). Pastikari went #4 -> #7 and Lambda Mačka #12 -> #5.
- **Concentration and ex-top-k (101 d, k EUR).** Mixstars total 694 / ex5 **+76** / ex10 -299. qs595 404 / -262 / -545.
  Meow 389 / -99 / -421. Shift Happens 381 / -593 / -1131. Pastikari 92 / -1223 / -2035.
  Only Mixstars stays positive ex-top-5. Its excess t (2.0-2.5) is about what the best of 21 null teams reaches
  (P(max of 21 |N(0,1)| ≥ 2.5) ≈ 0.12). Mixstars was #19 in r2 (t_excess -2.0).
- **Block bootstrap (5-day blocks, 4000 draws) of P(top-4):** Mixstars 0.78, qs595 0.45, Shift 0.42, Meow 0.38,
  Lambda 0.39, Pastikari 0.34, us 0.01. Our rank interval is 6..15 (median 10). We sit mid-board by construction.
- **Monthly (k EUR), us / median.** Nov -336/-189, Dec +312/+232, Jan +36/-62, Feb -131/+17.
  Leaders by month: Shift Happens -110/+417/+188/-75, Mixstars -87/+410/+224/+205, Meow -146/+366/+138/+50,
  Pastikari -168/-658/**+1192**/-255. Pastikari's whole year comes from January.

## 2. Why the r2 leaders (Gaians, fritezovane opice, EQF) are not the r3 leaders

- **Their r2 edge was hourly timing and shape, and that edge disappeared at 180 MW.** Loading on oracle |spread| with
  full_buy (FB) as control, r2: Gaians 0.19 (t 2.9), opice 0.25 (t 3.8), EQF 0.08. Loading on SHAPE in r2:
  0.26 (2.4) / 0.37 (3.6) / 0.18 (1.6). In r3 the same loadings are -0.05 (-1.0) / -0.03 (-0.3) / +0.07 (0.7) for
  ORA and -0.03 / +0.11 / +0.09 for SHAPE. The field median moved the same way: ORA 0.053 -> -0.027, SHAPE 0.097 -> -0.040.
- **The field as a whole loses at 180 MW.** Field-mean oracle capture is 12.7 % (20 MW) -> 4.4 % (60 MW) -> **-1.4 %**
  (180 MW), and the best team captures 3.3 %. Daily PnL sd per MW of cap falls 807 -> 573 -> 383. This fits the
  crowd/impact picture: everyone trades the same shape, and the impact cancels it.
- **What remains in r3 is mostly day direction at 3x size, and that is variance.** Over r3 the sum of FB swings by month:
  Dec +920k, Jan -1343k, Feb -717k. Leaders' dir part (b_month·ΣFB) was positive in every month for Mixstars
  (+119/+286/+115k), Meow (+61/+150/+94) and Shift (+239/+70/+117). Their FB beta followed the month's sign
  (Dec +, Jan/Feb -). The field median beta also drifted: 0.20 Nov -> 0.18 -> 0.02 -> -0.06 -> -0.26 Mar.

## 3. Which leader behaviours persist across Dec / Jan / Feb

Spearman of each loading across the 21 teams, month to month: FB beta +0.10 / **+0.53** / +0.15, intercept -0.32 / -0.35,
ORA -0.48 / -0.03, SHAPE +0.22 / -0.36, MOM +0.05 / -0.08, F_wind -0.38 / -0.11, hour blocks between -0.22 and +0.47.
**No behaviour is a stable cross-team trait** that tracks success.

Within individual leaders, these traits recur:
1. **Less long than the field in every month.** Mixstars/qs595/Meow FB beta 0.13/-0.03/0.07 (Dec, field 0.18),
   -0.21/-0.12/-0.11 (Jan, field 0.02), -0.16/-0.09/-0.13 (Feb, field -0.06). The same trait in r2
   (Mixstars -0.28, qs595 -0.15, field -0.10) put both at the bottom (#19, #21).
2. **Trend following.** Mixstars' PnL loads on sign(trailing 5-day mean spread, lag 2)·FB: r3 t 6.1, r2 t 11.0,
   and positive in all 3 r3 months. Lambda Mačka shows the same (r3 t 4.0, r2 t 6.1). The trait is persistent, but the
   signal has no live value: corr(trail5_lag2, day-mean spread) is 0.151 (r1), **0.011 (r2), 0.023 (r3)**, and the sign
   hit rate is 0.51-0.52.
3. **Late short (20-23 UTC) and night short.** This holds for leaders and the field alike (field median block beta
   l20_23 -0.27 r2, -0.39 Dec, -0.20 Jan). It does not distinguish the leaders.

## 4. Proxy test of copying (tilt = 10 % of cap, K 0.0195, on our logged hourly book, clipped to cap)

dPnL_h = q·s - K·q·(p+q). History uses a tilt only (p = 0). Every signal uses only days ≤ D-2.
Caveat: K covers own impact only. At 180 MW the field's reaction is not modelled.

| candidate | hist 2023-24 t | r2 t | r3 €/d (t) | r3 ex5 | r3 months Nov/Dec/Jan/Feb (k) | verdict |
|---|---|---|---|---|---|---|
| MOM5 trend follow (Mixstars) | +3.41 | -0.61 | -199 (-0.10) | -197k | -24/+246/-63/-148 | KILL (sign flip) |
| MOM20 month-regime follow | +0.68 | +0.32 | +2312 (+1.23) | +66k | -45/+83/+176/-12 | PROMISING (same sign, z 1.35 < 2) |
| SHORT static (below-field long bias) | +0.72 | -0.83 | +1722 (+0.91) | -14k | +42/-92/+128/+65 | KILL (ex5 < 0, r2 -, earlier B4short2 dead) |
| LEADB copy top-4 trailing beta | n/a | -0.04 | +55 (+0.03) | -162k | -94/+83/+205/-219 | KILL |
| FADE minus field trailing beta | n/a | -1.26 | -471 (-0.26) | -223k | +42/-92/+51/-17 | KILL |
| LATE_SHORT 20-23 UTC | +3.96 | +1.56 | -107 (-0.27) | -46k | +5/-10/+7/-17 | KILL (r3 sign flip) |

No candidate reaches Tier A or Tier B. **No live change is proposed.**

## Takeaways
- The r3 leaderboard can be explained by variance. Leaders have high-vol books that were on the right side of the
  Dec (+) / Jan-Feb (-) month-level direction. Monthly ranks do not persist, and the top 4 changed within 20 days.
- r2 skill (hourly timing) was real, and the 180 MW impact removed it for everyone. That explains the r2 -> r3 turnover.
- Our r3 ex-top-5 is -481k, and our excess t is ~0 (rank interval 6-15). We are field-like, with corr 0.75 to Gaians
  and 0.69 to Shift Happens. The way to climb is lower variance or a real direction signal. Copying leaders does not help.
- The only lead worth a pre-registered follow-up is MOM20, as a month-regime follow. It is weak, and it is the kind of
  day-level tilt that earlier syntheses warned about.
