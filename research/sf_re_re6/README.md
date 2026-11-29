# sf_re_re6: DA microstructure on live curves, and our book vs market/unlimited books

Data: live released curves `data/orders_decode/curves/` 2025-05-16..12-07 (206 days, 4944 h). 196 of these days carry a
`source_round_id` that matches a logged round of ours (`runs/live/pnl.jsonl` + VM copy `/tmp/sfm/pnl.jsonl`). The ten
days 10-30..11-08 have no matching round. No new days were fetched; `curves_2025-12-07` is the latest released day.

Method (`reclear.py`): our logged orders are subtracted from the cumulative curves, which leaves a **base curve** with
everyone except us. Alternative books are then re-cleared on it with `bot._v2_backtest.clear_book`.
**Validation:** clear(full) matches the logged DA and clear_book(base, our logged book) matches the logged DA and
fills on all 4704 traded hours (max |ΔDA| 5e-5 €, fills exact). Realised = logged. A sensitivity applies
realised' = realised − kr·(net_alt − net_act) with kr ∈ {0, 0.0195}. `analyse.py` → `out/analyse.txt`.
Periods: 20 MW = 05-16..07-30 (76 d); 60 MW = 07-31..12-07 (120 d); "current" = 09-04..12-07 (85 d, all after the
sf60_fills window).

## 1. Price impact K (€/MWh per MW, market order on the base curve, mean of buy and sell)
| | K6 | K20 | K60 | K120 |
|---|---|---|---|---|
| median, all hours | 0 | 0 | 0.0021 | 0.0027 |
| mean, all hours | 0.0070 | 0.0077 | 0.0077 | 0.0077 |
| median 20 MW phase / 60 MW phase | 0 / 0 | 0 / 0 | 0.0018 / 0.0023 | 0.0025 / 0.0028 |

K60 median by block (20 MW → 60 MW phase): 00-05 0.0015→0.0016, 06-09 0.0026→0.0025, **10-15 0.0008→0.0012**,
**16-19 0.0037→0.0039**, 20-23 0.0032→0.0033. By month the K60 median is 0.0015–0.0028 and shows no trend
(Aug 0.0027, Nov 0.0017, Dec 0.0028).
- The curve is a step function. 29% of hours have K60 = 0 (the order stays on the same step), p90 = 0.018. The mean
  (0.0077) matches the engine's K_DA 0.0086. **The ladder's K0 = 0.0195 is 2.5× the mean DA K and 9× the median.**
- K did not change between the 20 MW and 60 MW phases (mean 0.0076 → 0.0077). The other teams moving to 60 MW did not
  make the curve thinner.

## 2. Our own impact (DA moved against us by our book)
| phase | hours | median €/MWh | mean €/MWh | cost €/day |
|---|---|---|---|---|
| 20 MW | 1824 | 0 | 0.12 | 58 |
| 60 MW | 2880 | 0 | 0.36 | **469** (p90 850) |
At 60 MW our book moves the DA in 39% of hours, by 0.91 €/MWh when it does. The cost is 0.47k/day, against a
60 MW gap to the leaders of about 7–8k/day. **Impact does not explain the gap.**

