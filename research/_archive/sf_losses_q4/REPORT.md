# sf_losses_q4: where the live PnL went, 2025-08-02..10-27 (game days)

Data: VM `runs/live/pnl.jsonl` (last revision per day), `bot.jsonl`, `v2rb_shat.jsonl`, and the dashboard `teams?days=all` daily[]
(regime, dominant_driver), fetched 2026-11-28 23:46 UTC. Script: `losses.py /tmp/sfl` → `out.txt`. Read-only, nothing deployed.
Ŝ in `v2rb_shat.jsonl` is the **raw base Ŝ_v2r before the wind-level/thermal overlays** (see the docstrings in
`bot/strategy_v2rs_thermal.py` and `bot/strategy_v2rss.py`). It still includes lag1 while lag1 is on, so it is the counterfactual
"no-overlay" signal. Hours are UTC: sign(Ŝ) matches our side in 92.5 % of hours in UTC and 79.6 % in Prague time.
Rung half: within each (day, hour, side), the most aggressive ⌊n/2⌋ rungs count as "agg" (the +20 half) and the rest as passive.

## Headline
| segment | k€ | MWh | €/MWh |
|---|---|---|---|
| A 08-02..09-03 | **+172.1** | 37.1k | +4.6 |
| B 09-04..10-27 | **−135.6** | 59.8k | −2.3 |
(10-28/29 are not in the window. The extra ~−8k of the −143k comes from them.)

### Per config, in game-day order (strategy name taken from the round)
| config | game days | days | k€ | k€/day | weekday k€ | weekend k€ |
|---|---|---|---|---|---|---|
| fuel + kguard-nosolar + wind-level + thermal-nuc | 08-02..08-28 | 27 | +155.0 | +5.7 | +157.4 | −2.4 |
| kguard-nosolar + wind-level + thermal-nuc (fuel off) | 08-29..09-20 | 23 | −30.3 | −1.3 | +114.1 | **−144.5** |
| kguard-nosolar + thermal-nuc (wind-level off) | 09-21..10-08 | 18 | +53.0 | +2.9 | +126.8 | −73.8 |
| kguard-nosolar + thermal-nuc + **nolag1** | 10-09..10-27 | 19 | **−141.2** | **−7.4** | −24.2 | **−117.0** |

### Skill of base Ŝ (corr with realised−DA, hourly; sign hit rate)
| config | weekday corr / hit | weekend corr / hit |
|---|---|---|
| fuel+wind+thermal | +0.164 / 0.504 | +0.088 / 0.526 |
| wind+thermal | +0.207 / 0.529 | **−0.328 / 0.321** |
| thermal | +0.153 / 0.554 | +0.030 / 0.483 |
| thermal + nolag1 | **+0.002** / 0.494 | **−0.356 / 0.389** |

## Decompositions (segment B unless stated)
- **Weekday vs weekend:** A weekday +258.7k, weekend −86.6k. B weekday **+115.4k**, weekend **−251.1k** (16 days, −14.7 €/MWh).
  B Sundays alone come to **−236.0k** over 8 days (09-07 −48k, 09-14 −78k, 09-28 −29k, 10-05 −57k, 10-19 −39k), split
  buy −109k / sell −127k across every hour block. Saturdays are −15k.
  Over all hours, Ŝ has mean +3.8 on weekends against mean realised−DA of −1.6 (corr −0.10, hit 0.43), and corr +0.145 on weekdays.
- **Buy vs sell:** A buy +245.0 / sell −72.9k. B buy +15.1 / sell **−150.7k**.
- **Rung half:** B agg (+20) −112.1k / passive −23.5k. Hours where only the +20 half filled cost **−81.6k** in B (−1.4k in A).
  That is the sf60_fills adverse slice, and it gets worse when Ŝ is wrong. sf60_fills already tested limit-only fixes and they FAIL.
- **Hour of day:** B 00-05 −98.9k (−102k in A too, so this is structural), **06-09 −96.9k** (+46.7k in A: the big new hole,
  worst at h07 −30k and h09 −46k), 10-15 +24k, 16-19 +36k, 20-23 −0.4k.
