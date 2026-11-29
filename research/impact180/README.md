# impact180: how hard prices move against positions at 60 MW, projected to 180 MW

Written 2026-11-29 ~01:00 UTC, before the 180 MW phase (03:00 UTC). Read-only research. No `bot/` change, no harness eval.

**Data**
- Live DA curves: `data/orders_decode/curves/`, 207 days, 2025-07-31..2026-02-22.
- Failover dashboard: `api/market/analysis?day=` for 430 days 2025-01-01..2026-03-06. Per hour it gives spread, DA, realised, our `net_energy_mwh` and `spread_components_eur_mwh`.
- Leaderboard: `api/agent/v1/teams?days=all`, 429 fully settled days, 239 at 20 MW and 190 at 60 MW.

**Scripts**
- `fetch.sh` downloads the inputs (GET only).
- `build.py` writes `out/hours.csv` and `out/days.csv`.
- `analyse.py` covers Q2, Q3 and the mis-scaling check, output in `out/analyse.txt`.
- `q1_curves.py` writes `out/q1.txt`.
- `q3_decoded.py` writes `out/q3_decoded.txt`.

Rerun: `IMPACT180_CACHE=$(research/impact180/fetch.sh | head -1)`, then run each `.venv/bin/python -I research/impact180/<script>.py` in the order above.

Main measured quantity: **rF, the fundamentals residual.** It is the spread minus the dashboard's linear fundamentals decomposition (`sf_harness/oracle_core.decompose_fundamentals`, i.e. −0.019…0.021 €/MWh per MW of realised − DA-view error). In zero-team history 2023–24, rF does not load on the components: wind +0.002 ± 0.006, load +0.006 ± 0.009, solar −0.002 ± 0.010. The coefficients are therefore right, and whatever team positions do to the price shows up in rF. Live rF has sd 13.3 in history, 15.7 at 20 MW and **21.6 at 60 MW**.

## TL;DR
1. **Mechanical DA impact is K_DA ≈ 0.007 €/MWh per MW.** It is the same at 60 and 180 MW (mean 0.0069 / 0.0070) and linear in size. The median is 0.002–0.003 and p90 is 0.018–0.019. It is slightly above 0.0087 in Aug 2025 only, and has been 0.005–0.007 since October.
2. **Each MW of team position moves the spread by about 0.027 €/MWh against that position.**
   - Other teams' decoded flow at 60 MW: −0.0274 ± 0.0012 pooled, −0.0242 ± 0.0015 with day FE, −0.0296 ± 0.0031 daily.
   - That is K_DA 0.007 + realised ≈ 0.02, which matches the imbalance-price physics value 0.028.
3. **The teammate's −0.184 is crowd impact, not self-impact.**
   - Other teams' flow is **6.3 MW per MW of ours** (corr +0.71, stable at 5.3–6.8 every month).
   - With others controlled, our own slope is **−0.035 ± 0.011** (day FE; −0.037 ± 0.010 pooled).
   - The decomposition −0.035 − 6.33 × 0.027 = −0.206 reproduces the naive −0.215.
4. **The crowd is big and works against the side we trade.**
   - When we sell, others net −418 MW/h. When we buy, +224 MW/h.
   - At 60 MW this costs us about 9 €/MWh on our side: sgn·rF = −11.9, sgn·fundamentals = +12.3, net sgn·spread = **+0.3 €/MWh**.
5. **Recommended self-impact K for 180 MW: 0.028, band 0.024–0.045.** It sits on the gate's top K value. Sizing at K = 0.028 gives q = 17.9·|Ŝ|, so the full 180 MW cap needs |Ŝ| ≥ 10.1 €/MWh. The current K = 0.0195 reaches the cap at 7.0. The crowd adds a shift that does not depend on our q (§3). That shift belongs in Ŝ, not in K.

## 1. Q1: mechanical DA impact on the live curves (`q1_curves.py`, `out/q1.txt`)
Method:
- Add a price-taker buy or sell of X MW to each released live curve with `bot.impact.impact_taker`.
- K = (Δp_buy − Δp_sell)/(2X). The curves still contain every team's orders, ours included. X is therefore added on top of today's crowd and our 60 MW book.
- 4,968 hours.

K in €/MWh per MW, mean / median / p90:

