# sf_re_re4: what drives the leaders' hourly direction (replicated-leader overlay): VERDICT FAIL, nothing to deploy

Read-only. No orders were sent and no sf-* service was touched. The only change outside this directory is that scikit-learn was installed into `.venv`.

## Data (new: decode extended to 09-04..10-15)
- `decode_ext.py` runs the `research/orders_decode` decoder (`extract_day` + `attribute_day`) on **2025-05-16..10-15**. It takes curves from `data/orders_decode/curves`, per-team PnL from `/tmp/sfm/teams.json` and hourly spreads from `/tmp/sfm/r_*.json`. The earlier analysis had only 21–29 decoded leader-days at 60 MW. Now:

| team | decoded days @20 MW | @60 MW |
|---|---|---|
| aLLMonds | 76 | 47 |
| gex | 72 | 60 |
| nahé op(i)ce | 74 | 66 |
| Gaians | 75 | 27 |
| Els | 76 | 0 (ladder/partial at 60) |
| 2Good2BeTrue | 65 | 0 |
| Mixstars | 75 | 0 |
| fritezovane opice | 28 | 9 |
| us | 59 | 6 |

- Features (`fit.py`, all gate-legal, gate D−1 12:00):
  - `lag_h`: the last known same-hour spread (D−1 for h ≤ 10, D−2 otherwise).
  - `m010`: D−1 00–10 mean spread.
  - `tr3`/`tr7`/`tr14`: trailing same-hour mean spread over 3, 7 and 14 days.
  - `shat`: our live Ŝ.
  - D−1 DA level: same hour `da1` and daily mean `da1m`.
  - `ddA`: DA change D−1 vs D−2. `vol1`/`dvol`: DA volume and its change.
  - Hour (sin/cos, `midday`) and `wkend`.
- **Missing:** wind/solar/load forecasts for live 2025 are not stored locally; only the 2023–24 archive has them. Our D̂ log does not cover 05..10. DA level/volume change is the only fundamental proxy.
- Models: logistic regression (standardised, C = 0.5) and a depth-3 tree (min leaf 40) on sign(q) over non-zero hours. CV is day-grouped 5-fold.
- Size: |q| = cap in 99–100 % of hours for every team, so there is no size model to fit. They are all-or-nothing.

## Findings (out-of-sample, hourly)
| team | days | long share | hit vs spread | acc LR | acc tree | acc sign(Ŝ) | agr sign(m010) | agr sign(tr14) | PnL actual k€ | replay LR k€ | replay tree k€ | corr daily (LR) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| aLLMonds | 123 | 0.49 | 0.55 | **0.78** | 0.74 | **0.74** | 0.73 | 0.55 | 769 | 405 | 175 | 0.47 |
| gex | 132 | 0.49 | 0.54 | 0.77 | 0.75 | 0.76 | 0.70 | 0.58 | 622 | 237 | 487 | 0.56 |
| Els | 76 | 0.44 | 0.53 | 0.79 | 0.75 | 0.79 | 0.72 | 0.54 | 226 | 214 | 284 | 0.83 |
| nahé opice | 134 | 0.41 | 0.52 | 0.79 | 0.76 | 0.78 | 0.65 | 0.58 | 309 | 236 | −78 | 0.67 |
| Gaians | 102 | 0.38 | 0.52 | 0.84 | 0.82 | 0.80 | 0.76 | 0.60 | 70 | 116 | 27 | 0.92 |
| Mixstars | 75 | 0.22 | 0.58 | 0.85 | 0.79 | 0.75 | 0.69 | 0.63 | 222 | 315 | 204 | 0.80 |
| 2Good | 65 | 0.15 | 0.58 | 0.84 | 0.82 | 0.62 | 0.59 | **0.70** | 227 | 213 | 196 | 0.69 |
| opice (fritez.) | 37 | 0.26 | 0.54 | 0.90 | 0.84 | 0.77 | 0.68 | 0.68 | 13 | 138 | 133 | 0.79 |
| us (control) | 65 | 0.37 | 0.55 | 0.94 | 0.94 | 0.95 | 0.76 | 0.58 | 225 | 195 | 218 | 0.96 |

The "long share" column is computed over decoded days only. At 20 MW many of those are clean full-short days, so it understates the 60 MW long bias reported in sf60_lead.