- **|Ŝ| bucket:** B <6 **−114.2k**, 6-13 −19.7k, 13-25 −11.6k, >25 +9.8k. In A, >25 earned +209k. In B the confident hours stopped paying.
- **Dashboard regime:** B mixed +95.9k, one_sided_buy **−137.6k** (13 d), one_sided_sell −93.9k (8 d). We lose on trend days.
- **Dominant driver:** B load −134.3k (9 d), wind −40.1k (35 d), residual −45.3k, solar +34k, thermal +50k (1 d).
- **Month:** Sep (from 09-04) −28.8k, Oct −106.8k.

## Overlays: did they cause the drop?
Flipped hours are hours where the overlay pushed the side against sign(base Ŝ):
| config | hours | base Ŝ sign was right | PnL on those hours | MWh |
|---|---|---|---|---|
| fuel+wind+thermal | 38 | 0.58 | −16.9k | 863 |
| wind+thermal | 28 | 0.64 | −21.0k | 1007 |
| thermal | 29 | 0.59 | −3.1k | 773 |
| thermal+nolag1 | 69 | 0.61 | −29.6k | 2735 |
In every config the overlays' sign flips were wrong (base right 58–64 %). Together they lost **−70.6k**. Taking the base side at
the same size would have turned that into ≈ +70k, so the gain is up to ≈ +140k. That is an upper bound, because base |Ŝ| is
small in these hours and the base q would have been smaller. Size changes in hours that were not flipped cannot be computed
from the logs (Ŝ_final is not logged).
- **wind-level:** its live days include the worst weekend run (corr −0.33 on weekends) and −21k of flips. While it was on,
  weekdays still earned +114k. After it went off (09-21..10-08) the config made +2.9k/day. **Keep it off.**
- **thermal-nuc:** on throughout, so it has no off-period to compare against. Its flips cost −3.1k alone and −29.6k
  together with nolag1. It is not the main driver, but it is the only overlay left and its flip record is negative.
  Candidate to switch off, at low cost.
- **nolag1** (lag1 is part of base Ŝ, `bot/_v2r_core.py` LAG1_COLS): weekday corr fell from +0.15..0.21 to **+0.002**.
  The config makes **−7.4k/day**, the worst of the window, and has 2.4× the flip MWh. This lines up exactly with the
  October collapse. **Switch lag1 back on.** It is confounded with the period (19 days), but it is the only config whose
  weekday signal died.
- fuel off (08-29) coincides with the move from +5.7 to −1.3k/day, but that drop is entirely weekend (weekdays stayed +114k).

## 10 worst days (−550k together, against +36.5k for the whole window)
09-14 −77.8 (Sun), 08-24 −73.2 (Sun), 10-05 −56.9 (Sun), 09-19 −54.8 (Fri), 08-19 −50.2 (Tue), 08-26 −49.3 (Tue),
10-25 −48.1 (Sat), 09-07 −47.8 (Sun), 08-16 −46.7 (Sat), 08-10 −45.2 (Sun).
What they share:
- **7/10 are weekends** (base rate 30 %), 5 of them Sundays.
- **9/10 are dashboard one_sided days** (5 buy, 4 sell). On each one we were heavily on the **wrong side of the trend**:
  one_sided_buy days we were net seller (e.g. 09-14 sold 1095 MWh with realised−DA +69 €), one_sided_sell days net buyer
  (08-16 bought 1254 MWh at −43 €).
- |Ŝ| is small (mean 6–11, except 09-07 at 18 and 10-25 at 17). Low conviction, full fills, wrong sign.
- Dashboard wrong_side_cost 100–174k/day. The day's best team was different each time (no single rival pattern).
- Driver: wind 6, solar/load/residual 1 each. Overlays were *not* special on these days: flip MWh were small, so these are
  base-Ŝ sign errors.

## Top 3 loss sources (B, 09-04..10-27)
1. **Weekends, Sundays above all: −251k weekend, −236k on Sundays.** Ŝ is anti-correlated on weekends. A weekend
   size-down (or flat on Sundays) would have saved most of it. This is not pre-registered: check it on history before acting.
2. **nolag1 period 10-09..10-27: −141k (−7.4k/d), weekday signal corr → 0.** Re-enable lag1.
3. **Wrong-side days on one-sided trends: −232k on one_sided days**, concentrated in the +20 half when only it filled (−82k)
   and in the 06-09 block (−97k). This overlaps with #1.
Overlay sign flips: −70.6k over the window, base side was right 61 % of the time. wind-level off (already), thermal-nuc
off as a low-cost change, lag1 **on**.
