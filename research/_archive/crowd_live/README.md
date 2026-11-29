# Crowd flow (hypothesis E) on fresh curves + gate-legal Ŝ correction vs live v2rs (2026-11-28, ~22:40 UTC)

**Verdict: KILL** for Ŝ_adj = Ŝ − slope·F̂(hour). No env flag diff is proposed and nothing is deployed.

Inputs:
- Fresh curves for 2025-01-01..05-11 (131 days), read from `research/scripts/live_impact/cache`. Another thread fetched them at 21:43 UTC; this work made no API calls.
- Live Ŝ, sides and spreads from `/tmp/sfx/snap`.

## Headline
- **There are no 60 MW rounds.** Every cached round has a 20 MW limit: `status.json` for round 135 (delivery 05-15) shows `max_buy/sell_mw_per_product = 20`,
  and pnl.jsonl is 20 MW on all 131 days. The curve steps of 60–170 MW are several teams stacked at the −500 floor, not larger orders.
  **Whether crowd flow scales with the round limit still can't be measured.**
- **The crowd has become a large, drifting net seller.** Others' net flow averages +46 MW/h in Jan, −2 in Feb, −61 in Mar, −185 in Apr and −49 in May (11 days).
  Gross volume rose too: limit buys went 80 → 193 MW/h and sells 91 → 296 MW/h. The hour *shape* is stable, with corr 0.85–0.91 to January except April at 0.43.
  The *level* is 67 % of the variance and does not persist, so the walk-forward F̂ (≤ D−2) has only corr +0.21 with the actual flow on the live days
  (mean F̂ −24 against actual −138).
- **Within a day, crowd flow does not move realised.** Regressing the fundamentals residual (realised − DA − history model) on others' flow, cluster-by-day, G = 131:
  pooled −0.0155 ± 0.0028, but **day-FE −0.0005 ± 0.0042, 90 % CI [−0.0075, +0.0064]. That rejects −0.0195.**
  The pooled slope comes from day-level co-movement, which is confounded. The same regression on our own 20 MW fill gives a pooled slope of −0.12 (6× the physics) and a day-FE slope of −0.02 ± 0.03.
- **The live correction fails the bar.** No variant reaches t ≥ 2 on the whole sample at 20/60/180 MW (W0), and every variant whose first 70 % is positive flips negative in the hold-out.
  Even the **oracle**, which uses the actual same-day flow and is not gate-legal, loses at 20 and 60 MW (t −1.66 / −1.58).
- **The crowd doesn't explain the evening flip.** Since 04-14 the crowd sells *less* in 17–23 UTC (−103 MW/h against −178 before). Under the hypothesis that
  lowers the evening spread by ≈ 1.5 €/MWh, but the live evening spread rose from −26.1 to +6.1. Evening Ŝ error is −6.5 before 04-14 and +12.6 after.
  Across days, evening flow correlates −0.41 with the evening Ŝ error in both periods. The implied slope is ~−0.06..−0.08 per MW, 3–4× the physics, and the day level cannot be predicted at the gate.

## 1. Crowd flow (`flow.py` → `out/flow.md`, `out/hours.csv`)
- others_lim = filled team limit orders (teams.py rules) − our fill. Thermal artefacts are removed: steps > 20 MW priced > −89.85, for example 3.9k MW/day at 207.2 on 02-15.
- others = others_lim + the 1200-cap buy estimate.
- Own fills come from pnl.jsonl, so the curve days stop at 05-11.

| | others total | others limit-only |
|---|---|---|
| mean / sd per hour | −50.5 / 160.8 MW | −105.3 / 128.9 MW |
| profile (all days) | +55..+59 at 06–07, −63..−68 at 11–14, +8 at 17, −80..−126 at 20–23 | −32..−36 at 06–07, −135..−161 overnight / late |
| hour-profile corr, 1st vs 2nd half / odd vs even days | +0.88 / +0.97 | +0.87 / +0.96 |
| share of variance: hour mean / day level | 0.09 / 0.67 | 0.07 / 0.69 |
| F̂ = expanding hour mean ≤ D−2: corr, OOS R² vs level-only | +0.46, +0.08 | +0.54, +0.06 |

The month-by-hour tables are in `out/flow.md`. In April the crowd sold ~200 MW in almost every hour, including the morning hours where it used to buy.

Residual slope on flow (per MW, cluster-by-day SE):

| sample | others pooled | others day-FE | others_lim day-FE |
|---|---|---|---|
| all 131 d | −0.0155 ± 0.0028 | −0.0005 ± 0.0042 | +0.0068 ± 0.0055 |
| Jan–Feb (59 d) | −0.0071 ± 0.0055 | +0.0024 ± 0.0055 | +0.0099 ± 0.0067 |
| Mar–May (72 d) | −0.0148 ± 0.0036 | −0.0022 ± 0.0058 | +0.0053 ± 0.0074 |
| since 04-14 (28 d) | −0.0114 ± 0.0065 | −0.0007 ± 0.0108 | +0.0067 ± 0.0136 |

## 2. Correction
F̂(hour) = `bot/_v3_crowd.flow_profile` (a shrunk hour mean per MW of limit), walk-forward over cached days ≤ D−2. Ŝ_adj = Ŝ − slope·m·F̂.

