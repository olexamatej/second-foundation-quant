# opp180_ourpnl: where our realised r3 PnL comes from, and where we lose to Els and Meow

Research only. Nothing in `bot/` was edited, there were no game-API calls, and only GET requests were made to the VM
dashboard. **Data cutoff: VM `rounds/r3/analysis` fetched 2026-11-29 in monthly chunks; settled to 2027-06-30 23:00 UTC.**
The krejzac mirror is complete through 2027-06-28; 2027-06-29/30 come from the VM only. The main window is **May–Jun
2027 (61 days)**. Our realised PnL is `team.pnl_eur`, which equals q·y exactly; y is the post-clear spread, so our own
impact is already included. The krejzac day PnL matches the VM to 0.0 EUR/day.

Scripts: `fetch.py` downloads into `cache/`, which is gitignored. `attrib.py [A B]` writes `out_A_B.txt` and
`days_A_B.csv`. `drill.py` gives the hour × component table and counterfactuals. `hist.py` scores the shape leg by hour
block. `solar_screen.py` and `solar_tilt.py` cover the fix candidate.

## Method
The components are rebuilt gate-legally from the `strategy` name logged on each row, using the bot/strategy.py
formulas:
- **shape:** 2 MW/EUR × the hour's mean (spread − day mean) over D-15..D-2.
- **jump:** J·z·w(h), with z = (provider-mean wind at D 00h − D-1 23h − 300) / 2300.
- **night book:** NJ·z.

The forecasters_mw values match the bot's `wind_h23.json` to the MW. The book fills essentially at its intended size:
- Night q / intended night jump = 0.99.
- Within-day slope of q on the shape tilt is 1.04, and on the jump 0.91.

So the shape and jump legs are attributed at fitted fill. The remainder is the Ŝ ladder, split into its day mean
(06-23) and the intraday deviation from it. The rhat-mm days (05-27..31) form a separate bucket. On nobuy10-13 days the
blocked hours carry no position and so no PnL.

## Our realised PnL, May–Jun: 4,187 EUR/day (t 1.09)
| component | EUR/day | t | mean abs MW |
|---|---|---|---|
| Ŝ ladder, day mean | +522 | 0.43 | 5.6 |
| Ŝ ladder, intraday | +501 | 1.16 | 4.2 |
| shape tilt (realised) | −191 | −0.08 | 15.9 |
| wind jump, day hours | +1,753 | 0.69 | 10.7 |
| night jump book 00-05 | +717 | 1.54 | 4.2 |
| rhat-mm days | +883 | 1.36 | 3.7 |

- Over Apr 5–Jun the shape is −182 and the jump +2,186 (t 1.14).
- Run as a standalone leg on the current book (no buy block), the shape scores +1.43k in May–Jun (t 0.56).

Our book is small: mean |q| is about 30 MW against the 180 MW cap. Ŝ contributes only about 10 MW because β is 0.025.

**By hour (EUR/day):** 00-05 +1.11k · 06-07 +0.41k · **08-12 −1.41k** · 13-18 +3.15k (h14 alone +1.22k) · 19-23 +0.92k.
In 08-12 the shape leg loses −2.01k/day while the jump leg gains +0.91k.

**By month:** May +5,983 (every component positive) · June +2,330 (shape −1,752, jump +2,659). The worst day is
06-08 at −74.5k, of which the jump leg is −60.7k (z +1.7 on a solar sell day).

## Us vs the leaders on the same days (EUR/day; the window share is the gap × n / 61)
| day type | n | us | Els | Meow | gap vs Els | window share vs Els |
|---|---|---|---|---|---|---|
| one_sided_sell | 13 | −12,501 | +52,272 | −1,245 | −64,773 | **−13.8k** |
| one_sided_buy | 13 | +28,556 | −8,801 | +36,292 | +37,357 | +8.0k |
| mixed | 33 | +2,171 | +8,993 | +4,310 | −6,822 | −3.7k |
| solar-driven (≥30 % solar-dominant h) | 23 | +4,499 | +24,738 | +22,256 | −20,239 | **−7.6k** |
| wind-driven | 21 | +4,023 | +19,826 | +4,562 | −15,803 | −5.4k |
| small wind jump (abs z < 0.5) | 29 | +812 | +27,651 | +6,189 | −26,140 | −12.4k |
| big wind jump | 32 | +7,245 | +2,828 | +13,695 | +4,851 | +2.5k |