| hours | K60 | K180 | K540 (3×180) | K900 (5×180) |
|---|---|---|---|---|
| all | 0.0069 / 0.0021 / 0.0178 | **0.0070 / 0.0028 / 0.0188** | 0.0070 / 0.0032 / 0.0212 | 0.0070 / 0.0033 / 0.0182 |
| UTC 00-02 | 0.0065 / 0.0018 / 0.0177 | 0.0070 / 0.0023 / 0.0244 | 0.0071 / 0.0027 / 0.0216 | 0.0072 / 0.0027 / 0.0204 |
| UTC 03-05 | 0.0069 / 0.0018 / 0.0155 | 0.0068 / 0.0022 / 0.0183 | 0.0067 / 0.0026 / 0.0220 | 0.0068 / 0.0026 / 0.0194 |
| UTC 06-09 | 0.0076 / 0.0026 / 0.0179 | 0.0075 / 0.0033 / 0.0171 | 0.0072 / 0.0034 / 0.0207 | 0.0072 / 0.0035 / 0.0181 |
| UTC 10-15 | 0.0064 / 0.0015 / 0.0167 | 0.0067 / 0.0024 / 0.0197 | 0.0066 / 0.0028 / 0.0219 | 0.0067 / 0.0028 / 0.0191 |
| UTC 16-19 | 0.0079 / 0.0032 / 0.0200 | 0.0081 / 0.0044 / 0.0203 | 0.0081 / 0.0043 / 0.0215 | 0.0078 / 0.0043 / 0.0179 |
| UTC 20-23 | 0.0064 / 0.0026 / 0.0152 | 0.0064 / 0.0031 / 0.0152 | 0.0065 / 0.0035 / 0.0168 | 0.0067 / 0.0036 / 0.0161 |
| DA low (< 63) | 0.0057 / 0.0010 / 0.0125 | 0.0060 / 0.0015 / 0.0217 | 0.0059 / 0.0020 / 0.0211 | 0.0060 / 0.0020 / 0.0213 |
| DA high (> 98) | 0.0082 / 0.0034 / 0.0214 | 0.0081 / 0.0044 / 0.0181 | 0.0081 / 0.0042 / 0.0222 | 0.0080 / 0.0044 / 0.0210 |

By month (mean K180):

| Aug 25 | Sep | Oct | Nov | Dec | Jan 26 | Feb |
|---|---|---|---|---|---|---|
| 0.0102 | 0.0079 | 0.0065 | 0.0055 | 0.0069 | 0.0055 | 0.0067 |

Our own 180 MW market order would move DA by mean 1.27 €/MWh (median 0.51, p90 3.4, p99 10). Over the day, K180 has median 0.0063 and p10–p90 0.0036–0.0114. Day-to-day autocorrelation is 0.34.

Against the gate Ks:
- **The DA part alone is 0.007, below 0.0087.** The lowest gate K overstates DA impact by about 25 %.
- 0.02 and 0.028 can only be justified by the realised (imbalance) part, which §2–3 measure.
- The hour type moves K by ±15 % and the DA level by ±20 %. A constant K is fine.

The numbers agree with `research/sf_r2_k1` (q-weighted own K 0.0069, latest window 0.0054) and with `research/own_impact` (0.0084).

## 2. Q2: the crowd at 60 MW (`analyse.py`, `out/analyse.txt`)
A team counts as "full buy" or "full sell" on a day if its published day PnL equals that day's `full_buy_eur` or `full_sell_eur` within 1 %. We are excluded.

| | 20 MW (239 d) | 60 MW (190 d) |
|---|---|---|
| full teams per day (mean) | 3.12 | 2.02 |
| days with ≥ 3 on one side / ≥ 5 | 44 % / 26 % | 29 % / 13 % |
| mean N on those days | 5.6 | 4.9 |
| mean / p90 / max \|Fc\| = \|n_buy − n_sell\|·cap, MW/h | 56 / 140 / 280 | **111 / 300 / 660** |
| we were full ourselves | 7 % | 4 % |

- **Full-team flow doubled from 20 to 60 MW, it did not triple.** Fewer teams go full, but each one is 3× bigger. The last 60 and last 30 days look the same: |Fc| 123 / 102, heavy-day share 33 % / 27 %.
- **Projection to 180 MW,** assuming the same teams go full at 3× size: mean |Fc| ≈ 330 MW/h, p90 ≈ 900 MW/h. On a heavy day that is 5 × 180 = 900 MW.
- Full teams are only part of the crowd. The decoded flow of all other teams (§3) has sd 457 MW/h at 60 MW. Projected at 180 MW, that is 450 MW/h if teams keep their size and about 1.4 GW/h if they all scale.

