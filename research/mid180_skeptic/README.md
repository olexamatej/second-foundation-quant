# mid180_skeptic: is the 180 MW midday edge exploitable going forward?

This is an adversarial check of the lead180_reverse finding (a41de91) that midday 09-14 UTC trades about 10-19 EUR/MWh
below the day mean at 180 MW. I made no game API calls, used no SSH and did not touch `bot/`.

Data:
- krejzac mirror, refreshed to 2027-05-01.
- VM `rounds/r3/analysis`, fetched in month chunks to 2027-05-01 and cached in `data/mid180_skeptic/`.
- History 2023-24 and r1/r2 from `data/lead180_reverse/allhours.parquet`.
- Gate Ŝ from the deep_audit rebuild plus `runs/live/shat_final.jsonl`. The local Ŝ log ends 2027-04-04.

r3 has 160 days, 2026-11-23..2027-05-01.

**Verdict: do not add a bigger midday short. P(a bigger static midday short adds > 0 over the next 100 days) ≈ 0.35.
The safe maximum extra midday short is 0 MW; if one is wanted anyway, hard-cap it at 10 MW.** The midday was real at
the start of r3, but the crowd part of it has been gone since February.

## Method

- **Increments.** Each candidate is measured as an increment over the current live book Q0:
  - Q0 = b0.025 Ŝ + nonight + nobuy10-13 + shape14×2 + jump20.
  - Q0 is rebuilt per day from gate data (`common.py`). The Ŝ part is 0 where we have no gate Ŝ (2023-24, and r3
    after 04-04), so on those days only the impact cross term changes.
  - inc_d = Σ_h (q1−q0)·s − K·(q1²−q0²), with q1 = clip(q0+dq, ±cap).
  - K = 0.0195 is the main case; 0.03 is also reported.
  - Note: the working tree has an uncommitted `bot/strategy.py` edit that sets jump to 40 plus a night jump. The
    committed live book is jump20, which is what I used.
- **Tiers.**
  - Tier A: t_pre ≥ 2 (pre-r3 = 2023..r2 pooled), r3 ≥ 0 and r3 ex-top-5 > 0.
  - Tier B: t_pre and t_r3 have the same sign and z = (t_pre + t_r3)/√2 ≥ 2.
- **r3-only evidence.** Where only r3 supports something, I judge it by within-r3 stability (each month, the two
  halves, and the window after 02-01), not by choosing a window.

## 1. Multiple testing (`placebo.py`)

- **Rank.** The family has 84 windows: all single hours and all contiguous 4, 5 and 6 h windows. 09-14 ranks 3rd by
  t: t −3.17, mean −10.1 EUR/MWh.
- **Day sign-flip null.** The family-wise 95% threshold for max |t| is 3.09, so p_FW(09-14) = 0.041. The 99%
  threshold is 3.68. With 88 days it was p = 0.015, so the effect weakened as days were added.
- **7-day block bootstrap.** 95% CI [−16.7, −4.7]. The full-r3 mean is clearly negative.
- **Historical placebo.** I took 85 blocks of 160 days each from 2023..r2. Within a block, the maximum |t| over the same
  84 windows was at least 3.17 in 58% of blocks. So a "t > 3 window" in a 160-day block is normal, because shapes are
  persistent and seasonal. The specific 09-14 t never went below −2 in history (range −1.4..+2.7). The sign is new.
- **Forward test at day level.** corr(trailing 7/14/28-day 09-14 mean ending D-2, day-D 09-14 mean):
  - every period: −0.06..+0.11
  - r3: −0.04..+0.01
  - So any edge is a persistent mean, not a daily forecast.
- **Forward test at the decision horizon** (history-dominated). The trailing 60-day 09-14 mean against the next 100-day
  mean has corr −0.21, so it mean-reverts. When the trailing mean was below −5 EUR, the next 100 days averaged +0.5, and
  only 21% of those 100-day windows were negative.

## 2. Look-ahead (`lookahead.py`)

- The live `hour_shape` (imported from `bot/strategy.py` without editing it) matches `trail(DV, 14, lag 2)` to 2e-14
  on 25 random r3 days.
- I scrambled all spreads of D-1 and D. The shape for D did not change (difference 0.0).
- Every signal here uses data up to D-2 at most, and the solar input is the gate provider mean. No look-ahead.

## 3. Regime change (`regime.py`, `components.py`)

**09-14 shape (EUR/MWh) by r3 month:**

| month | mean | t |
|---|---|---|
| Nov | −7.9 | — |
| Dec | −14.3 | −2.4 |
| Jan | −7.4 | — |
| Feb | −19.9 | −2.5 |
| Mar | −4.6 | −0.5 |
| Apr | −7.5 | −1.0 |

