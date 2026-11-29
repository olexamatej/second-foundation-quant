# r2verify R2V5: open search for an R2 rule (re-clear, walk-forward)

Status: DONE. 28 runs per cap: 22 candidate variants and 6 controls. Raw output is in `r2v_R2V5/search_cap*.txt` and `followup_cap*.txt`.

## Headline: paired daily Δ vs live H13, REPLAY, K_self 0.0195, 253 days 2025-07-31..2026-04-25

HAC t uses Newey-West. Blocks: Aug–Oct / Nov–Jan / Feb–Apr, mean €/day. "fl" = share of hours where the variant flips sign vs Ŝ. Baseline re-cleared: **60 MW +3460/d**; **180 MW +4117/d** (+6685 at K 0.0087, +2095 at K 0.028).

| variant | fl | 60: €/d | 60: t | 60: ex5 | 60: blocks | 180: €/d | 180: t | 180: ex5 | 180: blocks |
|---|---|---|---|---|---|---|---|---|---|
| a1 sign(ry12)·\|Ŝ\| (copy D-1 morning sign) | .35 | −5535 | −2.15 | −1872k | −/−/− | −14976 | −2.14 | −5114k | −/−/− |
| a2 Ŝ := ry12 | .35 | −5502 | −2.02 | −1888k | −/−/− | −17552 | −2.27 | −5836k | −/−/− |
| a3 WF spread~Ŝ+ry12 | .28 | −1102 | −0.62 | −769k | −/−/− | −894 | −0.20 | −1427k | +/+/− |
| a4 sign(leaders D-2)·\|Ŝ\| | .20 | −245 | −0.12 | −610k | +/−/− | −1041 | −0.19 | −1813k | +/−/− |
| a5 WF spread~Ŝ+leaders D-2 | .29 | −2685 | −1.51 | −1142k | +/−/− | −3539 | −0.81 | −2021k | +/−/− |
| a6 Ŝ/2 when sign(Ŝ)≠sign(ry12) | 0 | −196 | −0.76 | −100k | +/−/− | −394 | −0.39 | −322k | +/−/− |
| b1 WF spread~Ŝ+net_l1+net_dm1 | .26 | −838 | −0.47 | −674k | −/−/− | −511 | −0.12 | −1300k | −/+/− |
| b2 WF spread~Ŝ+crowd_dm1 | .26 | −595 | −0.33 | −615k | −/+/− | −400 | −0.09 | −1267k | −/+/− |
| **b3 Ŝ/2 when lag-1 crowd (D-1 day mean) agrees with Ŝ** | 0 | **+190** | +0.55 | −34k | **+/+/+** | **+1837** | **+1.56** | **+162k** | **+/+/+** |
| b4 WF spread~Ŝ+krejzac crowd D-2 | .29 | −2407 | −1.44 | −1070k | −/−/− | −2504 | −0.58 | −1768k | +/−/− |
| c1 WF spread~s_v2r+drift+thermal | .33 | +305 | +0.14 | −465k | +/+/− | +1492 | +0.26 | −1036k | +/+/− |
| c2 WF spread~s_v2+s_v2r+drift+thermal | .33 | −238 | −0.11 | −612k | +/+/− | −129 | −0.02 | −1515k | +/+/− |
| c3 WF c1 without intercept | .25 | +377 | +0.25 | −244k | −/+/− | +1845 | +0.46 | −429k | −/+/− |
| d1 WF spread~Ŝ+Δresload fc | .24 | −986 | −0.61 | −627k | +/−/− | −1584 | −0.37 | −1477k | +/−/− |
| d2 WF spread~Δresload fc alone | .41 | −2871 | −1.11 | −1353k | −/−/− | −6529 | −1.01 | −3288k | −/−/− |
| d3 WF spread~Ŝ+Δresload(day)+ry12 | .28 | −2425 | −1.32 | −1021k | +/−/− | −4994 | −1.00 | −2414k | +/−/− |
| e1 WF kitchen sink (ridge) | .41 | −6017 | −2.72 | −2007k | −/−/− | −15233 | −2.48 | −5237k | −/−/− |

