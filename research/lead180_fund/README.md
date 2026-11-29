# lead180_fund: do the 180 MW leaders trade a fundamental signal we lack?

Research only. GETs to the VM agent API (sequential, cached under `data/lead180_fund/`) and the krejzac mirror. No game API, no SSH, no change to `bot/`.

## Data
- `rounds/r3/analysis` (2472 hourly rows, 2026-11-23..2027-03-05, 102 settled days). `rounds/r2/analysis` in monthly chunks (the full-window request failed with `disk I/O error`): 480 days, 2025-07-31..2026-11-22.
- Team day PnL comes from `data/krejzac/days` (refreshed). Our gate Ŝ comes from `runs/live/shat_final.jsonl` (2026-06-29 onward) plus `data/shat_full.parquet` `s_final` (to 2026-02-17). That gives 349 r2 days and 101 r3 days with Ŝ.
- Archive 2023-24 (`prices_hourly`, which holds the gate forecasts and announced thermal) is used for crowd-free sign checks.

## Gate-legal features (D-1 12:00)
Per hour: the 4 providers per tech, the DA view (fixed DA weights), announced thermal, and our Ŝ and D̂.
- `tech_devk = c_tech·(provider_k − da_view)`: the spread implied if provider k were right.
- `fund_deveq`: the same for the equal-weight provider mean, summed over wind+solar+load. It is exactly −`diagnostic_nowcast` (forecaster_deviation_v1).
- `skw_dev`: provider-skill weights ∝ 1/MSE over the trailing 28 settled days, lagged 2 days.
- Day levels: `thermal_ann`, `resid_load` = load − wind − solar, `net_margin` = thermal − resid_load, `solar_lvl`, `wind_lvl`, `wind_share`, and the provider spreads (`*_sd`).

## Method
1. **Team loadings** (`explain.py`, `xsec.py`). Day PnL_d = Σ_h q_h s_h. With a day position q_d = a + b·z(x_d), PnL_d ≈ a·S_d + b·z_d·S_d, where S_d is the day sum of spreads. So PnL is regressed on [1, S, |S|, z(Ŝ)·S, z(x)·S]. The |S| term absorbs pure day-direction skill: a placebo oracle team loads 0 on every x. b is in MW per SD of x. HC1 t-stats. Validation: our own loading on Ŝ is +27 MW/SD with t 11.4.
2. **Predictive power** (`predict.py`). The slope of the day-mean spread on z(x), with within-month variants and hourly correlations. Eras: hist23, hist24, r2 2025H2, r2 2026, r3, plus winter subsets.
3. **Proxy** (`proxy.py`). q = sign(Ŝ′)·min(180, β|Ŝ′|/2K) with β 0.05 and K 0.0195, and PnL = q·s − K·q². The comparison is paired daily against Ŝ′ = Ŝ, and the gammas are fixed a priori. r2 is used as "hist": the r2 spreads re-scored at cap 180, not the real 60 MW book. r3 is "live". A second r3 variant adds the delta on top of our actual logged hourly net from `pnl.jsonl`. Caveat: this is a linear proxy only, with no crowd re-clear. At 180 MW the field impact is cap-scaled, so the r3 numbers are optimistic for any change that adds size.

## Results

### 1. The r3 leaderboard is mostly noise; r2's was not (`out_noise.txt`)
Over 81 days (to 2027-02-11), no team has |t| > 1 on mean daily PnL except the bottom two: Shift Happens t 0.8, Mixstars 1.0, Meow 0.8, Pastikari 0.1. Daily SD is 35–140k against means of 1–7k. In r2 the leaders had t 3–4: Gaians 3.5, fritezovane 3.4, EQF 2.9.

Rank correlations:
- r2 PnL vs r3 PnL: −0.08.
- r3 first half vs second half: **−0.04**.

At 180 MW, 81 days do not separate skill from luck. That is the main reason the r2 leaders are not the r3 leaders.

### 2. What changed fundamentally: the Ŝ consensus tilt stopped paying as the field doubled it (`out_field_fd.txt`, `out_attrib.txt`)

| period | field loading on z(Ŝ) | tilt return of Ŝ, EUR/d per MW/SD (t) | field loading on fund_deveq | tilt return (t) |
|---|---|---|---|---|
| r2 2025H2 | 14.3 MW (24 % of cap) | +69 (1.1) | 5.3 | **+163 (2.8)** |
| r2 2026 | 16.2 MW (27 %) | +34 (0.6) | 2.3 | +50 (0.8) |
| r3 | **31.7 MW** | **−67 (−0.7)** | **18.5** | +22 (0.2) |

Every team's Ŝ-loading roughly doubled from r2 to r3 (median ratio 2.06). The r2 leaders were the heaviest Ŝ-loaders (EQF 28, Gaians 24, us 32 MW/SD), and in r2 the Ŝ loading correlated +0.27 with team PnL across teams. In r3 the same tilt returns −67/d, by month: Nov −1064, Dec +256, Jan −28, Feb −176.

