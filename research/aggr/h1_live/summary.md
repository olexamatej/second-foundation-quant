# H1/H2 aggression on live days (live replay)

Script: `run.py` (inputs and fill/impact model as in `research/sizing/live_replay.py` for 01-05..02-12 and `live_replay_late.py`
for 03-15+), summary: `summarize.py` -> `summary.csv`, `summary_raw.txt`. 57 replayable days (39 Jan–Feb, 18 Mar–Apr).
02-13..03-14 has no stored Ŝ. 10 orders at 60/180 MW, 1 order at 20 MW. Own impact removed, then re-applied (KREAL 0.0195, KDA 0.0087).
`aggX_1` = the whole book +X EUR more aggressive. `aggX_0.5` = half the book (agg20_0.5 = v2rs). `agg100_1` = near-fill-all limit.
`h16_19/h16_23_40[_v2rs]` = whole book +40 only in those UTC hours, otherwise v2rb (or v2rs).

## Mechanics
A filled order settles at DA, not at its limit (live pnl.jsonl: pnl = ±mw·(realised − DA)). Uniform price, and the replay does the same.
The offset therefore costs nothing in price. It only changes which hours fill. With our size it also moves DA through KDA·net, and that cost is the same for any fill.
So every Δ is "extra fills on hours that pay" minus "extra fills on hours that lose".

## Results (57 days, final run), D̂ base (v2rb), Δ vs v2rs (k EUR, 57 days, paired daily t)
| variant | 60 MW Δ | t | Mar Δ | worst-day Δ | 180 MW Δ | t | Mar Δ | worst-day Δ | better days (180) |
|---|---|---|---|---|---|---|---|---|---|
| base (v2rb) | −88 | −2.4 | −8 | −18 | −274 | −2.6 | −36 | −35 | 15 |
| **agg10_1** | **+54** | **2.9** | **+27** | **−7** | **+101** | **2.0** | **+64** | **−13** | 33 |
| agg20_1 | +65 | 1.9 | 0 | −13 | +141 | 1.7 | 0 | −35 | 37 |
| agg40_1 | +88 | 1.6 | 0 | −18 | +166 | 1.2 | −12 | −58 | 35 |
| agg60_1 | +85 | 1.6 | 0 | −18 | +163 | 1.2 | −12 | −58 | 35 |
| agg100_1 (≈fill all) | +85 | 1.6 | 0 | −18 | +163 | 1.2 | −12 | −58 | 35 |
| agg40_0.5 | +10 | 0.8 | 0 | −6 | +29 | 0.8 | +7 | −19 | 13 |
| h16_19_40 (else v2rb) | −52 | −1.5 | +25 | −13 | −158 | −1.6 | +55 | −35 | 16 |
| h16_23_40 (else v2rb) | +9 | 0.2 | +43 | −18 | +16 | 0.1 | +128 | −43 | 25 |
| h16_19_40_v2rs | +28 | 1.4 | +22 | −6 | +73 | 1.3 | +58 | −14 | 21 |
| h16_23_40_v2rs | +55 | 2.1 | +31 | −6 | +145 | 1.9 | +85 | −19 | 32 |

v2rs total: 60 MW 1329k, 180 MW 3207k. Worst single day at 180 MW: v2rs −270k, agg10_1 −248k, agg40_1/100 −310k.
Fill rate (orders): v2rb 0.81, v2rs 0.97, agg10_1 0.92, agg40_1 0.99.
no_dhat base: every no_dhat variant loses heavily in March (e.g. 180 MW agg10_1 −466k Mar, base −871k Mar). That base is out.

Gain decomposition at 180 MW vs v2rs (sum of hourly Δ>0 / Δ<0): agg10_1 +365k / −264k; agg40_1 +619k / −452k;
h16_23_40_v2rs +272k / −128k. More aggression mostly buys more correct-side fills, but it also buys about 70 % as much in adverse fills.
The net t falls as the offset grows.

## Sanity
- 20 MW, 1 order: replay v2rb base 444k vs live 439k on the same 57 days (Jan–Feb 300 vs 295, Mar–Apr 144 vs 144). Daily corr 0.85.
  Jan–Feb live was v2, not v2rb, so the match there is partly luck. Mar–Apr is the clean comparison.
- All-fill. Over all live days (pnl.jsonl): actual 486k vs all-fill 549k (+63k), in line with the parent's +59k.
  By window: 01-01..02-12 −36k (unfilled orders were the losers!), 02-13..03-14 +74k (not replayable), 03-15+ +25k.
  Most of the parent's +59k therefore comes from the window we cannot replay. On the replayable Jan–Feb days live selection was positive.
  The replay still gains from aggression on Jan–Feb, because v2rb's Ŝ/side differs from live v2.
- At 20 MW the half-book variants are not v2rs (n=1, so v2rs = v2rb live). Ignore the 20 MW Δ vs agg20_0.5 column.

## Recommendation
For 04:00 / 180 MW, agg10_1 is a conditional GO: the whole book +10 EUR, D̂ base.
It is the only variant positive in both halves (Jan–Feb +37k, Mar +64k), with t≈2 at both 60 and 180 MW and the smallest daily tail vs v2rs (−13k).
The larger offsets add total but carry March ≈ 0 and fatter tails. The hour-window variants need code changes and are not more robust.
Change: `bot/strategy_v2rs.py` module constants (env) `SF_V2RS_FRAC=1`, `SF_V2RS_OFF=10`.
`ladder()` then calls `_tranches(s, d, q, n, lo, hi, 10.0)` on the whole q (na = n, no passive remainder). That is identical to the replayed agg10_1 sizer.
Condition: the 550-day h1_hist must not show significant harm for agg10_1. The live t≈2 rests on 57 days in one sample.
