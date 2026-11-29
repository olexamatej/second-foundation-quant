# sf_wind_gap: why we trail the field median on wind days (research only, nothing deployed)

**Verdict: none of the 5 pre-registered candidates passes Tier A or Tier B. No bot/ diff.**
- The best candidate is **W1 `f1f4`**: Ŝ += 2·(wind_f1 − wind_f4)/GW, the stale provider weight from sf_factor_atlas.
  - History: +24k (t +0.18).
  - Live re-clear: +160k (t +1.12).
  - z 0.92. Ex-top5 is negative on both sides, and the newest block is −16k.
- The wind-day loss is not a wrong Ŝ sign. It is a size and discrimination problem against a field that shorts sell-side wind days harder. No gate-known wind feature reproduces that.

## Data and exclusions
- Source: the krejzac mirror `data/krejzac/days/*.json`, 2025-11-01..2026-08-04, all-team data. The gap is us − the median team PnL.
- **Second writer** (sf_mayjun 44b81e4): from 2026-06-22, a day is excluded when its settled book is not verifiably ours. That means no `runs/live/pnl.jsonl` row, revision ≠ 1, more than 180 orders, or any 00–05 UTC net in krejzac.
  - **35 days are excluded:** 06-23, 06-24, 06-26..07-09, 07-12..07-19, 07-21, 07-24, 07-26, 07-27, 07-29..08-04.
  - Kept after 06-22: 06-22, 06-25, 07-10, 07-11, 07-20, 07-22, 07-23, 07-25, 07-28.
  - So of the examples in the brief, **07-27 and 07-30 (−18k vs median +58k) are not our book**. 07-25 (rank 18) is ours.
  - The excluded days carry only −6k of the wind gap.
- The candidates are scored against a **rebuilt current-config book** (sf_shadow Panel + sf_mayjun cf.py re-clear), so contamination cannot affect them.
- The driver and regime labels are realised. They are used only to locate the loss and never as a filter.

## 1. Where the wind-day loss comes from (`decomp.py`, `features.py` → `out_decomp.txt`, `out_features.txt`)
Clean days only, 242 days.

| wind days by regime | days | gap vs median | our net MWh/day |
|---|---|---|---|
| one_sided_sell | 47 | **−158k** | −178 |
| mixed | 90 | −69k | −51 |
| one_sided_buy | 33 | +52k | −26 |
| **all wind** | 170 | **−175k** | |

**The sign is not worse on wind days.**
- Hit rate is 0.529 on wind hours against 0.526 on other hours.
- corr(Ŝ, spread) is 0.10 against 0.075.
- Ŝ even co-moves with the wind component: corr(Ŝ, c_wind) is 0.19.

**The error size and direction matter, through asymmetric exposure.** Hourly, on wind days:
- **Big wind overforecast** (c_wind > +30, so realised wind < forecast): 739 h, mean spread +61. We were at net −3.4 MW with hit 0.33 → **−410k**.
- **Big wind underforecast** (c_wind < −30): 1,667 h, mean spread −47. We were only −12.6 MW short with hit 0.48 → +1.08M, but leaders take more of this.
- So Ŝ is mildly short on windy days whatever the realised miss is, and it does not move with that miss. Realised misses cannot be known at the gate. The physical-wind threads (a8ac283, 4323496, wind_*) all found that the native wind MW cannot be improved at the gate.

**Hours.** The profit is in 10–15 UTC (+593k). The losses are at 20–23 (−55k), at 00–05 (−41k, before night-off) and at 16–19 (≈0).

**The field.** Mean implied_avg_mw, all days:

| | us | top6 | rest |
|---|---|---|---|
| wind, one_sided_sell | −10.7 | **−18.0** | −9.8 |
| wind, one_sided_buy | −1.8 | −2.4 | −4.4 |

- The top teams are much shorter on days that *turn out* sell, and not on buy days. On sell days the top-3 styles per day are mostly "full sell" or "near oracle".
- This is day-direction skill, not a constant tilt.

