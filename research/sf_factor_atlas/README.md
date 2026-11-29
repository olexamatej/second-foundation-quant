# sf_factor_atlas: what is left in our forecast error? (research only, nothing deployed)

**Verdict: no candidate passes Tier A or Tier B. Keep the live Ŝ as it is.**
- The error r = spread − Ŝ has one large, stable factor: **Ŝ itself**. Ŝ is over-scaled in all 6 regimes (t −9 combined), and live the over-scaling is growing (slope −16 €/MWh per sd in L3/L4).
- Shrinking Ŝ does almost nothing to the proxy PnL. Ŝ reaches the 60 MW cap in 90 % of hours (|Ŝ| > 2.34), so q depends almost only on sign(Ŝ).
- Gate-known fundamentals carry only weak stable signal beyond Ŝ. No factor has |t| ≥ 2 on **both** history and live with the same sign, once Ŝ is controlled for.
- Live, Ŝ has almost lost its edge in the last two regimes: corr(Ŝ, spread) is 0.03 in 07-31..10-31 and 0.05 in 11-01..02-25, against 0.20–0.30 earlier. Sign-hit is 0.48 and 0.51.

## Setup
- **Ŝ (live)** = Ŝ_v2r ON + v2rb drift (K 0.5, hl 10, min 5, cap 15) + thermal-nuc.
  - 2025-01-01..2026-02-07 comes from `research/sf_r3/arms.py`. It matches the live log at corr 0.9994.
  - 2026-02-08..02-25 comes from `arms_ext.py`, which is the same code writing to its own file.
  - 10,104 complete hours.
- **Ŝ (hist)** = recorded v2rd ON + drift, 2023-05..2024-12, 14,628 hours. There is no thermal term.
- **Factors** (`build.py`) are all known at D−1 12:00 UTC:
  - provider runs l17/l9/l1 for wind, solar and load, f1..f4: level, each provider − auction blend (`_m_da`), dispersion, consensus − blend, revisions (l1−l17, l1−l9) per provider and blended
  - net load: level, ramp, deviation from the day mean, day mean; wind/solar share; wind capacity factor
  - thermal: announced capacity, thermal margin, returning outages, notice unavailability, returning nuclear
  - lagged spreads: D−1 00–11 mean, D−1 same hour (only for h < 12), D−2 mean, D−2 and D−7 same hour
  - D−1 DA: mean, same hour, shape
  - calendar: hour, dow, weekend, month, season, DST, DST-switch day
  - Ŝ components: imbalance part (Ŝ_v2), lag1 overlay, drift, |Ŝ|, sign, and whether the components disagree in sign
  - D−1 team flow (live only, `research/live_impact/cache/flow_*`), fuel/CO2 quotes (history only; the live caches have none)
- **D's own DA price is not known at the gate.** We bid into that auction, so DA-level and DA − Ŝ factors are excluded. Only D−1 DA is used.
- Holidays were not modelled: the zone's calendar is unknown and weekend is included.
- **Regimes:** h23 (2023-05..12), h24 (2024), L1 25-01..03, L2 04..07-30, L3 07-31..10-31, L4 11-01..02-25.

## Factor atlas (`atlas.py`, `partial.py` → `out.txt`, `atlas_table.csv`)
Every t below is a day-clustered t of r (or u) on the factor z-scored within the regime.

### A. Raw r ~ factor: the top stable factors are Ŝ and proxies for Ŝ
| factor | h23 | h24 | L1 | L2 | L3 | L4 | HIST | LIVE | same sign /6 |
|---|---|---|---|---|---|---|---|---|---|
| Ŝ | −5.30 | −2.39 | −1.82 | −3.54 | −5.11 | −6.83 | −4.80 | −7.95 | 6 |
| Ŝ_imb (v2 part) | −4.83 | −2.81 | −1.88 | −3.09 | −4.97 | −5.93 | −5.19 | −7.60 | 6 |
| Ŝ_drift | −2.09 | −0.84 | −0.81 | −2.15 | −2.93 | −2.46 | −1.58 | −3.40 | 6 |
| netload_dev_day | −2.05 | −0.16 | −0.25 | −0.44 | −2.33 | −2.97 | −1.31 | −2.94 | 6 |
| wind_share | +0.92 | +0.99 | +0.59 | +1.37 | +5.44 | +1.97 | +1.18 | +3.53 | 6 |
| load_f2 − DA | +2.01 | +0.97 | −0.14 | +1.62 | +0.09 | +2.19 | +1.81 | +1.64 | 5 |
| solar_rev_f2 | +1.41 | +0.66 | +1.78 | +0.50 | +0.76 | +1.43 | +1.28 | +1.70 | 6 |
| load_f4 − DA | −1.04 | −0.21 | −1.53 | −1.73 | −1.27 | −1.69 | −0.72 | −3.01 | 6 |

- The wind and net-load rows are largely the Ŝ over-scaling showing through: high wind goes with Ŝ < 0, and Ŝ is too big.
- Turned into Ŝ shifts, both lose money in history (table C).

### B. What matters for PnL
**Partial t, r ~ Ŝ + factor.** This removes the over-scaling.

| factor | HIST | LIVE | z | same sign /6 |
|---|---|---|---|---|
| wind_f4 − DA | −0.85 | −3.21 | −2.87 | 6 |
| wind_f1 − DA | +0.56 | +3.11 | +2.60 | 6 |
| load_f4 − DA | −0.72 | −2.60 | −2.35 | 6 |
| netload_ramp | +4.07 | +0.66 | +3.34 | 5 |
| load_rev_f1 | +1.55 | +1.13 | +1.89 | 5 |