By window:
- 11-23..01-15: −10.4 (t −2.4)
- 01-15..03-01: −16.5 (t −2.9)
- from 03-01: −5.2 (t −0.85)
- The linear trend is +1.6 EUR per 30 days; the fitted value went from −14 at the start to −6 now.

**The decisive split, using krejzac spread components.** I split the 09-14 shape into the solar forecast-error part
and the residual. The residual is the DA mispricing against fundamentals, which is where a crowd shows up.

| | spread | solar | residual |
|---|---|---|---|
| r2a / r2b | +3.9 / +6.9 | +6.6 / +7.8 | −2.7 / −0.7 |
| r3 Nov / Dec / Jan | −7.9 / −14.3 / −7.4 | +2.8 / +3.5 / +6.4 | **−14.5 / −12.4 / −9.8** |
| r3 Feb / Mar / Apr | −19.9 / −4.6 / −7.5 | **−14.1 / −5.4 / −16.8** | **+5.6 / +4.8 / +1.9** |

- **Nov-Jan:** the crowd overbought midday, as the lead180 papers say.
- **From February:** the residual is positive, so midday is now oversold relative to fundamentals. All of the remaining
  negative midday comes from the realised solar coming in above forecast in spring. That is a fundamental error the
  crowd cannot cause.
- **History of that solar error:**
  - month-mean sd 10.8 EUR
  - positive in 64% of 2025-26 months
  - lag-1 month autocorrelation +0.24
- **The field turned short midday.** I estimated effective MW from the exact identity PnL = Σ q·s, regressing day PnL
  on block spread sums. Midday tilt = 09-14 minus the mean of 06-08 and 15-23.

  | | Dec | Jan | Feb | Mar | Apr |
  |---|---|---|---|---|---|
  | field (20 teams, ex us) | +681 | +10 | −272 | **−1676** | **−1242** |

  Leaders in March/April:
  - EQF −351/−94 (t −3.2/−2.3)
  - Shift −199/0
  - Meow −162/−87
  - Mixstars −81/−148 (t −3.9 in Apr)
  - Gaians −122/+17
  - fritezovane −165/+98

  The leaders' midday short is now crowded. Shift has already left it in April.

## 4. Impact / capacity (`impact.py`)

- **Month-level regression.** Residual 09-14 shape on field midday tilt, over 7 periods (r2 halves and r3 months):
  residual = −5.6 − 0.0071·tilt, corr −0.79 in r3.
- **Where it closes.** The residual reaches 0 at a field tilt of about −790 MW. The field has been past that since
  March (−1242..−1676).
- **Structural check.** With the game's K of 0.0195, the Dec residual of −12 EUR corresponds to about 615 MW of excess
  field midday buying. Our whole remaining cap closes at most about 3.5 EUR of a gap like that.
- **Conclusion.** The capacity was a few hundred MW and the field has already used it. More short now trades against a
  residual that favours buying.

## 5. Candidates and the BUY_OFF objection (`cand.py`, `post.py`)

Increment over the live book, K = 0.0195, EUR/day.

| candidate | pre-r3 (t) | r2 | r3 (t) | ex-top-5 | h1 / h2 | from 03-01 | months + | z | verdict |
|---|---|---|---|---|---|---|---|---|---|
| S10 static −10 MW 09-14 | −197 (−2.1) | −432 (−2.5) | +532 (1.6) | +167 | +958 / +106 | −109 | 5/7 | −0.4 | KILL |
| S20 static −20 MW 09-14 | −423 (−2.3) | −888 (−2.6) | +1043 (1.5) | +313 | +1894 / +193 | −236 | 5/7 | −0.5 | KILL |
| S40 static −40 MW 09-14 | −914 (−2.6) | −1905 (−2.9) | +2005 (1.5) | +545 | +3693 / +317 | −536 | 5/7 | −0.8 | KILL |
| SOL10 −10 MW/GW solar shape | −2235 (−5.1) | −3298 (−3.6) | +4283 (2.3) | +2171 | +5062 / +3504 | +3708 | 6/7 | −2.0 | KILL (sign flips against history) |
| AD20 sign(trail28 mid)×20 MW | +242 (1.3) | +418 (1.2) | +947 (1.4) | +241 | +1662 / +233 | −185 | 4/7 | 1.9 | KILL |
| AD20 L56 | +240 (1.3) | +377 (1.1) | +1072 (1.6) | +343 | +1952 / +193 | −236 | 4/7 | 2.04 | PASS_B on paper; h2 ≈ 0, K 0.03 fails |
| SOLAD10 (C2, ±10 MW/GW adaptive) | +176 (0.4) | +456 (0.5) | +4590 (2.4) | +2631 | +5049 / +4130 | +4515 | 6/7 | 1.98 | PROMISING; K 0.03 z 1.35 |
| SHx4 (shape tilt 2→4) | +192 (0.9) | +276 (0.6) | +585 (0.7) | −356 | +1733 / −563 | −660 | 2/7 | 1.1 | KILL |
| SHMID (+2 MW/EUR at 09-14 only) | +113 (0.6) | +325 (0.8) | +157 (0.2) | −675 | +1107 / −792 | −1924 | 4/7 | 0.5 | KILL |
| live BUY_OFF 10-13, value | −477 (−2.9) | −1310 (−3.4) | −34 (−0.1) | −581 | +160 / −227 | −264 | 4/7 | −2.1 | KILL (worth 0 in r3) |
| live shape14×2, value | +96 (0.6) | −302 (−1.0) | +1944 (2.2) | +880 | +3543 / +344 | — | 5/7 | 1.98 | keep (adaptive) |