## 3. Evaluation vs the live baseline (`eval.py` → `out/eval.md`, `out/eval*.csv`)
- **Baseline:** live sides from pnl.jsonl with |Ŝ| from v2rb_shat.jsonl, on 58 days 03-15..05-11 (44 v2rs, 13 v2, 1 v2rb_no_dhat).
  e = side·|Ŝ|, q = min(L, |e|/2K), pnl = q·(sign e·spread − K·q), K = 0.028, full fill.
  This is a model replay: there is no limit ladder and no re-clearing, so it doesn't reproduce the recorded PnL.
- **Worlds:**
  - W0: spreads as recorded, m = 1.
  - W1: the crowd scales with L (m = L/20), so spread − slope·F̂·(m−1). This *builds in the hypothesis* and is not evidence.
- **Variants, pre-registered: 4.**
  - A: slope 0.0195 on total flow.
  - B: 0.0195 on limit-only flow.
  - C: the Jan–Feb pooled slope 0.0071 on total flow (data before every evaluated day).
  - D: like A, but F̂ from the trailing 14 days only.
  - Each ran at 20/60/180 MW in W0 and at 60/180 MW in W1, plus a v2rs-only subset and an oracle diagnostic.
  - An earlier run of A/B/C with a frozen Jan–Feb profile (before the fresh curves arrived) also failed: best t 1.78, hold-out negative.
- **Hold-out:** the last 30 % of days (17 days from 04-25).

| variant | L | Δ €/d | t | % days > 0 | first 70 % t | hold-out Δ €/d (t) | evening since 04-14 Δ €/d (t) | flips |
|---|---|---|---|---|---|---|---|---|
| A theory total | 20 | +175 | 1.62 | 41 | 2.09 | −115 (−0.94) | +138 (0.88) | 18 |
| A theory total | 60 | +298 | 1.03 | 47 | 2.11 | −376 (−0.52) | +96 (0.35) | 18 |
| A theory total | 180 | +955 | 1.35 | 53 | 1.53 | +734 (0.41) | +400 (0.59) | 18 |
| B theory lim-only | 20 | −203 | −0.94 | 29 | −0.76 | −191 (−0.58) | +164 (0.92) | 54 |
| B theory lim-only | 60 | −731 | −1.36 | 36 | −1.76 | −272 (−0.20) | +197 (0.49) | 54 |
| B theory lim-only | 180 | −1028 | −0.70 | 40 | −1.60 | +1330 (0.33) | +958 (0.85) | 54 |
| C Jan–Feb slope | 20 | +54 | 0.98 | 36 | 1.84 | −119 (−1.55) | +57 (0.67) | 8 |
| C Jan–Feb slope | 60 | +144 | 1.29 | 47 | 2.51 | −119 (−0.41) | +56 (0.57) | 8 |
| C Jan–Feb slope | 180 | +359 | 1.41 | 53 | 1.47 | +332 (0.52) | +176 (0.71) | 8 |
| D trailing 14 d | 20 | −491 | −1.35 | 34 | −1.28 | −210 (−0.42) | +154 (0.68) | 96 |
| D trailing 14 d | 60 | −1072 | −1.21 | 41 | −1.27 | −353 (−0.22) | +393 (0.61) | 96 |
| D trailing 14 d | 180 | −1137 | −0.51 | 45 | −1.05 | +2698 (0.65) | +1818 (1.09) | 96 |
| ORACLE actual F (not legal) | 20 / 60 / 180 | −674 / −1441 / +359 | −1.66 / −1.58 / 0.17 | 41 / 43 / 57 | | +468 / +1548 / +9504 | | 91 |

- **v2rs-only, W0:** A 0.93 / −0.16 / 0.70, B −0.08 / −0.64 / −0.21, C 0.30 / 0.19 / 0.80, D −1.01 / −1.10 / −0.34 (t at 20/60/180 MW).
- **W1 at 180 MW** shows t 2–4 (A +22.6k €/d). That gain comes from the spread shift that W1 itself assumes, while the within-day slope above rejects that assumption. It is not evidence.
- **Live Ŝ error on flow** ((spread − Ŝ) ~ flow, day-FE):
  - On walk-forward F̂: −0.12 ± 0.05 before 04-14, +0.01 ± 0.05 since. The early slope is a midday Ŝ bias that shares the crowd's hour shape.
  - On actual F: −0.021 ± 0.023, which is not separable from 0 or from −0.0195.

**SHIP bar:** t ≥ 2 out of sample with no hold-out sign flip. Every arm fails, so **KILL**. The crowd profile is also not a fix for the evening flip.

## Still needs data that doesn't exist yet
- **Rounds with a 60/180 MW limit.** Whether others' flow scales with the limit, and whether a 3× flow makes the within-day slope non-zero.
  The current SE of 0.004 already rejects −0.0195 at 20 MW limits with a −138 MW/h mean crowd flow.
- **The `cache_feeds` forecasts/notices** (filling in at write time) were not used. They could explain the day-level crowd co-movement, but that is a different hypothesis.

## Reproduce
```
.venv/bin/python research/crowd_live/flow.py /tmp/sfx/snap/pnl.jsonl   # ~11 s → out/hours.csv, out/flow.md
.venv/bin/python research/crowd_live/eval.py /tmp/sfx/snap             # → out/eval.md, out/eval*.csv
```
Read-only. No API calls, and no changes to bot/, runs/, deploy/, the VM or the cache files.