- On one-sided days our implied side is right only 54 % of the time, against Els 62 % and Meow 65 %.
- corr(our day-mean q, day spread) is +0.14, against Els +0.23 and Meow +0.27.
- On sell days our book is net long (implied +7 MW against Els −46). The shape leg (−6.4k) and the jump leg (−4.2k) both
  sit on the wrong side.

## Top 3 leaks
1. **Day direction on one-sided sell days: −13.8k/day vs Els, −2.4k/day vs Meow.**
   - Our losses there come from the shape and jump legs.
   - We have no day-level view when the wind jump is quiet: on small-jump days we make +0.8k against Els +27.7k.
   - No gate-legal fix exists here. dayside_SYNTHESIS and dayside3_* killed 20+ day-direction candidates, and this
     study does not redo them.
2. **Solar days: −7.6k/day vs Els, −6.7k/day vs Meow.** On these days our Ŝ day-mean leg is −3.6k/day.
   **The fix below passes the gate.**
3. **Midday 08-12 shape leg: −2.0k/day realised.** The tilt carries +8..18 MW long at 09-12 from the lagged 14-day
   shape. **This is not a fix.** The same block scores r2 −0.07k (t −0.2), r3 Nov–Apr +0.49k (t 0.7) and May–Jun
   −0.98k (t −0.6). Switching it off would be a recent-window flip.
   - Also tested: clipping the jump z to ±1 gives +0.23k/day (t 0.4). It does not fix the 06-08 tail.

## Fix candidate: solar-forecast anomaly fade (`solar_tilt.py`)
q_h += −10 MW per GW × (provider-mean solar forecast for D h − mean of the same hour's forecast over D-15..D-2),
hours 06-19, clipped at ±40 MW. The inputs are gate-legal: the brief's forecasters_mw (marked `known_at_gate` by the
dashboard) and settled data through D-2. G was fixed before scoring; 5 and 20 MW/GW give the same t.

| period | EUR/day (K 0.0195) | t | ex-top-5 | months + | K 0.03 |
|---|---|---|---|---|---|
| r2 07-31..11-22 (60 MW, 478 d) | +1,626 | **4.30** | +1,267 | 15/17 | +1,629 |
| r3 11-23..04-30 | +1,176 | 1.85 | +449 | 2/6 (Feb +2.7k, Apr +4.1k) | +1,166 |
| May–Jun (live window) | +2,491 | 1.89 | +397 | 2/2 | +2,458 |
| paired Δ on our realised book, May–Jun | +2,471 | 1.89 | +393 | | +2,426 |

- The placebo (the same tilt built from D-7's forecast) gives −0.2k / −0.0k / −1.1k, all |t| < 0.9.
- By day type in May–Jun: solar days +5.3k, wind days +4.8k, one-sided sell +4.65k, other −4.2k.
- **Tier A: PASS.** Hist t 4.3 ≥ 2, live is not worse, and ex-top-5 > 0. Tier B gives z = (4.30 + 1.89)/√2 = 4.38.

Caveats:
- This is a linear proxy, not a curve re-clear.
- In r3 the gain comes mostly from 2 of 6 months.
- The field already loads short on solar level (lead180_fund), so crowding can erode the edge.
- lead180_fund's SOL_−3 (day solar *level*) was KILLed. This candidate is different: an hour-specific anomaly against
  the trailing 14 days.

**Any live change needs the user's explicit OK.** First step: run a curve re-clear on top of the live book (which now
has `RHAT_UNIFIED_ALPHA` 0.55).
