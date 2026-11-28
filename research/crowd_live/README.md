# Crowd flow (hypothesis E) re-estimated + gate-legal Ŝ correction vs live v2rs (2026-11-28, ~22:20 UTC)

**Verdict: KILL** for the Ŝ_adj = Ŝ − slope·F̂(hour) correction. No env flag diff is proposed and nothing is deployed.
Revisit only if fresh 60/180 MW curves give the evidence listed in "Needs fresh curves" below.

- **The crowd's price impact is not identified.** On 43 cached days, the slope of the realised-price residual on others' flow is
  −0.0049 ± 0.0095 pooled and +0.0032 ± 0.0078 with day fixed effects (cluster-by-day SE). Both 90 % CIs include 0 and −0.0195.
- **The live replay fails the bar.** The best variant, A (theory slope on total flow), has t 0.71 at 20 MW, 1.29 at 60 MW and
  1.78 at 180 MW over all 58 days, which is below t 2. The **hold-out sign flips** at every size (−284 / −705 / −919 €/d).
  On v2rs-only days, t is 0.08 / −0.10 / 0.74.
- **The early-sample gain isn't a crowd effect.** Before 04-14 the live Ŝ error loads on the F̂ hour profile with slope
  −0.17 ± 0.06, nine times the physical −0.0195. It reflects a midday Ŝ bias that happens to share the shape of the crowd's
  buying. From 04-14 on the slope is +0.012 ± 0.079, so the effect is gone exactly when the hold-out starts.
- **The crowd does not explain the evening flip.** At the 20 MW crowd size the crowd sells 18–38 MW in 21–23 UTC.
  That moves Ŝ by only +0.4..0.7 €/MWh, and +1.1..2.2 €/MWh if the crowd is 3× bigger, against a typical evening |Ŝ| of ~19.
  The evening PnL delta is about zero in every run (best |t| 1.9, negative, at 180 MW v2rs).

## 1. Crowd net flow (`flow.py` → `out/flow.md`, `out/hours.csv`)
Inputs are curves_*.json for 2025-01-01..02-17 (48 days) and data_*.json up to 02-12 (43 days with the outlook needed for the 1200-cap
estimate and the residual). Own fills come from the snapshot pnl.jsonl. Thermal artefacts are removed: curve steps > 20 MW
priced > −89.85.
**Every cached round is a 20 MW round, and there are no 60 MW days anywhere.** The snapshot pnl.jsonl is also 20 MW on all 131 days.

| | others total (limit + cap est.) | others limit-only |
|---|---|---|
| mean / sd per hour | +31.5 / 91.6 MW | −20.1 / 74.6 MW |
| profile 06–08 UTC | +96..+116 | +23..+32 |
| profile 15–17 UTC | +66..+86 | +5..+16 |
| profile 20–23 UTC | −7..−47 | −47..−75 |
| corr of hour profile, 1st vs 2nd half of days | +0.90 | +0.95 |
| corr of hour profile, odd vs even days | +0.97 | +0.93 |
| share of variance: hour mean / day level | 0.27 / 0.43 | 0.17 / 0.49 |
| F̂ (expanding hour mean ≤ D−2): corr(F̂, F), OOS R² vs level-only | +0.47, +0.22 | +0.44, +0.15 |

- **The shape is stable but the level is not.** The second half of the limit-only profile sits ~60 MW lower in every hour. In February the crowd added
  limit sells, and weekly mean net flow swings from +65 MW (wk 4) to −21 MW (wk 6).
- **Gross volume keeps growing at a fixed 20 MW limit.** Mean team limit buys per hour went 26 → 156 MW, and sells 34 → 190 MW, from week 1 to week 8
  (3.4 → 9.8 buy orders per hour). That is more teams and more orders, not a bigger limit. **Whether flow scales with the round limit can't be tested
  from the cache.**
- Residual (realised − DA − history-fitted fundamentals model) regressed on flow, cluster-by-day SE, G = 43:

| regressor | pooled | day FE |
|---|---|---|
| others total | −0.0049 ± 0.0095 | +0.0032 ± 0.0078 |
| others limit-only | −0.0041 ± 0.0098 | +0.0127 ± 0.0102 |
| cap bucket est. | −0.0073 ± 0.0174 | −0.0094 ± 0.0145 |
| in-sample hour profile only | −0.0172 ± 0.0109 | — |

The within-day hourly variation in flow does not move the residual, and the day-FE estimate even has the wrong sign. The hour-profile regression
comes close to −0.0195, but it is identified only by 24 hour means. That makes it indistinguishable from an hourly bias of the fundamentals model.

## 2. Correction (gate-legal)
F̂(hour) = `bot/_v3_crowd.flow_profile` (a shrunk hour mean per MW of limit) over the cached days. Every evaluated day is ≥ 2025-03-15, so all
inputs are ≤ D−2. Because no curves exist after 02-17, **F̂ is frozen** at the Jan–Feb profile. Ŝ_adj = Ŝ − slope·m·F̂.