**The gate-known features do not flag it.**
- Day-level correlations of the gate wind level, the anomaly against the trailing 28 days, dispersion and the D−2→D−1 revision with the gap and with full-buy are all |r| ≤ 0.07.
- Hourly:
  - The revision predicts r = spread − Ŝ (t +2.73). Once Ŝ is controlled for, t is +0.20, so this is the known Ŝ over-scaling.
  - Dispersion predicts per-hour edge (sign-PnL t +2.35).
  - Level and ramp predict nothing (|t| < 1.2).

## 2. Candidates (`PREREG.md`, committed in 6be4c6a before scoring; `wfeat.py`, `engine.py`, `live.py`, `tiers.py`)
- Gate features come from provider runs l1/l9. Live feeds match the atlas exactly (corr 1.0, 10,080 h).
- The history engine is the 550-day gate engine (re-clear, K 0.0195, v2rs+H13 ladder). **Base 8259.2k ✓**.
- Live is 553 days, 2025-01-10..2026-07-16, all with curves. The base re-clear is 3,597k and the base proxy 3,538k.

| cand | history engine | live re-clear | live proxy | 25H1 | 25H2 | 26 Jan–May | **NEW 06-01..07-16** | z | A | B |
|---|---|---|---|---|---|---|---|---|---|---|
| **W1 f1f4** | +24k t+0.18 ex5 −136k | **+160k t+1.12** ex5 −6k | +25k t+0.14 | +45k | +56k | +74k | −16k t−0.71 | 0.92 | ✗ | ✗ |
| W2 rev damp | −276k t−2.05 | −221k t−1.43 | −252k | −78k | −9k | −116k | −17k | −2.46 | ✗ | ✗ |
| W3 low-disp ×0.5 | −573k t−4.04 | −147k t−1.11 | −30k | −125k | −75k | +70k | −17k | −3.64 | ✗ | ✗ |
| W4 hi-wind −3 tilt | −65k t−0.95 | −71k t−1.01 | −87k | −20k | −52k | +1k | −0k | −1.39 | ✗ | ✗ |
| W5 hi-wind ×0.5 | −1149k t−6.85 | −242k t−2.25 | −204k | −123k | −52k | −2k | −65k t−1.68 | −6.43 | ✗ | ✗ |

Where the Δ re-clear lands, by realised label (location only), on clean days:
- W1 helps on every wind regime: sell +80k, mixed +77k, buy +54k. It gives back −129k on non-wind days.
- W4, the field's short tilt, helps sell days (+78k) and loses it on buy days (−66k). That is the copy-the-field result without the field's discrimination.

Not re-tested:
- WIND_LEVEL: prior paired tests disagree, and sf_mayjun failed it. No recent-window flip.
- F20: sf_mayjun / sf_shadow.
- Day-direction tilt: sf_r8_dd, KILL.

## 3. Verdict and what W1 would need
- Nothing passes, so there is **no bot/ diff**.
- W1 is the only candidate with the same sign in history and live. It reproduces sf_factor_atlas (z 0.96 there, 0.92 here on the engine and re-clear).
- Tier B would need t_live ≈ 2.7 with history at t 0.2. That is several more months at the same effect size, and the newest block currently goes the wrong way (−16k).
- The root-cause fix is a **refit of the v2 wind provider weights on 2025+ data**, which is an `sf60_refit` Tier A run, not an overlay. If the team wants a watch item, add W1 to the sf_shadow forward log, frozen at a=2.
- The leaders' edge on wind days is day-direction discrimination. Nothing in the gate wind features (level, dispersion, revision, ramp, provider spread) reproduces it in this data.

## Files
- `load.py`: the krejzac panel and the second-writer exclusion.
- `decomp.py`, `features.py`: task 1.
- `wfeat.py`: gate wind features and the candidate adjustments.
- `engine.py`: history.
- `live.py`: rebuilt-book proxy and re-clear.
- `tiers.py`: the table.
- `out_*.txt`: printed outputs.
- Caches in /tmp/sf_wind_gap_*.parquet (not committed).
- Rerun order: `decomp.py` → `features.py` → `wfeat.py` → `engine.py` (≈5 min) → `live.py` (≈5 min) → `tiers.py`.