Signs agree at K 0.0087 and K 0.028 in every row except the near-zero ones (see `r2v_R2V5/search_cap*.txt`, `results_cap*.csv`).

### Reading
- **(a) Copying leaders / the D-1 morning sign is strongly negative**, t ≈ −2.1 at both caps and in all blocks. The 66–76 % agreement between leaders and the D-1 morning sign is contemporaneous: leaders trade D on information the D-1 morning spread shares. Persistence of ry12 into D is not a usable signal, and the WF slope on ry12 is ≈ 0.00–0.01 (−0.09 by April). The leader position itself is only gate-legal at D-2, and it is available on just ~45 % of days (`implied_avg_mw` coverage). Where it exists, its sign agrees with ry12 only 50 % of the time. Its D-2 coefficient flips sign between refits. Nothing there.
- **(b) Lag-1 crowd as a regression input: nothing**, with coefficients ≈ 0. As a **sizing gate (b3)** it is the only variant positive in every block at both caps. The follow-up below checks whether this is plain size reduction.
- **(c) Re-fitting Ŝ component weights on R2:** OLS gives slope ~0.25–0.3 on s_v2r plus a large long intercept (+14 → +3 €/MWh, decaying). The intercept flips 25–33 % of hours to long. That wins in Aug–Jan and loses in Feb–Apr, the same pattern as sf_r5_nh CTL. It is a long-bias bet, t < 0.5.
- **(d) Δ residual-load forecast vs D-1** has a positive in-sample slope that decays to ≈ 0 by April. Out of sample it is negative in 2/3 blocks.
- **e1 kitchen sink** gives −6.0k/d, t −2.7: overfitting the WF fit costs real money.

## Setup (REPLAY)
- Engine: `research/sf_r5_nh/out/hours_base.pkl`. Each hour is the live curve with our logged orders stripped, plus the anchor d, the realised price and net_act. The window is 2025-07-31..2026-04-25, hours 06–23 UTC, 252 days. Each variant changes only the Ŝ fed into the H13 ladder (`bot.strategy_v2rs.ladder`). Clearing uses `bot._v2_backtest.clear_book`. Own impact is realised − K·(n_alt − n_act) with K ∈ {0.0087, **0.0195**, 0.028}.
- Baseline: the live traded Ŝ (`s_final`, matching the traded book), H13 at the same cap. 180 MW uses the same curves with the ladder at cap 180. The K_self term is taken against the 60 MW actual fill.
- Gate-legal inputs, with the gate at D-1 12:00 UTC:
  - Ŝ components (`shat_full`);
  - ry12, the mean spread over D-1 hours 00..11;
  - the decoded crowd net of D-1. The D-1 curve is released while round D is open (`sf_r5_nh/latency_probe.py`).
  - the median-forecaster outlook for D and D-1, giving Δ residual-load forecast;
  - krejzac team days **through D-2 only**. D-1 is not settled at the gate. Leaders = top-5 by cumulative PnL through D-2, walk-forward, excluding us.
- Walk-forward: every fitted variant is an expanding OLS of spread ~ features, refit on the 1st of each month using days before that month only. August 2025 is warm-up, and fitted variants trade the baseline there (Δ = 0).
- Blocks: Aug–Oct 2025, Nov 2025–Jan 2026, Feb–Apr 25 2026. There is no May–Jun block, because the logged books and Ŝ in the engine end on 04-25.
- Script: `research/deep_audit/r2v_R2V5/search.py`. Outputs: `results_cap60.csv`, `results_cap180.csv`.

## Follow-up: is b3 crowd information or just smaller size? (REPLAY, K 0.0195, `followup.py`)