## 3. Evaluation vs the live baseline (`eval.py` → `out/eval.md`, `out/eval*.csv`)
- **Baseline:** live sides from pnl.jsonl with |Ŝ| from v2rb_shat.jsonl, on 58 days 03-15..05-11 (44 v2rs, 13 v2, 1 v2rb_no_dhat).
  e = side·|Ŝ|, q = min(L, |e|/2K), pnl = q·(sign e·spread − K·q), K = 0.028, full fill.
  This is a model replay: there are no curves to re-clear and no limit ladder, so it does not reproduce the recorded PnL.
- **Worlds:**
  - W0: the spreads as recorded, with m = 1.
  - W1: assumes the crowd scales with the limit (m = L/20) and shifts the spread by −slope·F̂·(m−1). W1 builds in the hypothesis, so it is **not evidence**.
- **Variants tried, pre-registered, none tuned on the live data: 3.**
  - A: slope 0.0195 on total flow.
  - B: slope 0.0195 on limit-only flow.
  - C: the measured pooled slope 0.0049 on total flow.
  - Each ran at 20/60/180 MW, plus W1 at 60/180 MW, plus a v2rs-only subset.
- **Hold-out:** the last 30 % of days (17 days from 04-25; 13 v2rs days from 04-29).

| variant | L | world | Δ €/d | t | % days > 0 | first 70 % t | hold-out Δ €/d (t) | side flips |
|---|---|---|---|---|---|---|---|---|
| A theory total | 20 | W0 | +124 | 0.71 | 36 | 2.97 | −284 (−0.52) | 19 |
| A theory total | 60 | W0 | +481 | 1.29 | 52 | 2.78 | −705 (−0.77) | 19 |
| A theory total | 180 | W0 | +1516 | 1.78 | 47 | 2.96 | −919 (−0.46) | 19 |
| A theory total | 180 | W1* | +21506 | 3.02 | 53 | 3.67 | +4223 (0.28) | 168 |
| B theory lim-only | 20 | W0 | +20 | 0.23 | 31 | 0.72 | −129 (−1.42) | 14 |
| B theory lim-only | 60 | W0 | −139 | −1.10 | 36 | −0.48 | −307 (−1.22) | 14 |
| B theory lim-only | 180 | W0 | −30 | −0.10 | 45 | −0.28 | +129 (0.20) | 14 |
| C measured total | 20 | W0 | +42 | 0.90 | 33 | 2.43 | −63 (−0.47) | 5 |
| C measured total | 60 | W0 | +153 | 1.62 | 50 | 2.92 | −157 (−0.75) | 5 |
| C measured total | 180 | W0 | +384 | 1.74 | 47 | 2.96 | −213 (−0.39) | 5 |

\*W1 assumes the effect it is testing. Its +21.5k €/d mostly comes from re-pricing spreads that the model itself shifted.

On v2rs-only days (W0), A gives t 0.08 / −0.10 / 0.74, B gives 0.50 / −0.62 / 0.39 and C gives −0.11 / 0.19 / 0.78, at 20/60/180 MW. Every hold-out is negative except B and C at 180 MW (≈ 0).
A positive first-70 % part followed by a negative hold-out matches the live (spread − Ŝ) ~ F̂ slope: −0.17 before 04-14 and +0.01 after.

**SHIP bar:** it needs t ≥ 2 out of sample with no sign flip in the hold-out. Every arm fails, so the verdict is **KILL**.

## Needs fresh curves (> 2025-02-17), not available without API
1. **Crowd size and scaling.** Whether others' net flow per hour scales with the round limit (the "3×" claim) and whether its hour profile
   at 60/180 MW matches the 20 MW profile. The cache has only 20 MW rounds.
2. **The impact slope at larger sizes.** Whether resid ~ others_flow gives a cluster-by-day CI that excludes 0 once flows are ~3× larger.
   At 20 MW the SE is 0.0095, so ~3× larger flows would bring the SE near 0.003, enough to separate 0 from −0.0195.
3. **The live crowd profile itself** for 03-15..05-11. The evaluation used a frozen Jan–Feb F̂, and the February level shift shows it ages.
4. **Any attribution of the 04-14 evening flip to crowd selling.** Without curves, only the bound above (≤ ~2 €/MWh at 3×) is available.

## Reproduce
```
.venv/bin/python research/crowd_live/flow.py /tmp/sfx/snap/pnl.jsonl   # ~5 s, writes out/hours.csv, out/flow.md
.venv/bin/python research/crowd_live/eval.py /tmp/sfx/snap             # writes out/eval.md, out/eval*.csv
```
Read-only. No API calls, and no changes to bot/, runs/, deploy/ or the VM.
