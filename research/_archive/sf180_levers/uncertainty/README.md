# sf180_levers/uncertainty: can an ex-ante score flag the days when Ŝ is unreliable?

Question: before the gate, can we tell which days Ŝ (live v2rs book) will have the wrong sign, and halve size there?
Size cuts that apply to every day (R, N in `sf60_diag/rollback`) and drift/lag-1 overlays are already KILLED. This is a
*conditional* size cut keyed to a regime score.

## Which score, and why only one
Candidates from the brief: forecast-source disagreement, day-over-day forecast revisions, renewable share, |Ŝ|, and
the recent realised error of Ŝ. Only the last can be computed the same way on the 550-day history and on live. The
history record (`runs/research/sizing/rec_*.parquet`) holds just `s_hat, d_hat, shift`, with no per-source forecasts,
and we have no time to rebuild 550 days of brief features. |Ŝ|-keyed size cuts are already the `thr`/`s0_` sizers and
were rejected. So the **one** pre-registered score is the recent own error.

## Pre-registered (written 2026-11-28, before any result was looked at)
- **Score** `U_D` = |s|-weighted wrong-side share of Ŝ over all hours of days D−7..D−2 (6 days):
  `U_D = Σ |s_h|·1[sign Ŝ_h ≠ sign s_h] / Σ |s_h|`, with s = realised − DA, over the hours where Ŝ ≠ 0.
  D−2 is the last fully settled day at the D−1 12:00 UTC gate. Fewer than 4 days with data in the window → no cut.
  History uses the archive's zero-team realised − DA and the recorded Ŝ. Live uses the `pnl.jsonl` realised − DA, and
  the side of the live order as sign Ŝ.
- **Rule** `U`: for day D, `cap *= 0.5` in every hour if `U_D > q`, else unchanged (live v2rs book, A).
  `q` = 80th percentile of `U_D` over the 2023-07..2023-12 days. It is fixed from that half only and printed.
- **Evaluation**: `research/sizing/evaluate.py` engine with the rollback A sizer (v2rs0.0195_20_0.5), 180 MW/10,
  K realised 0.0087 / 0.02 / 0.028. The rule's day PnL = A on unflagged days and H (= A with cap × 0.5) on flagged days.
  Live: `research/shadow_eval` re-clear (rollback `live.py` hooks), p180 projection and actual caps, K 0.0087 / 0.0195 / 0.028.
- **SHIP** only if all of these hold: full history (550 d) Δ > 0 at all 3 K with t ≥ 2.5; the validation half (2024) Δ > 0 at all K;
  drop-top-5 > 0 at all K; live p180 Δ ≥ 0 at all K. Report months +/−. **Anything else is KILL.**

## Results (run 2026-11-28, `uncertainty.py hist` then `live`; csv in `out/`)
`q` = **0.4673** (P80 of U on 2023-07..12). Flagged: 36 of 184 days in 2023 H2, 95 of 366 in 2024, 60 of 158 live days.
The live realised price includes our own impact, so U runs higher live (38 % of days flagged vs 24 % on history).
Of the 6 trend days, 07-31, 08-16, 08-24 and 08-26 were flagged. 08-10 and 08-19 were not.
A reproduces rollback A: 39.1k / 33.5k / 29.4k €/d.

**Paired Δ(rule − A), €/day (t).** History is at 180 MW/10 with K 0.0087 / 0.02 / 0.028. Live is at K 0.0087 / 0.0195 / 0.028.
| window | K 0.0087 | K 0.02 (live 0.0195) | K 0.028 | drop-top-5 | months +/− |
|---|---|---|---|---|---|
| history all 550 d | −3,435 (−4.45) | −2,545 (−3.42) | −1,915 (−2.63) | −4,007 / −3,144 / −2,533 | 2/15, 3/14, 4/13 |
| history 2023 H2 (calibration) | −1,992 (−2.05) | −1,310 (−1.40) | −828 (−0.90) | all < 0 | 1/4 |
| history 2024 (validation) | −4,161 (−3.96) | −3,166 (−3.12) | −2,461 (−2.48) | all < 0 | 1/11 .. 3/9 |
| history, flagged days only (131) | −14,423 (−4.72) | −10,685 (−3.53) | −8,039 (−2.67) | | |
| live p180 (158 d) | +566 (0.22) | +1,804 (0.69) | +2,778 (1.06) | −2,570 / −1,376 / −436 | 2/4, 3/3, 4/2 |
| live p60 | −340 (−0.35) | −217 (−0.23) | −121 (−0.13) | all < 0 | 1/5 |
| live actual 60 MW (35 d) | −373 (−0.14) | −280 (−0.10) | −208 (−0.08) | all < 0 | 1/2 |

Diagnostic: Spearman(U_D, A PnL on day D) = **−0.03** (n 545). Over the past week, the own error has no forecasting
power for the next day's PnL. The flagged days still earn A +32.7k €/day at K 0.0087, so halving size there costs about 14k €/day.

## Verdict: **KILL** (by the pre-registered rule)
The history Δ is negative at every K (t −2.6 to −4.5), and in both halves. Drop-top-5 is negative and the months are
2–4 positive vs 13–15 negative. Live p180 is mildly positive (t ≤ 1.06), but drop-top-5 is negative there, and it is
negative at p60 and on the actual 60 MW days. Wrong-sign streaks in Ŝ do not persist from D−7..D−2 to day D in a way
that pays for the size cut. This is the same result as R/N: cutting size costs more on good days than it saves on bad
ones. No diff, no change to bot/.

Not tested, because no history features exist for them: brief source disagreement and day-over-day forecast revisions.
They need a 550-day rebuild of the brief features and cannot be done before 04:00 CET.
