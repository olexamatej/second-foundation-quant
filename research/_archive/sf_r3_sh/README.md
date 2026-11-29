# sf_r3_sh: full hourly Ŝ 2025-01-01..2026-02-17, candidates on the latest data, post-H13 diagnosis

Research only. Nothing was deployed. No orders were sent and no sf-* service was touched. All API calls were read-only GETs:
- round data from 2026-02-07 to `/tmp/sfrefit`;
- forecasts and notices for 2026-01-26..02-18 to `data/live_forecasts` (via `research/sf_r2_fc/fetch_fc.py`);
- curves for 2026-01-31..02-21 to `/tmp/tl/curves`.

`data/live_forecasts/live_feat.parquet` was rebuilt with `feats.py live` and now runs to 02-18.

## 1. One Ŝ series: `data/shat_full.parquet` (not committed)
`recompute.py` replays the CURRENT live configuration with the bot's own code: `v2r.predict` → `v2rb.drift_shift` (core_b store, recorded walk-forward) → `thermal_merit.spread_adjustment`. Wind and solar are off, and K = 0.5 is asserted.

The brief is built the way `bot/run.py` builds it:
- products, plus `simulated_gate_at` = D−1 12:00;
- 60 MW, 10 orders;
- `outlook` from round data;
- `_forecasts` and `_notices` from the gate-filtered backfill;
- spreads = history plus live market rows that end at or before the gate.

It covers 413 days (2025-01-01..2026-02-17), including all 25 hole days 10-15..11-08, with feeds on every day. Columns: `s_v2`, `s_v2r` (with lag1), `drift`, `thermal`, `s_final` (traded Ŝ), `logged_v2r` (VM log up to 10-14 plus the local log from 11-09), `spread`.

**What the log holds:** `v2rb_shat.jsonl` stores **Ŝ_v2r**, i.e. the value before drift and thermal (`core_b.record` runs inside `drift_shift`). It is not the traded Ŝ.

Validation against the logged Ŝ_v2r (7608 h, 317 days): corr **0.997**, MAD 0.26, median |Δ| = 0.
| month | corr | MAD | % bit-exact |
|---|---|---|---|
| 2025-03/04, 09, 10, 2026-02 | 1.000 | 0.000 | 100 |
| 2025-05..08 | 0.992–0.998 | 0.18–0.47 | 90–97 |
| 2025-11 | 0.999 | 0.88 | 0 |
| 2025-12 | 1.000 | 0.21 | 0 |
| 2026-01 | 1.000 | 0.01 | 81 |
| 2025-01/02 | 0.92–0.95 | 8.7–11.6 | 0 (one day each; the live day ran v0/v2) |

By hour block, corr is 0.996–0.998 and MAD 0.23–0.32.

Where the recompute and the log differ:
- **Nov–Dec:** probably the spread table at decide time. That was the bot restart after the VM went down, and the merged pnl log affects `recent_*`. The differences are small.
- **10-09..10-29 ("nolag1" strategy):** the log still holds Ŝ_v2r *with* lag1; only the traded book dropped it. So the logged Ŝ cannot show config changes. Use `/tmp/sfm/pnl.jsonl` `strategy` for those.
- **Traded side vs `s_final`:** the side disagrees on 154 of 4,700 hours at 60 MW, mostly in the wind-level, fuel and nolag1 eras.

## 2. Candidates on the latest data
Script: `evalc.py`, then `stats.py` (`out/stats.md`). Every variant is applied to **s_final**, the traded Ŝ. This is a correction to sf_r2_tl, which tilted the logged Ŝ_v2r.

**Re-clear on curves** (re6/tl method; `out/hourly_reclear.csv`):
- d̂ is recovered from the logged ladder using s_final (book A before 01-26, H13 after).
- Base and variant are both rebuilt on the H13 ladder.
- 192 days, 4,074 h, 60 MW, 07-31..02-17. The logged-PnL reproduction is exact (corr 1.0, 149,325 €).

**PROXY:** q = clip(Ŝ/2K0, ±60)·spread. Every order fills and there is no impact. It covers 201 days, including the hole.

Paired Δ vs base, kr = 0 (kr 0.0195 differs by ≤ 6k):
| variant | RECLEAR Aug–Oct (90 d) | RECLEAR Nov–02-17 (101 d) | RECLEAR post-H13 (23 d) | **RECLEAR all 60 MW (192 d)** | PROXY all (201 d) |
|---|---|---|---|---|---|
| base level | +129k | +64k | −205k | +151k | +353k |
| tilt3 | +22.8k t0.46 | +37.5k t0.57 | +16.8k | **+61.4k t0.74 ex5 −42k** | +106k t0.82 ex5 −36k |
| tilt1.5 | +2.6k | +12.4k | +5.1k | +14.9k t0.34 ex5 −40k | +41k t0.62 |
| rs3 | +53.5k t2.24 | +27.9k t0.89 | +15.3k | **+81.8k t2.08 ex5 +33k** | +14k t0.17 ex5 −65k |
| res_dod k=−1 | +2.5k | +37.2k t1.34 | +7.1k | +39.7k t1.20 ex5 −8k | −27k t−0.46 (Aug–Oct −51k) |
| res_dod k=−2 | −19.8k | +77.3k t1.36 | +22.8k | +57.5k t0.88 ex5 −41k | −65k t−0.58 |
| wind_anom k=+1 | +17.9k t1.81 | +24.5k t0.97 | +9.2k | **+42.4k t1.57 ex5 +0.5k** | +27k t0.58 ex5 −44k |
| m010 κ0.10 | −0.7k | −94.2k t−0.96 | +36.1k | −94.1k t−0.88 ex5 −214k | −132k t−0.91 |