At K = 0.03 everything is a bit worse: AD20 L56 z 1.86 and SOLAD10 z 1.35, so nothing passes. 2027-05-01 is a single
day with midday +46 EUR, which gave SOL/SOLAD −29.5k.

**Static midday shorts** made their r3 money in h1, i.e. in the crowd window. In h2 they are flat (t ≈ 0.2), and from
03-01 they lose. That fits the residual flip.

**SOLAD10** is the only rule that keeps earning in h2 (+4.1k/d, t 1.2). Two cautions:
- Its r3 profit is the spring solar-error regime: realised solar above forecast in Feb and Apr.
- The same rule had no edge over about 1,400 pre-r3 days (t 0.4), and I chose it from about 9 variants (C1/C2 L14/28/56 here
  and in lead180_reverse).

It is a solar-error bet, not a crowd bet. It is not a "bigger midday short".

**BUY_OFF 10-13: is r2 relevant?** Yes, for two reasons:
- r2's positive midday (+4..+7) was the solar fundamental (+6.6/+7.8), not the crowd. That fundamental is
  regime-independent and sign-variable, and in r3 it has the same "can flip" nature.
- With today's book, BUY_OFF's r3 value is −34/d (t −0.1); the crowd-era h1 gave only +160. The shape tilt already
  shorts midday when it pays, so BUY_OFF adds nothing. Its only support was the residual crowd effect, which has been
  gone since February.

So r2 −1.3k/d (t −3.4) and r3 ≈ 0 together make BUY_OFF a KILL on Tier B (z −2.1). Rolling it back is an order-writing
change and needs the user's explicit OK.

## Final judgement

**Bigger static midday short (S10-S40, AD20).** P(> 0 over the next 100 days) ≈ 0.35, made of:
- **Crowd part:** the residual is now ≥ 0 and the field is −1.2..−1.7 GW short at midday, so it argues for less short.
- **Solar part:** forward expectation is about 0. Spring runs exist (ac1 +0.24), but in history a trailing midday mean
  below −5 was followed by a negative next-100-day mean only 21% of the time.
- **Our own evidence:** r3 h2 is about 0 and the window from 03-01 is negative. History is −2.1..−2.9 t.

Expected value is about −200..+200 EUR/d, and the downside, r2-style, is −0.4..−1.9k/d.

**Safe maximum:** 0 MW of extra midday short. Keep the adaptive shape14×2, which flips by itself if the shape reverses.
If someone insists, the hard cap is 10 MW, which costs at most about −0.4k/d in an r2-like regime.

**SOLAD10:** P(> 0) ≈ 0.55. It is a separate, solar-error idea. It is not robust at K 0.03 and has no pre-r3 edge, so it
needs a pre-registered forward test, not deployment.

## Files

- `fetch.py`: VM r3 analysis, GET only, month chunks, saved to `data/mid180_skeptic/r3_*.json`.
- `build.py`: builds `data/mid180_skeptic/hourly.parquet`.
- `common.py`: live-book rebuild and the increment proxy.
- `lookahead.py`: look-ahead check → `out_lookahead.txt`.
- `placebo.py`: multiple-testing and forward tests → `out_placebo.txt`.
- `regime.py`: monthly shape and effective MW → `out_regime.txt`, `out_regime_expo.csv`.
- `components.py`: component split → `out_components.txt`.
- `impact.py`: capacity → `out_impact.txt`.
- `cand.py`: candidates → `out_cand.txt`, `out_cand.csv`.
- `post.py`: sub-window increments → `out_post.txt`.