**Did the spread move against the crowd relative to fundamentals? Yes, and roughly in proportion to MW.**

| | 20 MW | 60 MW |
|---|---|---|
| rF on heavy-sell days (≥ 3) vs others | +5.2 vs −0.4 (n = 87) | **+17.3 vs −5.2** (n = 24) |
| rF on heavy-buy days (≥ 3) vs others | −3.0 vs +2.0 (n = 18) | **−18.2 vs +0.8** (n = 31) |
| rF per full-sell team (+ = spread up) | +0.94 ± 0.20 | **+3.75 ± 0.50** |
| rF per full-buy team | −0.93 ± 0.37 | **−3.08 ± 0.49** |
| daily slope rF ~ Fc, bare / + fundamentals components | −0.047 / −0.049 | −0.057 / −0.055 |
| + our own net as a control | −0.026 ± 0.007 | **−0.035 ± 0.006** |

- The effect per team rose 3.3–4× when the cap rose 3×. A confound fixed in EUR would have kept it flat.
- **Per MW the effect is stable,** 0.047 → 0.051–0.063. That fits an impact that is linear in MW.
- On heavy days the spread still went the crowd's way in raw terms: −10.8 on sell days. But the fundamentals implied about −28, and rF took back about 60 % of that.
- With our own net controlled, the slope is −0.03 per MW of full-team flow. That matches physics (0.028), with the rest coming from correlated partial flow.

## 3. Q3: is the −0.184 impact, or our model's overconfidence/selection?
Reproduction (hourly, rF ~ our net in €/MWh per MW):

| | 20 MW | 60 MW |
|---|---|---|
| pooled | −0.153 ± 0.023 | **−0.221 ± 0.011** (teammate: −0.184) |
| + hour FE | −0.149 | −0.216 |
| + day FE | −0.080 | −0.163 |
| + fundamentals components | −0.150 | −0.207 |
| + full-team crowd Fc | −0.115 | −0.166 |
| sign + MW, day FE (60 MW: partial fills separate the two) | ill-posed (fill is 0 or 20) | sign −6.0 ± 1.0 €/MWh, MW **−0.046 ± 0.021** |
| placebo: same hour tomorrow / yesterday, joint with today | lead +0.04, lag −0.05 | lead −0.006, lag −0.022 |
| raw spread instead of rF | +0.34 (skill) | +0.013 (no edge) |

**Separation (`q3_decoded.py`, `out/q3_decoded.txt`).**
- The decoder (`research/orders_decode`) recovers every team's orders from the released curves. Others = decoded team net minus our logged net, per hour.
- Physics treats every MW of position the same way. If our slope is far above the others', the excess is selection.

| 60 MW, 179 d, 4,157 h | our net | others' decoded net |
|---|---|---|
| pooled + components | **−0.037 ± 0.010** | **−0.0274 ± 0.0012** |
| day FE + components | **−0.035 ± 0.011** | **−0.0242 ± 0.0015** |
| daily + components | −0.042 ± 0.029 | −0.0296 ± 0.0031 |

- others ~ our net: **6.3 MW per MW** (corr +0.71). By month it is 6.2 / 6.0 / 6.1 / 5.3 / 6.5 / 6.5 / 6.5 / 6.8, so the crowd sits on our side all the time.
- When we sell, others are at −418 MW/h and rF is +9.1. When we buy, others are at +224 and rF is −13.8.
- **Decomposition:** −0.035 (own) − 6.33 × 0.027 (crowd that comes with our MW) = −0.206, against −0.215 observed.

**Verdict for Q3.** About 83 % of the slope is the crowd's impact. The crowd trades the same side as us, so their flow loads on our MW.
- The own part is −0.035 ± 0.011. That fits the physics value 0.028 and the K_DA 0.007 + K_real 0.02 split from `research/live_impact.md`.
- The placebos do not support pure model overconfidence or level-selection as the main cause. Tomorrow's position has no effect once today's is included, and the effect survives day FE.
- But part of it is our model's failure to see the crowd: Ŝ comes from zero-team history and cannot know that the residual on our side is −9 to −14 €/MWh.
- At 20 MW the same split is not possible: positions are 0 or the cap, and the decoded curves start at 07-31. The −0.12/−0.15 there fits the same mechanism with a smaller crowd.

