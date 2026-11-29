# sf_refit26 result (final, 2026-11-29; PREREG.md + amendment 1, no re-tuning)

**Verdict: KILL, all 4 arms.** No arm passes Tier A or B at either book, so none needs a deploy write-up. A
refit on the 2025-01..2026-08 live rows does not beat the frozen 2023–24 model. This holds for the full refits
(w1, w2), the wind-provider residual (wind) and the provider-weight refit on physical actuals (prov). Nothing
for bot/.

## Parity (out_parity.txt)
- The bot's own `strategy_v2r.predict` was run on rebuilt gate briefs for a random sample of 40 days in 2026
  (960 h), against runs/live/v2rb_shat.jsonl. Result: corr 0.999993, max|Δ| 0.55 €/MWh.
- The walk's weighted-ridge replica (weights 1, archive only) reproduces the frozen bot fit to max|Δcoef|
  1e-12. The `frozen` arm equals the cached frozen features exactly on all 585 days.
- The cached frozen features match the log exactly (< 1e-6) on most logged days. The exceptions are level
  offsets from live-input differences: 2025-11-09..13 (≤ 4.1) and 2026-04-15 / 06-29 (about 20, one day each).
  All arms and the control use the same rebuilt inputs, so the Δ comparisons are unaffected.

## Data
- 585 scored days, 2025-01-10..2026-08-17, all re-cleared on DA curves; the proxy fallback was never needed.
- 38 second-writer days are re-cleared with the krejzac net as a price-insensitive order.
- Control = the frozen book, rebuilt: 3711k at 60 MW and 4576k at 180 MW β.

## Arms vs frozen, Δ re-clear (out_score.txt)
Windows: 25H1 2025-01-10..06-30, 25H2, 26H1 2026-01..05, NEW 2026-06-01..08-17. z = Σt/2.

**60 MW (rs.ladder)**

| arm | all | ex5 | 25H1 | 25H2 | 26H1 | NEW | z | A/B |
|---|---|---|---|---|---|---|---|---|
| w1 | −75k t−0.25 | −347k | −113k t−1.25 | +224k t+1.39 | −198k t−0.92 | +12k t+0.12 | −0.33 | no |
| w2 | −53k t−0.12 | −422k | −175k t−1.26 | +467k t+1.89 | −355k t−1.27 | +9k t+0.06 | −0.29 | no |
| wind | +10k t+0.04 | −207k | +80k t+0.84 | +5k t+0.03 | −40k t−0.23 | −35k t−0.47 | 0.08 | no |
| prov | −591k t−0.81 | −1217k | −584k t−1.74 | +578k t+1.21 | −590k t−1.50 | +5k t+0.02 | −1.01 | no |

**180 MW, β 0.10 (bot/strategy.beta_ladder)**

| arm | all | ex5 | 25H1 | 25H2 | 26H1 | NEW | z | A/B |
|---|---|---|---|---|---|---|---|---|
| w1 | −298k t−1.18 | −497k | −116k t−1.36 | +166k t+1.31 | −249k t−1.51 | −100k t−0.88 | −1.22 | no |
| w2 | −423k t−1.19 | −697k | −183k t−1.36 | +267k t+1.43 | −372k t−1.65 | −135k t−0.92 | −1.25 | no |
| wind | +432k t+1.89 | +181k | +202k t+2.16 | +56k t+0.53 | +219k t+1.31 | −44k t−0.70 | 1.65 | no |
| prov | −1199k t−1.59 | −1747k | −547k t−1.55 | +480k t+1.13 | −795k t−1.84 | −337k t−1.26 | −1.76 | no |

Wind-day split (krejzac `dominant_driver`, diagnosis only):

| arm | book | wind days | other days |
|---|---|---|---|
| wind | 60 MW | +144k | −134k |
| wind | 180 MW | +388k | +44k |
| prov | 60 MW | +311k | −902k |
| prov | 180 MW | −119k | −1079k |

Results excluding the 38 second-writer days do not change any sign.

## Reading
- **Full refits (w1, w2).** Live rows help in 25H2 and hurt in 25H1 and 26H1. The net is ≤ 0 at both books.
  This matches the STATE.md dead end on naive online refits.
- **prov (R4′, the steer's provider-weight arm).** It is clearly harmful.
  - The per-tech OLS on (actual − DA view) is dominated by its intercept, the DA-view bias.
  - Through c, the intercept moves Ŝ by monthly means of −13..+13 €/MWh (sd about 17, against a mean |Ŝ| of 15).
  - The market already prices the DA-view bias: the crowd sees the same forecasts. So de-biasing the physical
    forecast does not de-bias the spread.
  - The +931 MW wind bias in STATE.md is real physically, but it is not a spread edge.
- **wind (R3) is the only arm with a positive sign.**
  - At 180 MW it gets t 1.89 and ex5 +181k, but z is 1.65 < 2 and NEW is −44k. It fails Tier B.
  - At 60 MW it is flat (t 0.04). The arm must pass at both books.
  - Per the no-recent-window rule, nothing is concluded from NEW alone. The rule set is simply not met.
  - If it is revisited, it needs a new pre-registration (for example, 180 MW only), not a re-read of this run.

## Reproduce
```
OMP_NUM_THREADS=1 .venv/bin/python research/sf_refit26/walk.py rows          # live rows (cached gate briefs)
OMP_NUM_THREADS=1 .venv/bin/python research/sf_refit26/walk.py frozen w1 w2 wind prov   # ~3.5 min per full-refit arm
.venv/bin/python research/sf_refit26/score.py > research/sf_refit26/out_score.txt
.venv/bin/python research/sf_refit26/parity.py > research/sf_refit26/out_parity.txt
```
cf.py and load.py are vendored verbatim from a3689ec (research/_archive, deleted in 6d5dfea). The w1/w2 arm
files come from the earlier single-threaded run in /tmp/sfrefit26_fast: same code, and its frozen and wind
outputs are identical to this run's, bit for bit. Both books run without the live Saturday weak-buy context
(`ladder_delivery` unset), the same for the arms and the control.