| variant | 60: €/d | t | ex5 | blocks | 180: €/d | t | ex5 | blocks |
|---|---|---|---|---|---|---|---|---|
| **b3** Ŝ/2 if crowd_dm1 agrees (58 % of hours) | +190 | +0.55 | −34k | +403/+33/+111 | +1837 | +1.56 | +162k | +2220/+1210/+2064 |
| b3 ×0.75 if agrees | +14 | +0.09 | −32k | +/+/− | +418 | +0.85 | −9k | +/+/− |
| b3 ×0 (skip) if agrees | −897 | −0.55 | −645k | −/−/− | +473 | +0.11 | −1094k | −/+/− |
| b3 with hour-level crowd_l1 | +154 | +0.47 | −39k | +/+/+ | +1372 | +1.23 | +49k | +/+/+ |
| b3 with net_dm1 (crowd incl. us) | +163 | +0.46 | −40k | +/−/+ | +1867 | +1.53 | +159k | +/+/+ |
| b3 only when \|crowd_dm1\| > median | +126 | +0.51 | −42k | +/+/+ | +945 | +1.13 | −52k | +/+/+ |
| CTL Ŝ/2 when crowd DISagrees | −296 | −1.36 | −147k | −/−/− | −753 | −0.76 | −452k | −/+/− |
| CTL Ŝ/2 every hour | −106 | −0.31 | −119k | −/+/− | +1084 | +0.94 | −23k | +/+/+ |
| CTL Ŝ/2 on random 58 % of days (3 seeds) | −69 / −362 / −98 | −0.3 / −1.6 / −0.4 | | | +842 / −57 / +438 | +0.9 / −0.1 / +0.5 | | |

- **At 60 MW**, halving in general loses: all-hours −106, random days −69..−362, and halving on crowd-disagree −296. Halving on crowd-agree gains +190. The crowd-specific contrast, b3 minus the disagree control, is ≈ +490 €/d and has the same sign in all three blocks. The level is tiny (+48k over 253 days, t 0.55), and ex5 is negative.
- **At 180 MW**, about half of b3's +1.84k/d is plain size reduction: halving every hour gives +1.08k/d, consistent with the size-k findings in `research/crowd180`. The crowd-specific excess over random/all-hours halving is ≈ +0.75–1.0k/d. That is not separately significant.
- The neighbours (hour-level crowd, crowd incl. us, |crowd|>median) keep the sign in every block at 180. The ×0.75 and skip versions are weaker or inconsistent, so the effect is not monotone in the cut size.
- Mechanism reading: when yesterday's crowd leaned our way, today's fills are more crowded (the persistence of net), so the marginal MW earns less. This matches the indirect-only crowd-tax evidence. It is a sizing effect, not a direction signal: every direction-changing variant (flips > 0) failed.

## Tiers
- **R2-only primary (t ≥ 2, same sign ≥ 3/4 blocks):** no variant passes. Best is b3: t 0.55 at 60 MW and t 1.56 at 180 MW, sign 3/3 at both.
- **Tier A / Tier B:** not computable for b3. History (2023–24) has no crowd, so the gate is undefined there. Live = R2 replay, z cannot be formed. No other variant has a positive R2 t worth tiering.
- **Multiple testing:** 22 candidate variants and 6 controls per cap. A Bonferroni 5 % on 22 needs |t| ≳ 2.8. The only |t| > 2 results are negative: a1, a2 and e1, which confirm that copying the D-1 sign and the kitchen-sink refit hurt.
- **Negative findings that are robust:** do NOT copy the D-1 morning sign or the leaders (−5.5k/d at 60, −15k/d at 180, t ≈ −2.1, all blocks). Do NOT re-fit Ŝ with an intercept on R2: that is a long-bias bet that loses Feb–Apr.

## Verdicts
- a (copy leaders / D-1 sign, blends): NOTHING (robustly harmful as a sign rule)
- b3 (Ŝ/2 when D-1 decoded crowd day-mean agrees with sign Ŝ): SHADOW. Log the gate and re-test on May–Jun 2026 and the first 180 MW days. At 180 MW, compare it against plain size-k, not against H13.
- b1/b2/b4 (crowd as regression input): NOTHING
- c (WF refit of Ŝ component weights on R2): NOTHING
- d (Δ residual-load forecast sign rules): NOTHING

VERDICT: a NOTHING | b3 SHADOW | b1/b2/b4 NOTHING | c NOTHING | d NOTHING