**Sign PnL, u = sign(Ŝ)·spread ~ factor**

| factor | HIST | LIVE | z | same sign /6 |
|---|---|---|---|---|
| \|Ŝ\| | +8.64 | +5.07 | +9.70 | 6 |
| components disagree (sign Ŝ_imb ≠ sign(lag1+drift)) | −4.87 | −1.76 | −4.69 | 5 |
| wind_f3 − DA | +1.22 | +2.77 | +2.82 | 6 |

What these say:
- The live model's provider weighting is slightly stale. It under-uses wind f1 and over-uses wind f4 and load f4. The effect is clear live and weak in history.
- Ŝ earns more per MW when |Ŝ| is large and when its components agree. Both are sizing or confidence facts rather than Ŝ corrections, so they belong to the sizing thread. They are not tested here beyond the disagree rows in table C.

**Hour blocks.** Mean r is −9 to −10 €/MWh at 06–09 in L1 and L4. It is not stable across the other regimes, and day-level and evening work sits in `sf_search_level`.

**Walk-forward multivariate** (all factors, monthly expanding refit):
- OOS corr(r̂, r) is about 0.02–0.06 in history, L1 and L2, and 0.23–0.32 in L3 and L4.
- That jump is mostly the Ŝ over-scaling getting worse, not new information.
- Ŝ + r̂ loses in history: ridge α 1 gives −1.8M in 2024. HGB α 0.5 gives L3 +193k at t 2.0, but is negative in h23 and L1.
- Not stable, so not used.

## Candidate Ŝ corrections (`cand.py`)
- Proxy PnL is q·spread − 0.02q², with q = sgn·min(60, |Ŝ'|/0.039).
- Parameters are picked on history + L1 + L2 (≤ 2025-07-30). L3 and L4 are OOS.
- Δ is the paired daily change against the live Ŝ.

| candidate (FIT-picked) | hist Δ (t) | live Δ (t) | z | hist ex5 | live ex5 | OOS L3+L4 | Tier A | Tier B |
|---|---|---|---|---|---|---|---|---|
| windf4f1 a=2: Ŝ += 2·(wind_f1 − wind_f4)/GW | +108k (+0.64) | +124k (+0.72) | +0.96 | −94k | −63k | +87k (+0.67) | ✗ | ✗ |
| loadf4 a=5: Ŝ −= 5·(load_f4 − DA)/GW | −8k (−0.06) | +170k (+1.10) | +0.74 | −146k | +2k | +150k (+1.39) | ✗ | ✗ |
| loadf4 a=1 (smallest) | −11k (−0.39) | +46k (+1.33) | — | −39k | +5k | +43k (+1.76) | ✗ | ✗ |
| drift a=0.25: drift × 0.75 | −54k (−0.68) | +27k (+0.59) | −0.06 | −119k | −27k | +54k (+2.51) | ✗ | ✗ |
| disagree a=0.5: halve lag1+drift when they fight Ŝ_imb | −226k (−0.98) | +143k (+0.67) | −0.22 | −390k | −89k | +252k (+1.79) | ✗ | ✗ |
| disshrink a=0.5: Ŝ×0.5 on disagree hours | +22k (+0.46) | −16k (−0.41) | +0.04 | −17k | −53k | −0k | ✗ | ✗ |
| wind share a=2 / net-load dev a=0.5 | −31k / −103k | −76k / −142k | −1.7 / −1.8 | <0 | <0 | <0 | ✗ | ✗ |
| ridge on 7 stable factors α=0.25 | +23k (+0.18) | −26k (−0.54) | −0.25 | −135k | −60k | +25k | ✗ | ✗ |

**Best candidate: `windf4f1 a=2`.** It is the only one with the same sign in history and live. Its z is 0.96, well short of 2, ex5 is negative on both sides, and L1 is −110k.
- `loadf4` is the cleanest live effect, but it is flat in history.
- The drift-scale and disagree rules work only in L3/L4 (OOS t 2.5 and 1.8) and lose in history. That is the recent-regime pattern again, not a stable factor.

## Recommendation
- Deploy nothing from this atlas.
- If the team wants a watch item, track **load_f4 − DA** and **wind_f1 − wind_f4**. Both are "stale provider weights" effects, same sign in all 6 regimes after controlling for Ŝ. Refitting the v2 provider weights on 2025 data would be the root-cause fix. It needs a Tier A run in the v2 refit thread (`sf60_refit`), not an overlay.
- The real live problem is that Ŝ's sign edge collapsed after 2025-07-31: sign-hit is 0.48–0.51. No gate-known fundamental in this atlas restores it.
- |Ŝ| and component agreement do predict per-MW edge (z 9.7 and −4.7). That is input for the sizing and confidence thread.

## Files
- `arms_ext.py`: live Ŝ arms for 02-08..02-25 → `/tmp/sfrefit2/atlas_arms_ext.parquet`.
- `build.py`: the hourly atlas frame → `/tmp/sfrefit2/atlas_frame.parquet`.
- `atlas.py`: univariate atlas, binned means and sign-hit, walk-forward ridge/HGB.
- `partial.py`: partial and sign-PnL atlas.
- `cand.py`: correction tests.
- `out.txt`: all printed output. `atlas_table.csv`: every factor × regime.
- Rerun order: `fetch.py` (sf_r3) → `arms_ext.py 2026-02-08 2026-02-26` → `build.py` → `atlas.py` / `partial.py` / `cand.py` (each runs in under a minute).
- Caveat: history is scored with the proxy, not the leaders60 engine. No candidate came close enough to justify the engine run.
