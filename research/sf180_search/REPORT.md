# sf180_search — results (2026-11-29, ~01:00 UTC)

> **UPDATE 2026-11-29 00:40 UTC, points 1–2 rewritten 00:50 UTC (thread sf60 lead) — read this before acting on
> the hour verdict below.**
>
> 1. **What is live.** Since 00:48 UTC the live book does not trade delivery hours 00–05 UTC, at any cap
>    (`NIGHT_OFF_UTC` in `bot/strategy.py`, label `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`, 180 orders per
>    round instead of 240). It is a plain drop: `NIGHT_MIN_ABS_SHAT` (the |Ŝ| ≥ 20 rule) does not exist any more,
>    and `qmax60.diff` does not apply to the current file. Between 00:21 and 00:48 UTC the book was full (`6603dbe`).
>    Rollback: `NIGHT_OFF_UTC = frozenset()`.
> 2. **Lead's decision, after the numbers in point 3: switch the night off.** It replaces the 00:35 UTC instruction
>    ("do not switch 00–05 off at 03:00"), which was given before those numbers existed. The drop stays on through
>    the 180 MW phase. The size cap (point 5) is still open and is not part of this change.
> 3. **Re-check on complete data** (`night_recheck.py` → `out_night_recheck.txt`; 187 full 60 MW days, 07-31..02-10;
>    the table had holes for 01-06..01-10 and 01-17..02-02, fixed in `crowd_table.refresh`). Δ = full book − 00–05 off,
>    EUR/day: 60 MW −2.0..−2.1k (t −2.2..−2.4); before 12-15 −2.5..−2.6k (t −2.8), from 12-15 −0.7..−0.9k
>    (t −0.4, n 56). 180 MW ×1: −6.3..−8.5k (t −2.5..−3.3); ×1.68: −11.8..−14.1k; ×2.36: −17.4..−19.7k.
>    Night-block proxy PnL by month (60 MW, k EUR): Aug −105, Sep −65, Oct −112, Nov −48, **Dec +61**, Jan +5,
>    Feb 1–10 −121. So the winter did not refute the hour verdict: December was the one good month. The static
>    filter was live 12-15..01-08 and gave up +28k of proxy night PnL in that window (+67k by 12-27, then most of
>    it went back). After the revert the night block's actual PnL is −71k (01-09..02-10, n 34).
> 4. **Evidence against a night cut is unchanged:** the 550-day history has it at t −4.1 (`research/sf60_h6`, no
>    crowd in history), and at 20 MW the block earned money (sign hit 0.56). It fails Tier A and Tier B (opposite
>    signs on history and live).
> 5. **Size cap with the full 24 h book** (bottom of `out_night_recheck.txt`): a full-size 180 MW book has a proxy
>    mean of +0.7k / −4.1k / −8.0k per day at K .0087 / .0195 / .028 even if the crowd does not scale (×1), and
>    −20..−29k at ×1.68. Qmax 60 vs Qmax 180: +0.7k / +5.4k / +9.1k at ×1 (t 0.1 / 1.0 / 1.7), +14.7..+23.0k at
>    ×1.68 (t 2.8–4.3). Section 3 below was computed with 00–05 off; these are the same comparisons without it.

Pre-registration and method: `README.md`. Scripts: `search.py` (hour windows, greedy, adaptive, crowd cap),
`qmax.py` (size-cap grid, walk-forward), `calib.py` (does the crowd projection hold on 20 → 60 MW?), `regret.py`
(cap × crowd world, regret), `night20.py` (against the night rule that is live now, |Ŝ| ≥ 20 in 00–05).
Outputs: `out*.txt`. Data: 138 full 60 MW days, 2025-07-31..12-21 (`crowd_table.pkl`). Train half A ends 10-07,
test half B runs 10-08..12-21. The PnL is the linear-K proxy from `night_block.py`. **Not** re-cleared with
`bot/impact.clear_with_order` (no time), and the own-K grid stands in for that. All numbers are EUR/day.