### 3. Leaders' direction beyond our Ŝ (r3, robust loadings, MW/SD, t)
- **Shift Happens** (#1): the largest Ŝ loading (+56). It trades **against** the equal-weight/forecaster-deviation signal (fund_deveq −26, t −3.6, i.e. it follows the DA-weighted view). It also loads resid_load +20 (t 2.9), D̂ +21 (t 3.1) and load_dev4 +17 (t 1.8).
- **Mixstars**: thermal_ann +13 (t 2.5), resid_load +12 (t 2.2), load_dev4 +12 (t 2.2), solar_deveq +9 (t 2.4). Its Ŝ loading is lower (+32).
- **Meow**: wind provider 4 deviation +14 (t 4.1), fund_deveq +11 (t 2.3), load_dev3 +9 (t 3.1). It has the smallest Ŝ loading among the leaders (+22).
- **Pastikari**: **thermal_ann +64 (t 5.8)**, fund_deveq +30 (t 2.3), load_sd +27.
- LEAD4 average beyond Ŝ: **thermal_ann +20 (t 4.7)**, load_dev4 +11 (t 2.2), resid_load +9 (t 2.3). The field (mean of 21 teams) shows thermal +9 (t 3.3), solar_lvl −9.5 (t −3.9) and load_dev2 −7 (t −3.3).
- We load −4 on thermal (t −2.5) and −5.6 on wind_dev3 (t −4.1). Beyond Ŝ we carry no other fundamental tilt.
- Across all 21 teams, r3 PnL correlates with the resid_load loading at +0.42, with the Ŝ loading at +0.28 and with the fund_deveq loading at −0.31. No loading explains the cross-section strongly.

**Best single explainer of leaders' direction beyond Ŝ: announced thermal availability (thermal_ann).** It is gate-legal and is the only r3 feature that predicts the day-mean spread: +9.2 EUR/MWh per SD, t 2.4, hourly corr +0.16. **It is not a stable edge:**
- hist23 +0.4 (t 0.2), hist24 −2.6 (t −1.4), r2 +1.75 (t 0.9).
- All three winter subsets are negative: hist23w −2.4, hist24w −4.8, r2 winter −4.0 (t −1.4).
- In r3 it works through the wind error, corr(thermal_ann, wind_ex) = +0.40. That correlation is about 0 in every other era, so it is an r3 coincidence.

### 4. Proxy tests (`out_proxy.txt`)
Base proxy: r2 +2336 €/d, r3 −1624 €/d.

| cand | rule | r2 Δ €/d (t) [2025 / 2026 t] | r3 Δ €/d (t) | r3 ex-top-5 | r3 logged-book Δ (t) | verdict |
|---|---|---|---|---|---|---|
| FD_0.5 | Ŝ + 0.5·fund_deveq_h | +649 (2.15) [2.88 / 0.52] | −66 (−0.10) | −778 | −40 (−0.06) | KILL |
| FD_1.0 | Ŝ + 1.0·fund_deveq_h | +1242 (2.06) | −191 (−0.14) | −1614 | −139 | KILL |
| SKW_0.5 | Ŝ + 0.5·skill-weighted dev | +787 (2.55) [3.02 / 0.89] | −101 (−0.14) | −994 | −76 | KILL |
| SKW_1.0 | Ŝ + 1.0·skill-weighted dev | +1516 (2.46) | −262 (−0.18) | −2045 | −212 | KILL |
| WDEV4_0.5 | Ŝ + 0.5·wind_dev4_h (post-hoc, Meow) | +1414 (2.29) [2.20 / 1.26] | +554 (0.34), Jan only (+3744) | −1381 | +600 (0.37) | PROMISING at most; ex5 < 0 |
| TH_+3 | Ŝ + 3·z(thermal_ann) | +76 (0.35) | +321 (1.18) | −15 | +314 (1.16) | KILL (hist/winter sign negative) |
| LD4_0.5 | Ŝ + 0.5·load_dev4_h | −577 (−2.23) | +481 (0.67) | −256 | +484 | KILL (sign flip) |
| RL_+3 | Ŝ + 3·z(resid_load) | −28 (−0.13) | −160 (−0.45) | −603 | −163 | KILL |
| SOL_−3 | Ŝ − 3·z(solar_lvl) | +191 (0.77) | −31 (−0.10) | −406 | −38 | KILL |
| NM_−3 | Ŝ − 3·z(net_margin) | −66 (−0.37) | −309 (−0.88) | −702 | −308 | KILL |

Nothing passes Tier A or Tier B.

The provider-consensus family (FD, SKW, wind_dev4) carries real r2-2025 information (t ≈ 3). It decays in 2026 (t 0.5–0.9) and is null in r3. Meanwhile the field's loading on fund_deveq went from 5 to 18.5 MW/SD: the signal is crowded at 180 MW.

## Conclusions
1. The r3 leaders are not explained by a fundamental signal we lack. At 81 days of 180 MW variance, no team's PnL is distinguishable from zero, and leaderboard ranks do not persist even half to half (−0.04).
2. Leaders do tilt beyond Ŝ: Pastikari and Mixstars on announced thermal, Shift Happens on resid_load/D̂ and against the forecaster-deviation nowcast, Meow on wind provider 4. Only thermal paid in r3, and it fails history and every winter subset.
3. The forecaster-deviation and provider-skill views are the only fundamental additions with a historical edge (r2 t 2.1–2.6). They are now crowded (field loading ×3.5) and null at 180 MW, so they do not justify a live change.
4. No live change is recommended. If anything is monitored, it is WDEV4 and TH on fresh 180 MW days, as pre-registered arms with the same gammas. Both need ex-top-5 > 0 before any proposal.

## Files
`build.py` (tables), `explain.py [r2|r3]` (loadings), `xsec.py` (21-team cross-section), `attrib.py` (multivariate attribution, which is noisy; read it for signs only), `predict.py` (era predictive tests), `proxy.py` (candidates). The `out_*.txt` files hold the outputs.