Permutation importance and standardised LR coefficients (top terms):
- aLLMonds: **shat +1.51, m010 +0.85**, tr7 −0.41, da1m +0.40, tr3 +0.33
- gex: **shat +1.44, m010 +0.66**, tr14 +0.47, hsin +0.25
- Els: shat +1.93, vol1 +0.57, tr3 +0.46, m010 +0.44
- Mixstars: shat +2.14, midday −0.76, wkend −0.70 (sells midday and weekends)
- 2Good: shat +1.05, m010 −0.77, vol1 +0.63, tr14 +0.57. Its direction mostly comes from a trailing 14-day level, and its tree splits first on D−1 mean DA (da1m > 99 → long)
- opice: shat +1.93, da1m +1.19, da1 +1.15, vol1 −1.15. This is a DA-level/volume team, but n = 37

Interpretation:
1. **Every leader's hourly sign is mostly a fundamental Ŝ like ours.** sign(Ŝ) alone agrees with aLLMonds, gex and Els 74–79 % of the time. All the gate-known features together add only +1..+4 pp (aLLMonds 0.744 → 0.779, gex 0.763 → 0.773, Els 0.789 → 0.786).
2. **What they add that we don't is a D−1 morning-level tilt (m010).** For aLLMonds and gex it is the second feature everywhere: the tree splits on it right after Ŝ, and when Ŝ < −4 and m010 > 1.6 they flip midday hours to long. In Ŝ units the implied tilt is κ = (coef_m010/σ_m010)/(coef_Ŝ/σ_Ŝ), which gives **0.30 for aLLMonds and 0.24 for gex** (σ_Ŝ 17.0, σ_m010 32.4).
3. **The replicas do not reproduce the leaders' PnL.** The aLLMonds LR replica makes 405k against 769k actual (daily corr 0.47), and gex 237k against 622k. Their extra profit comes from where they disagree with all gate-known features, mostly a few big trend days, which matches leaders60 §2. Those disagreements are either information we don't have (live wind/solar forecasts, possibly a better Ŝ) or luck. These decodes cannot tell which.

## History and live test of the best replica (Ŝ' = Ŝ + κ·m010)
`bt_m010.py` uses the leaders60 gate engine (DA re-clear + self-impact) on 550 days at 60 MW. Base is 7 889.6k, which matches the brief's 7.89M. ex-top5 = the gain without its 5 best days.

| κ | history Δ k€ | paired t | ex-top5 k€ | live 20 MW (137 d, proxy) Δ / t | live 60 MW (76 d, proxy) Δ / t / ex-top5 |
|---|---|---|---|---|---|
| 0.05 | +134 | 1.29 | +29 | — | — |
| **0.10** | **+245** | **1.36** | +54 | +7k / 0.18 | −5k / −0.10 / −74k |
| 0.15 | +239 | 1.01 | −16 | +2k / 0.05 | −9k / −0.12 / −99k |
| 0.30 (aLLMonds-implied) | +77 | 0.20 | −289 | −31k / −0.36 | +62k / 0.43 / −150k |
| 0.50 | −244 | −0.45 | −746 | — | — |

The live proxy book is q = clip(Ŝ'/(2·K0), ±cap)·spread, with no impact and no ladder. It runs on the live Ŝ log for 03-16..10-14.

**Verdict: FAIL.** The best result is t 1.36 at κ 0.10, below the threshold of 2. At the leaders' own κ ≈ 0.3 the history gain is zero and the ex-top5 gain is negative. On live data the overlay is flat at the history-optimal κ, and at κ 0.3 any gain comes only from the top 5 days. This agrees with the earlier failures of the lvl/L24 and lag-1 rules. m010 is close to the same signal.

## Regimes used
- Phase 20 MW (05-16..07-30) vs 60 MW (07-31..10-15).
- Decoded days only: days where a team's PnL is uniquely matched by cap/exact positions. This set is biased toward clean full-position days.

## Ranked candidates
1. **None deployable.** Ŝ + 0.10·m010: history t 1.36, live flat. Park it; at most use it as a tie-breaker.
2. (Data, not a rule.) Leaders differ from us mainly on days where every gate-known public feature agrees with *us*. The missing input is most likely **live wind/solar forecast-error handling inside Ŝ**. To test it, re-run `fit.py` with live forecasts once they are logged. Add a `forecasts` dump to the bot's gate log; this is read-only for research.
3. Mixstars-style midday/weekend short tilt, and 2Good-style trailing-14-day level: small teams, low PnL. Not worth testing over the already-FAILED hbs and level rules.

## Files
- `decode_ext.py` writes `out/q.parquet` (team × day × hour position)
- `fit.py` writes `out/fit.csv`, `out/trees.txt`, `out/feat.parquet` and `out/panel.parquet`
- `bt_m010.py` writes `out/bt/*.csv`