## 3. Book style: paired daily Δ vs our actual book (ACT), €/day (t, ex-top-5), kr = 0
| book | 60 MW 07-31..12-07 (120 d) | current 09-04..12-07 (85 d) | 09-04..10-29 (56 d) | 11-09..12-07 (29 d) | €/MWh, current |
|---|---|---|---|---|---|
| ACT (ladder: ½ at +20 €, ½ passive) | 1875/day | 1229/day | −2816/day | 9040/day | 1.07 |
| **MKTall60** (±60 market at our side, the leaders' style) | −572 (−0.80), −1350 | −528 (−0.61), −1600 | −1557 (−1.27) | +1460 (1.80), +73 | 0.49 |
| MKTq (same MW as ours, unlimited) | −753 (−1.13) | −880 (−1.12) | −1506 | +328 | 0.26 |
| MKTagg (+20 half → market) | +4 (0.02) | +5 (0.02) | 0 | +14 | 1.04 |
| AGG (all 10 rungs at +20) | −746 (−1.61) | −899 (−1.75), −1398 | −1544 (−2.24) | +348 | 0.26 |
| **H13** (+20 → +10 when \|Ŝ\| < 13) | **+426 (2.41), +155** | **+336 (1.86), +29** | +513 (2.04), +56 | −8 (−0.04) | 1.40 |
| **PAS** (+20 half moved to passive level) | +701 (1.57), +197 | +853 (1.74), +181 | +1437 (2.18), +440 | −273 (−0.43) | 2.06 |
With kr = 0.0195 the numbers are the same within ±20 €/day for the ladder books, and somewhat worse for market books
(MKTall60 current −845, t −0.98).
- **Unlimited/market orders lose to our ladder in every window except the strong-trend month of Nov–Dec.** The leaders'
  edge is not their order type. Their unlimited orders work because their direction is right on trend days.
- At 60 MW the +20 € half is already effectively a market order (MKTagg ≈ ACT). Making the book *more* aggressive costs
  money and making it more passive gains. The gain comes from the sell side (current: PAS +60.6k on sells, +12.2k on
  buys; H13 +16.7k / +12.1k).
- In the trending window (11-09..12-07, edge 7.35 €/MWh) aggression pays (MKT90 +5973, MKT120 +10.5k, t 1.4). On
  choppy days it costs more (09-04..10-29 MKT120 −6.6k). That is the leaders' payoff profile.

## 4. Optimal size given the measured K and our Ŝ skill
- Hourly skill against the base DA: 20 MW phase hit 0.556 and edge +7.57 €/MWh; 60 MW phase hit **0.487** and edge
  **+1.43** (current +0.95). The gap is direction skill, not microstructure.
- q* = edge/(2K): 0.95/(2·0.0067) ≈ 70 MW on mean DA K, 227 MW on median K. Adding the inferred realised kr 0.0195 gives
  q* ≈ 18 MW. So the cap of 60 is optimal only if the realised self-impact is small.
- Edge by |Ŝ| quartile (09-04..12-07, 1680 h): ≤5.4: +1.67; 5.4–12: −1.86; 12–21: +3.10; >21: **+7.09** (hit 0.54).
  This is not monotone, and |Ŝ|-scaled sizing does not survive (105 d with Ŝ, Δ vs ACT): S13 (½ size if |Ŝ|<13) +529
  (t 0.64, ex5 −647); S21 +539 (0.34, ex5 −1425); Z5 (skip |Ŝ|<5.4) +252 (0.31, ex5 −1007).
- Market size curve, current window, €/day: MKT6 130 · 24 454 · 48 722 · 60 792 · 90 764 · 120 435. PnL is flat
  above about 48 MW, so more size is not free money.

## Regimes and scenarios used
Cap phase (20 vs 60 MW), hour blocks 00-05/06-09/10-15/16-19/20-23, month, |Ŝ| quartile, and side. Two calendar
windows in the current period: "choppy" 09-04..10-29 (ACT −2.8k/day) and "trend" 11-09..12-07 (ACT +9.0k/day).

## Ranked fix candidates (none deployable on this evidence; all live-only except H13's history t 1.41)
1. **H13**: the most robust live result. +426/day, t 2.41, ex5 +155 on 120 d. Out-of-sample after the sf60_fills
   window (09-04..12-07): +336, t 1.86, ex5 +29. History t 1.41 (sf60_fills), so it FAILS the t ≥ 2 history bar.
   It is the only limit change with live t > 2 that stays positive ex-top-5.
2. **PAS** (drop the +20 € aggression and put the whole book on the passive ladder; ≈ "T∞"): +701/day, t 1.57, ex5
   +197, and +853 (t 1.74) on 09-04..12-07. Larger but noisier than H13, and it loses in the trend month (−273).
   Needs a history check (sf60_fills "B without +20" was noise on history).
3. **Re-estimate K0 used in the ladder** (0.0195 vs measured DA K mean 0.0077 / median 0.002). The rung spacing
   2·K0·q/m and q = |Ŝ|/2K0 are both built on it. With a lower K the cap binds even more often, so this matters for
   spacing more than for size. Untested.
4. Not a fix: switching to market/unlimited orders (−0.5..−0.9k/day, t −0.6..−1.1), |Ŝ| sizing (ex5 < 0) and bigger
   size. The leaders' gap is direction/level (see the brief: their beta to full_buy), not execution.
