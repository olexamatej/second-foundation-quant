# t_jump_analogs: other midnight-reset jumps beyond the wind provider mean

Research only. Nothing in `bot/` was changed and no game/VM API was called. Data comes from the krejzac mirror plus local
CSVs (`build.py` builds `/tmp/tja/panel.parquet`, 935 days from 2025-07-31 to 2028-02-20).

Scripts and their outputs:
- `screen.py` writes `out_screen.txt` (raw jumps).
- `screen2.py` writes `out_screen2.txt` (centred load/thermal jumps, walk-forward provider weights).
- `incr.py` writes `out_incr.txt` (pre-registered increments over the live net: proxy, curve re-clear, placebo).
- The configs were fixed in `PREREG.md` before any increment number was computed.

## What is already live (checked in `bot/`)
- **load_f2 midnight jump.** `strategy_rhat_mm.py` applies R̂ += −6 EUR·(load_f2(D,00) − load_f2(D−1,23))/1200, with
  weight 1 for hours <12 and 0.5 after.
- **Evening wind jump.** rhatu adds +12 EUR·z in hours 18-23, and +25 EUR·z at night, on top of the book.
  - The actual net loads about +20 MW/z in 18-23 from 2027-11 on. It was about 0 before 2027-09.

## Screen: gross unit PnL Σ x·y per day, and persistence (corr of x with the quantity's own later error)

| candidate | persistence corr | gross t R2 / R3 (06-11 block) | verdict |
|---|---|---|---|
| load mean jump (centred by trailing realised jump, lag 2) | ≈ 0 (−0.05..+0.02) | −1.2 / −0.8 | KILL: the bias does not persist |
| per-provider load jumps | ≈ 0 | lf2 (live) −1.5/−1.6; others mixed or sign-flipping | KILL: only lf2 is consistent, and it is already live |
| thermal announced jump | ≈ 0 | −1.2 / −1.4 (raw) | KILL. `available` is ex post, so no available jump is possible |
| solar sunrise vs D−1 sunrise | +0.1 | −2.5 / +1.2 | KILL: the sign flips. There is no continuity anchor across days |
| DA-view wind jump (instead of provider mean) | same as z | residual vs z ≈ 0 | KILL: corr with z is 0.95 |
| per-provider wind, WF-weighted | same as z | same per-unit t as z | goes to increment test (C3) |
| wind z in hours 18-23 | −0.03 / −0.06 | 18-23: +1.8 / +1.8 | goes to increment test (C1, C2) |

## Increments over the actual live net (EUR/day, t)

| config | proxy K .0195: R2 (60 MW) | R3 (180) | new 60 | ex5 | months | zc | re-clear R2 / R3 | placebo share ≥ real | verdict |
|---|---|---|---|---|---|---|---|---|---|
| C1 EVE20 (+20·z in 18-23) | −681 (−0.9) | +501 (1.6) | +819 (1.1) | −463 | 18+/13− | 0.44 | −205 (−0.2) / +476 (1.2) | 0.005 | **KILL** |
| C2 EVE40 | −544 (−0.7) | +877 (1.4) | +1499 (1.0) | −306 | 17+/14− | 0.49 | −87 (−0.1) / +796 (1.0) | 0.025 | **KILL** |
| C3 WFW (WF provider weights, rescaled) | −808 (−1.1) | −780 (−2.1) | +53 (0.1) | −1172 | 10+/21− | −2.26 | −656 / −1080 (−2.4) | 0.855 | **KILL** |

Notes on the table:
- K 0.03 gives the same picture.
- Worst-day Δ is about −85k for all three configs.
- On the re-clear, cp − DA has median and p90 both 0 on the 13,248 curve hours.

Reading the results:
- **Evening.** The placebo shows that z does carry evening information.
  - The increment is still ≈ 0. At 60 MW the clip against an often-capped book eats it, and in R3 it stays below t 1.6.
  - rhatu has already priced it in since about 2027-09. Over the newest 60 days, which include that evening shift, the
    gain is +0.3..+0.8k at t ≤ 1.1.
  - It fails Tier B (zc < 2) and Tier A (R2 and ex5 negative).
- **Per-provider weighting.** It loses money in both eras. The walk-forward weights shift toward the noisier providers
  0 and 2. That adds exposure without adding information.

## Verdict
Nothing is worth adding. No rollback line is needed.

Not tested:
- A thermal available jump: it is not gate-known.
- A jump in the D−1 23:00 vs D 00:00 DA price itself: D's DA is not known at gate. The DA-view *forecast* version was tested.
- An exact re-clear with our own limit ladder stripped: I added a market order on top of the released curve and kept our
  fills fixed.
