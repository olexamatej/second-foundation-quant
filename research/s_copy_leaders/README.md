# s_copy_leaders — copy-trading rivals, rank game, "hurt EQF" (research only, nothing live changed)
Pre-registration: `PREREG.md`. Scripts: `legs.py` (inferred books + proxy), `reclear.py` (curve re-clear, S27), `rank_hurt.py` (placebo, rank game, hurt arithmetic).
Data: team day PnL = `data/lead180_runaway/teams_day.parquet` (2026-11-23..2027-09-18) + `/tmp/sfk/cmp/daily_teams.csv` (2028-01-15..04-25); hourly = `/tmp/sfk/full_r3.csv` + `/tmp/sfk/cmp/r3new.csv`. No game API, no /teams.
Book inference sanity (on our own team vs our actual trailing block net): corr 0.82 midday, 0.53 evening, 0.35 to −0.22 for the other blocks; MAE 31 MW. Inferred rival books are therefore rough outside midday.

## (1) Copy leg f=0.25·q̂ (increment over live net)
| cfg | R3a winter 26/27 proxy | S27 proxy | **S27 re-clear k0.02** | 2028-02..04-25 proxy | new60 | z(3 eras) | verdict |
|---|---|---|---|---|---|---|---|
| CP_EQF | −1309 t−1.23 | −159 t−0.18 | −286 t−0.33 | −2203 t−2.86 | −3078 | −2.47 | KILL |
| CP_G2 | −1456 t−1.12 | +179 t+0.59 | +204 t+0.67 (ex5 −130) | +1878 t+1.20 (ex5 +105) | +2495 | +0.39 | KILL (placebo share ≥ real 0.14) |
| CP_TOP3 | −1034 t−1.30 | +145 t+0.37 | +102 t+0.26 | +40 t+0.06 | +130 | −0.50 | KILL |
K 0.03 / k 0.028 give the same values within ±100 €/d. Copying EQF loses, which is consistent with corr 0.23 and EQF being strong where we are weak: its trailing book does not persist into D.

## (2) Rank game: P(us ahead of EQF after 150 days, start tied); 5-day block bootstrap of daily (us+inc − EQF)
| sample | cfg | mean gap k/d | sd k/d | corr | P(ahead) | 5–95 % gap M |
|---|---|---|---|---|---|---|
| 2028-01-15..04-25 | as is | +2.3 | 109 | 0.23 | **0.535** | −2.36..+2.68 |
| | copy EQF 0.25 / 0.5 / 1.0 | +0.4 / −1.5 / −5.6 | 107 / 104 / 100 | | 0.46 / 0.38 / 0.23 | |
| | midday cap 90 MW | +2.3 | 93 | 0.19 | 0.513 | −2.10..+2.18 |
| S27 Apr–Sep (EQF runaway era) | as is | −7.4 | 72 | 0.38 | 0.106 | −3.04..+0.41 |
| | copy EQF 0.25 / 0.5 / 1.0 | | | | 0.083 / 0.063 / 0.025 | |
| | midday cap 90 | −7.7 | 71 | | 0.098 | |
150-day gap sd is about 1.5M (2028 regime). Copying reduces variance only slightly (corr 0.23 → 0.29 at f=1) and costs mean. The midday cap cuts sd by 15 % at about zero mean cost. With a mean edge near 0, P stays ≈0.5 either way. **Keep the book as is.** The race is a coin flip decided by our mean edge, not by variance shaping. If EQF repeats its summer-2027 solar block, P(ahead) ≈ 0.1 and no blend fixes that.

## (3) Hurt EQF: add x MW in the direction of EQF's inferred block sign so our impact moves DA against them (2028-02..04-25, k€/d)
| K | x MW | our impact term | our spread term | our total | EQF change | net gap change |
|---|---|---|---|---|---|---|
| 0.0195 | 30 / 60 / 90 | +0.05 / −0.54 / −1.69 | −1.5 / −3.3 / −5.2 | −1.5 / −3.8 / −6.9 | −0.5 / −1.0 / −1.4 | **−1.0 / −2.9 / −5.4** |
| 0.03 | 30 / 60 / 90 | +0.08 / −0.82 / −2.59 | −1.5 / −3.3 / −5.2 | −1.5 / −4.1 / −7.8 | −0.7 / −1.5 / −2.2 | **−0.7 / −2.7 / −5.6** |
EQF's inferred |q| averages only 42 MW, so our 1 MW of impact costs them K·42 €/h. Our side carries the copy position's spread loss on top of the impact on our own fills. Every row widens the gap in EQF's favour: a bad trade, as expected.