## 1. Hours: keep the 00–05 block off at 180 MW, add no other hours, don't halve
- At 60 MW, no window, greedy hour set or adaptive rule picked on A beats `off 00-05` on B. The best A picks
  were `greedy hours` (B −1.36k vs live, t −1.35) and `win 20-07` (B −1.10k, t −0.92). Adding 20–23 or 06–07 is
  over-fitted to the first half. In B, hours 06–07 and 20–21 earn money and 10–14 lose.
- Halving 00–05 (f 0.5) loses to dropping it: −1.46k on A, −0.45k on B, t −2.06 over all days at 60 MW. At 180 MW
  it loses in every crowd world (−3.0..−11.4k, t −2.3..−8).
- Full book vs `off 00-05` at 180 MW: −6.7..−8.9k at ×1 and −15..−25k at ×2/×3. Keep the drop.
- **The current live rule** (uncommitted `bot/strategy.py`: trade 00–05 if |Ŝ| ≥ 20) is ≈ equal to plain off at 60 MW
  (off +0.1k, t 0.2). At 180 MW, plain off beats it in every world: +0.6..+1.2k at ×1 (t 0.4–0.9) and +3..+8k at
  ×1.68..×3 (t 2.1–4.9). The rule's argument ("in those hours the crowd is already at its cap") fails at 180 MW,
  because the crowd is no longer at its cap. Set `NIGHT_MIN_ABS_SHAT = inf` at 03:00.

## 2. Does the crowd projection hold? (`calib.py`)
| | slope S~Ŝ | others per EUR Ŝ | others·sign(Ŝ) |
|---|---|---|---|
| 20 MW live (03-01..07-30) | 0.426 | 6.5 MW | 131 MW/h |
| 60 MW live (07-31..12-21) | **0.207** | 22.0 MW (**×3.36**) | 363 MW/h |
| 20 MW days projected ×3.36 | 0.110 | | |
- From 20 to 60 MW the crowd scaled ×3.36, which is about the size of the cap step. The linear model predicts the
  slope falls to 0.11. It actually fell to 0.21, so the realised damage was about 0.68 of the linear prediction.
- Calibrated worlds for 180 MW: crowd ×2 → effective ×1.68, ×3 → effective ×2.36. Even the calibrated ×1.68
  world turns the realised-spread slope on Ŝ to about 0. Every Ŝ-following book loses money there at any size.

## 3. Size cap at 180 MW (book = 00–05 off, cap Qmax; `regret.py`)
Mean over all 138 days. The first row in each cell is Δ vs Qmax 180 with paired t; the second is the book mean.

| Qmax | crowd ×1 (downside) K .0087 / .0195 / .028 | ×1.68 (calibrated ×2) | ×2.36 (calibrated ×3) | ×3 (linear) |
|---|---|---|---|---|
| 180 (live) | 8.9k / 5.3k / 2.4k | −6.9 / −10.5 / −13.3k | −22.6 / −26.2 / −29.1k | −37..−44k |
| 120 | −2.1 / +0.0 / +1.7k (t −0.8..0.7) | +2.9..+6.8k (t 1.1–2.6) | +8..+12k (t 3.1–4.6) | +13..+17k |
| **90** | **−3.3 / −0.4 / +1.9k** (t −0.8..0.5) | **+4.4..+9.6k** (t 1.1–2.4) | **+12..+17k** (t 3.0–4.4) | +19..+25k |
| **60** | **−4.8 / −1.3 / +1.4k** (t −0.9..0.3) | **+5.6..+11.8k** (t 1.0–2.2) | **+16..+22k** (t 3.0–4.1) | +26..+32k |
| 45 | −5.7 / −2.0 / +0.8k | +6.0..+12.5k | +18..+24k | +29..+35k |

