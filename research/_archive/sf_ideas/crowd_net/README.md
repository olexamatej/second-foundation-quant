# crowd_net — Ŝ correction for the total crowd net position (2026-11-29, ~00:15 UTC)

Hypothesis: the realised spread responds to the total net flow of all other teams. They trade the same fundamental
signal as we do, so the expected spread is Ŝ + K_c·F̂, where F̂ is the expected crowd net (MW, + = buy) and
K_c = −0.0205 €/MWh per MW (`research/live_impact/RESULTS.md`, K_real phase60, day FE).

## Crowd-net forecast (built before the pre-registration, forecast quality only, no PnL looked at)
Data: live Ŝ per hour inverted from our live limits (`research/sf60_diag/rollback/out/live/daily_hours.csv`) joined with
others' net flow per hour (`research/live_impact/out/hours.csv`, `others` = decoded team limit orders + 1200-cap buys,
our own fill excluded). 60 MW days with both: 35 (2025-07-31..09-03).

| | 20 MW (123 d) | 60 MW (35 d) |
|---|---|---|
| share of hours where others are on Ŝ's side | 0.77 | 0.82 |
| mean others·sign(Ŝ), MW/h | 136 | 355 (2.6× the 20 MW value) |
| corr(others, Ŝ) | 0.68 | 0.78 (within day 0.65) |
| OLS slope realised spread on Ŝ | 0.49 | 0.30 |

Fit on the first 17 60 MW days (07-31..08-16): **F̂₆₀ = 19.03·Ŝ + 109.1** MW. Validation on the 18 later days
(08-17..09-03): corr 0.77, OOS R² 0.58. Gate-legal: only Ŝ (known at the gate) and frozen coefficients from days ≥ 2
days before every validation day.

## Pre-registered correction (exactly one)
**C:** Ŝ_C = Ŝ + K_c·m·F̂₆₀(Ŝ), with K_c = −0.0205, a = 19.03, b = 109.1 frozen, m = cap/60
(m = 1 at 60 MW → Ŝ_C = 0.610·Ŝ − 2.24; m = 3 at 180 MW → Ŝ_C = −0.170·Ŝ − 6.71, i.e. contrarian).
Same book as live (`v2rs.ladder`, k_real 0.0195, OFF 20); only Ŝ changes.

## Evaluation (pre-registered)
Engine: `research/shadow_eval/evaluate.py` via the same tap as `research/sf60_diag/rollback/live.py`, A = live control.
Re-clear on the live curves, K_realised ∈ {0.0087, 0.0195, 0.028}.
- **Actual 60 MW days (key evidence, m = 1)**: paired Δ(C − A) €/day, all 35 days, validation 18 days, drop-top-5.
- **180 MW projection (p180, 10 orders, m = 3 in the correction)** in three worlds for the crowd at 180 MW:
  crowd ×3 / ×2 / ×1 (does not scale). World ×w adds K_c·(w − 1)·others_h to the realised price of every hour
  for both A and C (the recorded spread already contains the 60 MW crowd). ×2/×3 **build in the hypothesis**;
  ×1 is the downside. Projection uses all live days with a 60 MW crowd (the 35 days).

## Gate adaptation (stated up front)
The zero-team history (2023-07..2024-12) has no crowd, so C reduces to a pure shrink + shift there. It cannot
validate the hypothesis and is not run; earlier work shows size/Ŝ cuts lose on history (`sf60_diag/rollback` R,
`crowd180` "no crowd" row). The history sign check is replaced by the 60 MW live days, where the crowd is in the data.

## Decision rule (result → action)
- **SHIP (behind a flag, off by default)** iff all of: actual 60 MW all-35 Δ t ≥ 2.5 at all three K; validation-18 Δ > 0
  at all K; drop-top-5 > 0 at all K; p180 ×2 and ×3 Δ > 0 at all K. Report months and the ×1 downside.
- **HOLD** if actual 60 MW Δ > 0 at all K and validation > 0, but t < 2.5 or a p180 world fails.
- **KILL** otherwise.