## 4. What it means at 180 MW

**Self-impact K: 0.028**, band 0.024–0.045.
- DA part: 0.007. All MW together: 0.024–0.030. Our own measured MW: 0.035 ± 0.011 (90 % ≈ 0.017–0.053).
- Decoder attenuation (it misses buys at the 1200 cap) biases the others' slope toward 0. The truth is therefore at or slightly above 0.027.

Sizing q = |Ŝ|/(2K), with the full 180 MW cap at |Ŝ| = 360·K:

| K | q per €/MWh of \|Ŝ\| | full 180 MW from \|Ŝ\| ≥ | note |
|---|---|---|---|
| 0.0087 | 57 | 3.1 | DA only; too low (realised part exists) |
| 0.0195 (current K_REAL in sizing) | 25.6 | 7.0 | below measured total |
| 0.02 | 25 | 7.2 | gate mid |
| **0.028** | **17.9** | **10.1** | recommended |
| 0.035 | 14.3 | 12.6 | own-MW point estimate |
| 0.045 | 11.1 | 16.2 | upper band |

**What a wrong K costs in unsaturated hours (q below the cap):**
- Sizing at 0.0195 when the true K is 0.028 gives 81 % of the optimal edge.
- Sizing at 0.028 when the true K is 0.02 gives 92 %.
- The penalty for a wrong K is asymmetric and favours the higher K.
- Earlier engine tests found PnL flat in K between 0.0195 and 0.027 (`research/own_impact`, `research/sf_r2_k1`). The difference is a few hundred €/day. It is a small lever next to the crowd term below.

**Crowd term (bigger than self-impact, and not a K):**
- When we trade, the rest of the market sits on our side with about 320 MW/h at 60 MW. At 0.027 €/MWh/MW, that shifts the spread by **about −9 €/MWh against our side**, whatever our size. It already cancels our fundamentals edge at 60 MW (sgn·spread +0.3 €/MWh).
- At 180 MW the shift is −9 €/MWh if others keep their 60 MW volumes and up to about **−26 €/MWh if they scale 3×**.
- The impact-optimal size with an aligned crowd W is q* = (|Ŝ| − K·W)/(2K). With W = 320 and K = 0.028 we should trade only when |Ŝ| > 9, and reach the full cap at |Ŝ| ≥ 19. With W = 960 we should trade only when |Ŝ| > 27.
- This is the `Ŝ_adj = Ŝ − kk·F̂` form from `research/crowd180`. It was KILLed there because the full-team cluster did not scale. The aligned *decoded* flow is the bigger quantity, and it was not tested there.

**Not a ship decision.** Changing K or adding a crowd adjustment has to pass the Evaluation gate in AGENTS.md: fresh live t ≥ 2.5 re-cleared with `bot/impact.clear_with_order`, history not negative, all three Ks, drop the top 5 days, monthly counts. What this report gives is the K to gate with (0.028) and a number to watch in the first 180 MW hours: the ratio of others' decoded flow to ours, and sgn·rF on our side.

## Caveats
- The fundamentals residual uses the dashboard's fixed linear coefficients. In live they load negatively on the components (wind −0.11 at 60 MW). Every regression above adds the components as controls, and the results barely move.
- The full-team count uses a 1 % PnL match. Teams that are full on 23 hours, or that use limits, are missed, which is why the per-MW coefficient on Fc (0.05) is above physics.
- Decoded team flow is heuristic. It drops 'ambig' steps and cannot see buys at the 1200 cap. Its sd of 457 MW/h may include mis-decoded thermal steps, but those would not correlate with our side at 0.7 in every month.
- Our partial fills (the MW variation at 60 MW) depend on where DA clears against our limits, so the sign + MW split is not clean. The decoded-flow split is the main evidence.
- The projections to 180 MW are linear extrapolations of 3×. Nobody has observed team behaviour at 180 MW yet.
- Nov 2025 shows `max_buy_mw_per_product` = 20 on most days in `market/analysis`. The era split follows that field (hourly) or `cap_mw` (daily).
- Our order logs beyond 2025-09-17 are not on this host. Our net comes from `market/analysis` `net_energy_mwh` (96.5 % of hours).