- Walk-forward (pick on A, report on B): at ×1, A picks Qmax 180 (or 150 at K .028, B +2.0k, t 1.17). At ×2/×3, A
  picks the smallest grid value (30), with B +17..+43k (t 1.8–4.4). The pick depends entirely on the world.
- Minimax regret over ×1 / ×1.68 / ×2.36: Qmax 60 at K .0087 (worst regret 4.8k), and 45 at K .0195 / .028
  (2.2k / 1.8k). With Qmax 60 the worst-case regret is ≤ 4.8k at every K. Qmax 180 has a worst-case regret of 19–26k.
- The crowd-forecast cap (`crowdcap q0.85 c0.5`, F̂ = 23.9·Ŝ + 12) behaves like a soft size cap and is dominated by
  Qmax (×1: −1.8..−3.1k, t −0.9..−1.6).
- Downside (crowd does not scale): Qmax 60 costs up to −4.8k/day at K 0.0087 on the live proxy. On the zero-crowd
  history it costs more. `research/own_impact/REPORT.md` has cap 120 at −7..−11k (t −5..−9) and cap 150 at −3..−5k.
  History has no crowd, so it is the "×0" world, more pessimistic than ×1.

## Ranked candidates (Δ vs the live book at 180 MW = cap 180 with the night20 rule, `night20.py`)
| # | candidate | ×1 Δ (t), K .0087/.0195/.028 | ×1.68 | ×2.36 | gate |
|---|---|---|---|---|---|
| 1 | **Qmax 60 + 00–05 off** (`NIGHT_MIN_ABS_SHAT = inf`) | −4.2k (−0.7) / −0.4k (−0.1) / +2.6k (0.5) | +8.6 / +12.4 / +15.4k (t 1.5 / 2.2 / 2.7) | +21 / +25 / +28k (t 3.7–5.0) | fails history; not testable at 60 MW |
| 2 | Qmax 90 + night20 (or + off) | −2.9k (−0.7) / +0.3k (0.1) / +2.9k (0.7) | +6.0 / +9.2 / +11.8k (t 1.5–2.9) | +15 / +18 / +21k (t 3.6–5.0) | same |
| 3 | 00–05 plain off, cap 180 | +0.6 / +0.9 / +1.2k (t 0.4–0.9) | +3.0..+3.7k (t 2.1–2.5) | +5.5..+6.1k (t 3.6–4.0) | safe, sign agrees in all worlds |

## Verdict
- **By the pre-registered rule: keep the hour rule (00–05 off) and HOLD the cap.** The cap cannot be tested on the
  actual 60 MW data (it is a no-op there). The history check (no crowd) is negative. The ×1 t is about 0.
- **Judgment call for the lead:** the only real evidence on what a cap step does to the crowd is the 20 → 60 MW step:
  the crowd tripled and the signal's slope halved. If the same happens at 180 MW, a full-size book is the worst
  option by 15–40k/day. Qmax 60 limits the downside to −4.8k/day if the crowd does not scale. Candidate 1 is
  the minimax-regret choice. It is a hedge on an unmeasured parameter, not a gated win.
- **Re-open trigger (whatever ships):** after the first 1–2 settled 180 MW days, refresh `crowd_table.py` and compute
  others·sign(Ŝ) and the slope of S on Ŝ. If others ≤ 1.3 × 363 MW/h and the slope is still > 0.15, lift Qmax to 180
  (`QMAX_MW = 0`). If others ≥ 2 × 363 MW/h, keep the cap or lower it to 45.

## Diff (not applied): `qmax60.diff`, against the current working tree of `bot/strategy.py` (which has the night20 rule)
The diff caps `max_buy/sell_mw_per_product` in the brief passed to v2rs. The ladder then sizes and prices for 60 MW
(v2, v2r and v2rd all read the cap from the brief). It is a no-op at the 60 MW cap. Candidate 1 also needs
`NIGHT_MIN_ABS_SHAT = float("inf")`, a one-line change that is not in the diff.