## Results (run 2026-11-29 ~00:00 UTC; `out/summary.md`)
Reproduction of the live A book on the 40 60 MW days: side 1.000, DA put-back max |Δ| 0.0000, fill max |Δ| 0.0008 MW.
(Ignore the "B/D SWITCH-candidate" lines the engine prints: B and D are not in this candidate set, empty checks pass.)

Paired Δ(C − A), €/day (t), K_realised 0.0087 / 0.0195 / 0.028 (K moves Δ by < 2 % in the actual cells):
| sample | setting / crowd world | A €/d | Δ(C − A) | t | drop-top-5 | days + | months +/− |
|---|---|---|---|---|---|---|---|
| all-35 (pre-reg) | actual 60 MW | 3,430 | **−1,115 / −1,117 / −1,120** | −0.53 | −4,103..−4,107 | 20/35 | 2/1 |
| validation-18 | actual 60 MW | −6,064 | +1,941 / +1,933 / +1,926 | 0.86 | −2,207..−2,224 | 12/18 | 2/0 |
| all-35 | p180, crowd ×3 | −41.8k..−47.7k | +40.6k / +38.3k / +36.5k | 1.07..1.19 | −14.1k..−18.5k | 19–21/35 | 3/0 |
| all-35 | p180, crowd ×2 | −16.6k..−22.5k | −4.3k / −6.6k / −8.4k | −0.12..−0.24 | −55.9k..−60.3k | 17/35 | 2/1 |
| all-35 | p180, crowd ×1 (downside) | 8.6k / 5.3k / 2.7k | **−49.2k / −51.4k / −53.2k** | −1.37..−1.48 | −97.8k..−102.2k | 16/35 | 2/1 |
| validation-18 | p180 ×3 / ×2 / ×1 | | +97k / +58k / +18k | 2.39 / 1.47 / 0.47 | +6.8k / −24.8k / −57.7k | | 2/0 |
| all 40 (incl. 09-04..08) | actual 60 MW | 3,167 | −1,019 | −0.55 | −3,566 | 21/40 | 2/1 |

## Verdict by the pre-registered rule: **KILL**
- The key evidence fails: on the actual 60 MW days C loses −1.1k €/day (t −0.53) and drop-top-5 is −4.1k at every K.
  The validation half is positive (+1.9k, t 0.86) only because A itself lost −6.1k/day there: any Ŝ shrink cuts the
  loss on wrong-sign days (same pattern as rollback B/N), and gives it back on good days.
- The forecast is real: the crowd is on our side in 82 % of 60 MW hours (355 MW/h on average, 2.6× the 20 MW value),
  and F̂ = 19·Ŝ + 109 has OOS corr 0.77. But the realised spread still follows Ŝ with slope +0.30 at 60 MW
  (crowd effect already inside), so a further shrink to 0.61·Ŝ is not paid for.
- At 180 MW the correction with m = 3 is contrarian (Ŝ_C = −0.17·Ŝ − 6.7). It wins only in the world where the crowd
  fully triples (+36..+41k/day, t ≈ 1.1, drop-top-5 still negative). At ×2 it already loses (−4..−8k/day), and if the crowd
  does not scale it loses −49..−53k/day. The payoff is asymmetric against us; the ×3 world is the hypothesis itself, not evidence.
- Gate status: live t ≥ 2.5 not met in any cell; history is not applicable (no crowd, see Gate adaptation); drop-top-5 negative.
- Re-open trigger: after ≥ 3 settled 180 MW days, measure others·sign(Ŝ) per hour with `research/live_impact` (decode +
  hours.csv). If it is ≥ 3× the 60 MW 355 MW/h **and** the realised-spread slope on Ŝ at 180 MW turns ≤ 0, re-run this
  file with m fitted from those days (not assumed).

## Reproduce
```
SF_SNAP=/tmp/sfx/rollback .venv/bin/python -I research/sf_ideas/crowd_net/live.py   # needs the rollback snapshot (research/sf60_diag/rollback/run.sh)
.venv/bin/python -I research/sf_ideas/crowd_net/live.py --summary-only
```
Inputs: `research/live_impact/out/hours.csv` (others flow), live curves in `data/orders_decode/curves`,
`research/scripts/live_impact/cache`, `research/live_impact/cache`. `out/live/` is not committed.