Tiers. History t = the H13 engine values from sf_r2_tl / sf_r2_fc / re4. z = (t_hist + t_live re-clear)/√2.
| candidate | t hist | t live (re-clear) | z | ex-top-5 hist / live | tier |
|---|---|---|---|---|---|
| wind_anom +1 | 1.41 | 1.57 | **2.11** | +22k / +0.5k | **Tier B, formally and marginally.** Every subperiod is positive. But: proxy z 1.41; sf_r2_fc's Mar–Oct 2025 proxy t 0.21; live ex-5 ≈ 0 |
| tilt3 | 2.21 | 0.74 | 2.09 | +284k / −42k | Tier B formally; not Tier A (live ex-5 < 0). On s_final its live t falls from 1.53 to 0.74, and the result is still a bet on the long-day share |
| res_dod −1 | 2.01 | 1.20 | 2.27 | +53k / −8k | Tier B by the letter, **but contradicted.** Proxy all −27k (Aug–Oct −51k) and sf_r2_fc live 2025 t −1.04. Do not count it as a pass |
| res_dod −2 | 1.99 | 0.88 | 2.03 | +106k / −41k | Same as k=−1, and Aug–Oct is negative on re-clear. Contradicted |
| rs3 | 0.65 | 2.08 | 1.93 | −11k / +33k | **FAIL B, narrowly.** The best live re-clear result, with positive ex-5. Aug–Oct carries it |
| tilt1.5 | 2.18 | 0.34 | 1.78 | | FAIL (z < 2 on s_final) |
| m010 κ0.10 | 1.36 | −0.88 | 0.34 | | FAIL |

## 3. Post-H13 diagnosis (game days 01-26..02-16, 22 settled days; `diag.py`, `out/diag.md`)
- **Ŝ became anti-correlated.** corr(s_final, spread) = **−0.118**, against +0.105 in Nov–01-25 and +0.041 in Aug–Oct. The base re-clear PnL is −205k over 23 d.
- **Hit rate is worse in every |Ŝ| bucket:**

  | |Ŝ| | <5 | 5–13 | 13–25 | 25+ |
  |---|---|---|---|---|
  | Nov–Jan | .505 | .528 | .501 | .581 |
  | post-H13 | .460 | .500 | **.437** | .493 |

  The confident hours lost the most. Over 22 days (87–151 h per cell) this is noisy: a 0.08 drop is about 1.5 SE.
- **By hour block** (hit rate, proxy k€):
  - 00–05: .394, −103k
  - 10–16: .497, −62k, against .570 and +339k in Nov–Jan
  - 17–23: .503, −32k

  The midday edge that carried Nov–Jan disappeared.
- **The market turned short, and Ŝ followed only partly.** Mean spread −7.4, against +4.2 in Nov–Jan. Mean Ŝ_final −1.4, of which drift contributes −2.2.
- **Both day types hurt.** Long books on short days: 01-27, 01-28, 01-30, 02-02, and **02-09** (spread −121 against Ŝ +17: −164k proxy, the single largest day). Short books on long days: 02-04, 02-07, 02-15.
- **Drivers.** I regressed resid = spread − Ŝ on realised − gate forecast (GW):
  - The wind-error slope doubled: −9.3 against −4..−5 before. R² rose to 0.25 from 0.13–0.16. So wind surprise explains more of the misses now.
  - The wind error is not larger in sd (3.3 vs 3.6) and its mean barely moved.
  - Load, solar and thermal errors are unchanged in size and slope.
  - Absolute error means carry a constant level offset (load ≈ +19 GW), probably a unit or definition gap between `demand_mw` and the load forecasts. Only use slopes and sd.
  - Conclusion: no identifiable forecast-error shock. The miss is a level and regime move, short and more wind-sensitive, which the frozen v2 does not track.
- **Thermal overlay: not the driver.** Post-H13 it was active on only 3 days (01-28, 01-29, 02-01; 53 h, mean +5.8). On those hours sign(adj) matched the pre-thermal residual just 23% of the time, and it flipped 6 hours. Proxy: −228k with it vs −210k without (**−18k**). Over the longer windows it helped: Aug–Oct +50k, Nov–Jan +54k.
- **Drift:** −11k post-H13 (proxy), −85k Aug–Oct, −51k Nov–Jan. Over the 60 MW period it costs on the proxy.
- **Lead, not tested beyond proxy:** removing the lag1 overlay (v2+drift+thermal) beats the live config on the proxy: Aug–Oct **+41k**, Nov–Jan **+231k**, post-H13 +29k. This needs a re-clear and a history run before anyone acts on it. The 10-09..10-29 nolag1 episode, when the book lost to leaders, is the counter-evidence.

## Ranked candidates
1. **wind_anom k=+1.** The only candidate that meets Tier B on the trusted live re-clear with every subperiod positive (z 2.11). It is weak: ex-5 ≈ 0, and the proxy and older live tests do not confirm it. If anything goes live it is this one, and only as a Tier B call by the user.
2. **rs3.** Live re-clear t 2.08 with ex-5 +33k, but history t 0.65 gives z 1.93, a narrow FAIL. Keep monitoring.
3. **tilt3.** Formally Tier B (z 2.09), but on correctly reconstructed Ŝ its live evidence halves, and it is a long-share bet. The market is short since 01-26.
4. **res_dod.** The re-clear and the proxy disagree in sign. Treat as FAIL.
5. **m010.** FAIL.
6. **Open lead:** lag1 off (proxy only), worth a proper Tier A/B test.

## Files
- `fetch_new.py`: GET round data.
- `recompute.py`: the Ŝ series.
- `evalc.py`: variants, re-clear and proxy.
- `stats.py`: paired tables.
- `diag.py`: diagnosis.
- `out/*.md`: tables. The CSV/parquet outputs are git-ignored.
