# collect_C2: the 60 MW phase vs the 20 MW phase (data collection, no opinions except the last section)

Source: parent thread 17178ebb (and its grandparent fork 30f61a82), its children, and the READMEs under `research/`. Collected 2026-11-29 ~01:45 UTC, read-only.
Two clocks are used: **wall UTC** (11-28 / 11-29 2026, when the user and agents acted) and **game day** (2025-xx / 2026-xx, the simulated delivery day). Quotes are translated from Czech.
One game day ≈ 30 s wall. The 180 MW block is wall 03:00–07:00 UTC on 11-29 (per R6-180 README). R6-180 had not reported to the parent at collection time (its README and check.py exist and were read).

---

## 1. Timeline (wall UTC)

### 1a. Asks, conclusions, deploys, pushback

| UTC (11-28/29) | Who | Event |
|---|---|---|
| 23:17 | user | "WHAT'S HAPPENING in round 2? 60mw. we're dropping hard. reverse everything, compare our strategy and the others" |
| ~23:20 | agent | 60 MW round (game 08-02..09-03): aLLMonds +456k, gex +427k, Gaians +420k, Els +355k, us +121k (17th of 21), full-buy +476k. We: buy +280k, sell −128k. Market long in Aug (realised ≈ +11 €/MWh above DA, midday +25..39). |
| ~23:20 | agent | Recommends night-hours cut (night −143k at 60 MW). **Retracted** after 550-day check (night +3.1M, t 9.9, + in 18/18 months). |
| ~23:22 | deploy | **Wind-level correction OFF** (commit 6a4961d; first round game 09-21 OK). Reported as "history loss 261 €/day" (direction of the comparison not stated in the source I read); last 30 d would have been +29k (t 2.37), but +3.3k ex-top-5. |
| 23:24 | user | "ok turn it off. and give me fixes that really work and move us up. it's getting serious." |
| 23:25 | user | "launch agents on it dude, on everything, don't do it yourself. we parallelize" |
| ~23:28 | agent | Agent L (level) + Agent R (leaders) results; no deploy. Candidate "set 0 if full-day forecast disagrees with yesterday's morning": history −1.8M (t −4.9). |
| 23:30 | user | "dude I don't care about your 'was lucky' excuses, I want to fix our model from the data and deploy immediately" |
| 23:32 | user | "35 minutes no. I want the fix ASAP. fuck it? this is about pensions :DDD" |
| 23:32 | agent | Launches SF60 RT (refit), C (confidence sizing), F (fills). |
| 23:34 | deploy (outside git) | User "metju" turns **lag1 OFF directly on the VM** (`nolag1`). Later measured: −7.4k/day over 19 d vs +2.9k/day before. |
| 23:37 | user | "can you now look at the whole 60mw market and all features and analyze? what changed vs 20mw. what are the biggest changes" |
| 23:41 | user | "dude those people at the top are making a ton and we're way down. they must be doing something better. launch 6 fresh agents to try everything" → **SF60 A1–A6** (results 23:43–23:46, all nothing). |
| ~23:47 | agent | Proposes night 00–05 at 20 MW instead of 60 as a "bet". Not approved. Notes it chose the block after seeing data and had withdrawn the same idea 2 h earlier. |
| 23:50 / 23:52 | user | "so? what did we find? what do you want to deploy? and do you have fixes?" / "and is this legit fix? or? what does it add us? is it verified" → agent: no fix verified. |
| 23:52 | user | "so? do you have fixes that fix us? where is that retrain forecast running? progress? find the thread" → RT result: +257k, t 1.23, −27k ex-top-5. |
| 23:54 | user | asks whether the model is fundamentally weak / 6 hypotheses → **SF60 H1–H6** launched; all failed (23:57–23:59). |
| ~23:59 | ops | VM unreachable. User: "forget the VM. we're going all local." |
| 00:01 | ops | Local sf-bot runs `v2rs-kguard-nosolar-thermal-nuc`, lag1 ON, WIND_LEVEL False. |
| 00:03 | user | "BUT HOW DO THOSE TEAMS DO IT. IT MUST BE POSSIBLE. retrain? or something?" → **SF60 L** (decode leaders). |
| 00:09 | user | Questions whether the local gain is due to lag1 and whether H13 is tested. |
| 00:11 | user | "I want to get up fast; I want to stop the loss... you're telling me they just got lucky. I really don't buy that. I really want to know how we can match them... let's break this down" |
| 00:14 | user | "yes this. let's do a massive in-depth reverse of the market, the leaders, everything. on current data. ... I like how you broke the market into pieces, regimes/scenarios... let's dedicate lots of subagents to it." → **RE1–RE7** (results 00:17–00:26). |
| 00:24 | user | "btw don't we have maybe too aggressive / strict hypotheses? that we rob ourselves?" → agent proposes Tier A / Tier B. |
| 00:28 | user | "h13 deploy yes" + "this we don't do? wtf???" (about live forecasts not being stored) + K0 recompute + fetch latest data + keep monitoring tilt3/ev3. |
| **~00:29** | **DEPLOY** | **H13** (`v2rs-kguard-nosolar-thermal-nuc-h13`), commit fdf9756, hot-loaded from game 2026-01-26. Kill switch `SF_V2RS_WEAK_S=0`. Verified on 963 grid points vs research (6 min-tranche differences). pytest not run (missing in .venv). |
| 00:30–00:37 | agents | R2-K1/K2/FC/TL return. K0 unchanged (0.0195); tilt3 / ev3 / rs3 not deployed. |
| 00:37 | agent | Post-H13 (14 d): −158k (−11.3k/day) vs +2.8k/day before; loss is direction (04.02 −21k, 07.02 −36k, 08.02 −24k when short in long markets). H13 itself helped (+1.8k/day; rejected orders would have lost −25.6k). |
| 00:38 | user | yes to the Ŝ recompute → **R3-SH**. |
| 00:50 | user | "how to turn it off? we turned it on before for the SAME reason" (about the R3-SH "lag1 off" lead). Agent admitted the error, stopped R3-L1, "do not propose it again". |
| ~01:00 | agents | R4-CR and R4-BR return, contradicting each other on crowd impact. |
| 01:10 | user | "yes go. and fetch latest data. btw are we going primarily round 2? that's probably not what interests us?" → agent: 75–80% of remaining score is the 180 MW phase. → **R5-NH** (data to game 04-25). |
| 01:23 | user | "did you find anything? or?" Agent: the crowd is the cause of 60 MW losses (stated too strongly). |
| 01:24 | user | "wait what/ I don't understand now. and how sure are you of it" → agent: crowd = medium-high, 180 MW worse = low. |
| 01:26 | user | "and why can't we fix it now at 60MW? and is this what is fucking us? do you have it verified?" → agent: **not verified**; the 180 MW loss estimate is withdrawn. |
| 01:28 | user | "no okej. tak co td? mas nejake dobre zjiteni nebo ne" (do you have any good finding or not) → agent: nothing to deploy at 60 MW; H13 only. Suggests uncrowded provider signals + 180 MW prep. |
| 01:33 | user | "no takze fakt uz objketivne nemame jak to vylepsit?" (so we objectively have no way to improve it?) → agent: "No, not quite"; lists thermal upweight, provider signals, uncertainty sizing; "no big jump expected". |
| 01:34 | user | "pust" (go) → **R6-TH / PV / UN / 180** launched. |
| 01:38 | agent | R6-TH: KILL. |
| 01:39 | agent | R6-PV: KILL. R6-UN: KILL ("4th independent sizing failure"). |
| 01:42 | agent | R6-180 still running (kit + README written; not yet reported to the parent). |

### 1b. Live strategy states (as stated in the thread)

| Period | State |
|---|---|
| 20 MW phase, to game 07-30 | v2rs family, lag1 ON. |
| 60 MW from 07-31 (to 08-28) | wind-level ON + fuel-trailing (per RE gap table). |
| 08-29..09-20 | wind-level ON. |
| 09-21..10-08 | lag1 ON, wind-level OFF ("as today"). |
| 10-09..10-27 | **nolag1** (turned off on the VM by `metju`). Loss −7.4k/day. |
| 10-28 onward (local) | lag1 ON again; local bot ran faster through game days (jumped to 2025-12-10 in minutes). |
| from 2026-01-26 | H13 (aggressive half +10 € instead of +20 € when \|Ŝ\| < 13). |
| name at R6-180 read time | `v2rs-kguard-nosolar-thermal-nuc-h13-nonight` (NIGHT_OFF 00–05 UTC applies at every cap, per R6-180). |

---

## 2. Hypothesis / candidate table

**Eval mode legend:** `live-PnL` = actual logged PnL; `reclear` = re-clear of real team curves with our book stripped and re-inserted (accurate to 0.04 €/h at K 0.0195); `proxy` = q·spread − K·q² or similar fixed-price proxy; `hist` = 550-day bt.py / leaders60 engine (2023-07..2024-12, DA-curve re-clear + self-impact); `descr` = descriptive only.
t = paired daily t unless stated. "ex5" = result without the top-5 days.

### 2a. SF60 first round (23:20–23:46, 11-28)

| ID | Question | Window | Metric | Numbers | Verdict | Mode |
|---|---|---|---|---|---|---|
| Night cut | Cut hours 00–05 | 550 d hist; 60 MW live | PnL | hist night +3.1M (t 9.9, 18/18 months +); live 60 MW night −143k (later −182k t −2.3 83 d; −204k t −2.56, −299k ex5 at game 10-31) | Retracted; later re-proposed at 20 MW instead of 60 as a "bet"; never approved. Later deployed/reverted once (commit 6603dbe); current NAME has `nonight`. | hist + live proxy |
| Wind-level | Disable WIND_LEVEL | hist; last 30 d | PnL | hist −261 €/day if removed; last 30 d +29k (t 2.37), +3.3k ex5 | **Deployed OFF** (6a4961d) | hist + live |
| L (level) | 12 level / regime correction variants | hist 550 d; live 2025-01..09 (235 d) | Δ vs live | resid: −31..−556k hist (t −0.24..−1.15); raw −498..−1443k (t −1.8..−3.3); only window 07-31+ positive: best +281k (t 2.16), +33k ex5; −217k pre-07-31 | FAIL | hist + proxy |
| R (leaders) | Decode leaders; "set 0 if full-day forecast disagrees with D−1 morning" | hist | PnL | −1.8M (t −4.9) hist; −308k at 20 MW; +100k at 60 MW (−45k ex5) | Not deployed | hist |
| RT / refit / refit2 | Retrain v2r stack with live 2025 rows | 276 d live; walk-forward | Δ vs logged Ŝ | w1 +257k (t 1.23, −27k ex5; Jan–Jun −20k, Jul–Oct +277k); w3 +133k (t 0.41, −256k ex5). Gain concentrated in Aug. refit2: Jul+ hourly hit 0.481→0.49–0.50 | FAIL | proxy |
| Full retrain in fork | Same | – | t | 1.53 | FAIL | proxy |
| C (conf) | Confidence sizing | 235 d live + 550 hist | Δ | confd +6.5k (t 1.36, −1.3k ex5); confh −1.2k; coh0.3 −13.7k; coh0.5 −16.2k; cohlin −19.5k; asym0.5 −14.2k; asym0.75 −9.7k | FAIL (no thread final result seen; numbers from `sf60_conf/out_live.txt`) | proxy |
| Deadband | Cut \|Ŝ\|<T | 235 d live | Δ | db5z −45k (t −0.39); db10z −229k (t −1.16); only helps from 07-31 | FAIL | proxy |
| F (fills) | Passive vs aggressive half, 7 limit-price candidates | 54 d at 60 MW | €/MWh | Passive half +67.6k (2.62 €/MWh); aggressive +23.0k (0.66); aggressive-only hours −42.8k mostly sells; none of 7 passed; H13 best | None passed (H13 later passed Tier B) | live-PnL decomposition + reclear |
| W (weekend) | Sunday/weekend sizing | hist 550 d; live 235 d | Δ | sun05 hist −3.5k; sun0 hist −903k (t −3.3), live +153k (t 0.52, −306k ex5); wkd05 +5.9k hist, −16k live; wkd0 hist −2.19M (t −5.2). Since 09-04: weekdays +115k, weekends −251k (8 Sundays −236k) | FAIL (4 variants) | hist + proxy |

### 2b. SF60 A1–A6 (23:41–23:46)

| ID | Question | Numbers | Verdict | Mode |
|---|---|---|---|---|
| A1 | Leaders' hour-block exposure | Nothing deployable. Night 00–05 at 60 MW −182k (t −2.3, 83 d) vs +135k (t 2.7) at 20 MW | Nothing | live proxy |
| A2 | LightGBM sign model | alone −2.6M hist; mixed with Ŝ +0.2..+0.3M (t ≤ 0.7); live ≈ 0 | FAIL | hist |
| A3 | DA price / curve shape | −1.4..−5.4M hist (t −4.5..−10.8); nothing over Ŝ | FAIL | hist |
| A4 | Midday solar-error correction | hist +181..+488k (t 2.6–2.9); live ≈ 0 (t 0.0–0.3), −59..−159k ex5; relation flips by quarter (Q1 −0.27, Q2 +0.17, Q3 −0.15) | FAIL | hist + live proxy |
| A5 | Leader order style (whole-day single direction, concentrate in strongest hours) | −0.46..−5.4M hist; whole-day single direction at 60 MW market orders −2.26M (t −3.2); concentrate −2.2..−5.4M | FAIL | hist |
| A6 | Online expert weighting, 24 settings | −211k..−3956k hist, −331k..−1321k live; Ŝ earns 8.17M vs 2.46M best alternative (hist), 2.36M vs 0.90M (live) | FAIL | hist + live |

### 2c. SF60 H1–H6 (23:57–23:59)

| ID | Question | Numbers | Verdict | Mode |
|---|---|---|---|---|
| H1 | Persistence of wind/load forecast error | ex-post error corr with our loss: wind −0.65, load +0.39, solar −0.48; pre-gate predictability only 0.06–0.31; best t ≤ 0.73 hist, ≤ 0.79 live; negative ex5 | FAIL | simplified PnL (not bt.py) |
| H2 | Forecast revisions / provider disagreement | corr ≤ 0.03 hour / 0.04 day; shrink-on-disagreement hist +70k (t 2.48, +43k ex5), live −36k (t −1.30, −56k ex5) | FAIL | hist + live |
| H3 | Full-day direction model | big-move-day hit rate 44%→47% (leaders 67%); best hist t 1.91; live negative ex5 | FAIL | hist + live |
| H4 | Crowd price impact | other teams 1.7× larger positions; when teams buy, spread rises; crowd-adjusted forecast at 60 MW +206k (t 1.71, −9k ex5, 35 d); does not work at 20 MW | FAIL; seeded the crowd hypothesis | live proxy |
| H5 | Adaptive coefficients | live corr 0.12–0.13, fast learners 0.09; best hist t ≥ 2 variant +6k and flips live (t −1.1) | FAIL | hist + live |
| H6 | Night/weekend model | best night hist t 0.41 (−39k ex5); "ignore night forecast, use 30-night mean": live +148k (t 1.0), hist −832k (t −4.07); no full separate model built (20 min) | FAIL / incomplete | hist + live |
| **H13** | Aggressive half +10 € instead of +20 € when \|Ŝ\| < 13 | hist 550 d +94..+113 €/d (t 1.2–1.5, 12/18 months +, + ex5); live 158 d projected to 60 MW +294..310 €/d (t 1.9–2.0); actual 60 MW days (35 d) +561 €/d (t 1.46, −55 ex5); RE6 re-clear 120 d +426 €/d (t 2.41, +155 ex5), hist t 1.41; combined z ≈ 2.7 | **Tier B PASS → DEPLOYED 00:29**; best of 7 tried | hist + live proxy + reclear |
| lag1 on vs off | (earlier sf_r3, 9701ed9) | OFF hist −476k (t −1.80, ex5 −690k; weekends t −2.66); live 403 d OFF +175k (t 0.54) but −161k ex5; 10-09..10-27: OFF would be −30k vs ON (t −0.23) | Keep ON. z −0.89 | hist + proxy |

### 2d. Leader / regime decode: SF60 L, RE1–RE7

| ID | Question | Window | Numbers | Verdict | Mode |
|---|---|---|---|---|---|
| SF60 L / sf60_lead | Decode leaders' orders; style test | game 09-04..10-31 | aLLMonds/gex always ±60 MW; direction avg long +10..+30 MW; agrees with D−1 morning 66–76%; hourly hit 46–54%; money from few big days (08-24 +77k; 08-19 sell vs long −103k). **Our direction at always-full 60 MW:** +0.7k/d t 0.85 (33 d), −22k ex5; K 0.02 +0.4k/d t 0.50. Yesterday-morning direction at 60 MW (133 d) t 0.50. Always-long 60 MW (134 d) t −1.38. We already hold 51 of 60 MW avg | No lead | proxy |
| Team PnL table (302 d) | Are leaders better than us? | 01-01..10-29 | 20 MW (211 d): us 4.27k/d t 4.94; aLLMonds 4.16k; gex 3.91k; Els 4.05k (no difference, t −0.05..−0.23). 60 MW (91 d): us −0.41k/d (t −0.12); aLLMonds 7.42k (1.84); gex 7.86k (2.15); Els 4.20k (1.29) | descr | live-PnL |
| Gap decomposition | Where the 60 MW gap comes from | 07-31..10-29 | 07-31..08-28 gap −288k; 08-29..09-20 −70k; 09-21..10-08 −45k (t −0.57); 10-09..10-29 (nolag1) −186k. Leaders' beta to market: short-tilted at 20 MW (−0.2..−0.4) → long-tilted at 60 MW (+0.26..+0.40); ours ≈ 0 (−0.10, +0.12) | descr | live-PnL |
| RE2 regime map | Can slow detectors find regimes? | hist + live | Direction of day persists ~1.6 d; weekly level ~10 d (max 35). MA / CUSUM fail (t < 2); CUSUM short all of Aug. Aug-25 not a trend month (daily means −72..+91). Midday level Aug: 2023 +6, 2024 −20, 2025 +23. D−1 00–10 UTC mean-sign signal: hist t 4.86, live t 1.88 (day-sign hit 57–58%, Aug +8.0k/d); 20-day mean hist 5.42 / live 2.22 (Aug +14.8k/d); midday 14-day hist 1.88 / live 1.89 (Aug +18.1k/d). Standalone, not increments (lag-1 copy increment −1.8M hist) | Standalone signal exists; no increment | hist + live proxy |
| RE5 regime vs leaders (92 d at 60 MW) | Where we lose to leaders | game 07-31..10-31 | Uptrend (25 d): us +0.7k vs leaders +26.4k (gap −25.8k, t −3.47). Mixed (53 d): +3.6k vs +3.1k. Downtrend (14 d): −18.2k vs −20.1k. Weak \|Ŝ\| (38): −10.7k vs +3.3k (t −2.55). Strong \|Ŝ\| (38): +12.6k vs +13.4k. Uptrend days not predictable at gate (P 0.28 after rising, 0.26 after falling). Regime rules hist −1.2..−1.6M (t −4.5..−5.2) | Gap sits in uptrend + weak-\|Ŝ\| days; not predictable | live-PnL + hist |
| RE3 leader adaptation | What drives leaders' direction | 20 MW→60 MW switch | All top 5 short at 20 MW, long from 08-01 exactly at the phase change (aLLMonds sold whole day 07-31, bought whole day 08-01). Stayed long in Oct (market ~0). No MA half-life 1–60 d explains it; looks manual. Slow-level tilt (hl 20–90) loses hist. hb10_3 tilt hist t 2.07, live −77k. Constant long tilt +132k live at 60 MW, loses at 20 MW, fails hist. cst3 +350k (t 1.87) | No rule found | live-PnL + proxy |
| RE4 leader-direction replica | What features drive leaders' hourly sign | decode 05-16..10-15 | sign(Ŝ) agrees with aLLMonds/gex/Els 74–79%; all gate features add +1..+4 pp. Extra feature = D−1 morning tilt m010 (κ 0.30 aLLMonds, 0.24 gex). Replica makes 405k vs aLLMonds actual 769k; gex 237k vs 622k. **Ŝ + κ·m010:** κ 0.10 hist +245k (t 1.36, +54k ex5), live 60 MW −5k (t −0.10, −74k ex5); κ 0.30 hist +77k (t 0.20, −289k ex5) | FAIL. "Missing input is most likely live wind/solar forecast-error handling in Ŝ" (inference) | hist + proxy |
| RE6 microstructure | Own impact, order type, sizing | 196 d re-cleared | Own impact 0.0077 €/MWh/MW, same at 20 and 60 MW, ≈ 0.47k/d vs leader gap 7–8k/d. Market orders ±60 MW by sign Ŝ −528/d (positive only 11-09..12-07). Hourly direction accuracy 55.6% (+7.6 €/MWh) at 20 MW vs 48.7% (+1.4) at 60 MW. Optimum size ~70 MW; sizing by \|Ŝ\| negative ex5. K0 2.5× measured mean, 9× median | No change | reclear |
| RE7 period 10-30→ | Current period vs Aug–Oct | game 10-30..01-07 | Leaderboard 11-08..12-29: gex +454k, aLLMonds +271k, us +269k (−75k ex5). Spread by block Aug–Oct → Nov–Jan: 00–05 2.0→3.1; 06–10 8.1→7.7; 11–16 7.2→7.3; 17–19 3.1→10.3; 20–23 2.4→6.6. Our Ŝ Nov–Jan by block 1.8, 14.9, 12.6, 3.2, −2.9 (short in the evening). Long hours +326k, short −80k; hit at \|Ŝ\| 10–25 46–47%. Morning lag-1 stopped working from August (corr ~0, −6.2k/d). tilt3 hist +350k (t 1.87), live +49k (−30k ex5); ev3 +69k (t 0.82), live +91k (t 1.52); c2e3 +229k (t 1.19) | Contradicts RE2 on the D−1 morning signal | proxy + hist |
| RE1 current leader state | Where leaders differ since 10-30 | 10-30→ | We are the most long of the top; PnL sensitivity to market level +0.34 (t 2.3) vs leaders −0.17..+0.28. Long-block days (45): us +485k vs top-3 +537k. Short-block days (24): us −230k vs −51k (−7.5k/d). Per day: gex 8.2k, Els 7.5k, opice 6.6k, aLLMonds 5.4k, us 3.7k (gap −3.3k, t −1.0). First 17 exact daily windows (12-29..01-14): us +3.9k/d. Leaderboard poller started (PID 2081704) | descr | live-PnL |

### 2e. Round 2 (R2) and later children

| ID | Question | Window | Numbers | Verdict | Mode |
|---|---|---|---|---|---|
| R2-K2 | Is K0 = 0.0195 right? Tier spacing | re-clear 232 d (05-16..01-27), matches log to 0.04 €/h | Keep K0 0.0195. At 60 MW cap reached from \|Ŝ\| ≥ 2.34 (99% of hours). Tier spacing only 0.23 €. Measured K 0.0077 slightly worse (z −0.38). Wider spacing 0.03: +10..30 €/d, z 1.24, negative ex5 | KEEP | reclear |
| R2-K1 | Decompose own impact | to 01-27 | Own impact 0.0069 €/MWh/MW + realized part ≈ 0.0125 (total ≈ 0.0195). PnL varies ±45 €/d with K (t < 0.7) | descr | reclear |
| R2-TL | tilt / ev / rs on H13 baseline | hist 550 d; live 159 d re-clear | tilt3 hist +396k (t 2.21, +284k ex5); live +68k (t 1.53, +17k ex5); z 2.64; live −119k on short days, +191k on long days; net position +8.7→+12.2 MW; at 20 MW −16k; evening regime faded (20-day evening spread −8..−13). tilt1.5 +204k (t 2.18), live +19k (t 0.85, −8k ex5), z 2.14. ev3 +97k / +16k, z 1.35. rs3 +66k / +19k, z 0.96 | **Not deployed** (agent: not now, or tilt1.5). Same "more long" bet shape as RE3 | hist + reclear |
| R2-FC | Back-fill live forecasts | 390 d (2025-01-01..2026-01-25) | 3 runs/day (D−2 19:00, D−1 03:00, D−1 11:00), all pre-gate. Forecasts do not explain leaders (AUC 0.54). Best correction (daily change of residual load) hist t 2.01, live −86k at 60 MW | Infra + FAIL | hist + reclear |
| R3-SH | Recompute Ŝ Oct–Feb; re-test parked signals | game 10..02; re-clear 192 d | Since 01-26 corr(Ŝ, spread) = −0.12 (Nov–Jan +0.10). Accuracy at \|Ŝ\| ≥ 25: 58%→49%. Hours 10–16: +339k Nov–Jan, now −62k. 00–05 hit 39%. Worst day 09.02 (spread −121 vs Ŝ +17, ≈ −164k). Wind sensitivity doubled (market short, avg spread −7.4). Thermal not the culprit (3 active days −18k). Candidates: wind_anom +1 +42k (t 1.57, +0.5k ex5; hist t 1.41; z 2.11); rs3 +82k (t 2.08, +33k ex5; hist t 0.65; z 1.93); tilt3 +61k (t 0.74, −42k ex5; hist 2.21; z 2.09); res_dod, m010 fail | None deployed | reclear + hist |
| R3-L1 | "Turn lag1 off" lead (+231k Nov–Jan est., +29k since H13) | – | Stopped at user pushback; earlier sf_r3 test says keep ON | **Withdrawn** | proxy |
| R4-CR | Does crowd position move the spread? (cr method) | 257 curves decoded | Crowd net 73–78% sign agreement with our Ŝ; daily corr +0.77. **K = +0.006 within day, +0.001 day level (needs −0.02)**. More crowd on our side → we earn more (\|Ŝ\|>25: +4.8→+12.2 €/MWh). Earlier −0.02 is likely a statistical trap (no Ŝ control), may bias own impact −0.0205 and K0 0.0195. Split halves: weak-\|Ŝ\| shrink/flip/off t ≈ 2.1 in half 1 (07-31..10-31, long Aug), −0.3 in half 2. Ŝ_eff negative in half 2. Ŝ slope on spread 0.65→0.28 at 07-31 | Crowd impact not found | proxy |
| R4-BR | Same question (br method: fundamentals residual) | to 01-27 | **Team positions move realized price −0.029 €/MWh/MW** (already −0.024 at 20 MW; position var 150→480 MW; t −40 for team positions). Crowd takes ~55% of the edge. Ŝ predicts the crowd-purged spread (corr 0.22–0.30 vs 0.03–0.11 raw). Ŝ_eff = Ŝ − 0.029·crowd_hat: fit half 1→test half 2 t 0.84 (+2.8k/d); reverse t 1.92 (+4.3k/d); +164k / +154k ex5; flips 16% of hours (mostly weak → long). Jul-2025 at 20 MW also had no accuracy; cause not found | Opposite conclusion to CR; nothing deployed | proxy (+ some reclear) |
| R5-NH | Test flip / Ŝ_eff candidates on unseen data vs H13 | 252 d re-clear (07-31..04-25) | Candidate vs H13: 11-01..04-25 −12 €/d (t −0.01); 07-31..10-31 +969 €/d (t 0.56); 01-01..04-25 −224 €/d (t −0.09); April −207k. Flipped hours almost all short→long; a plain long shift with same average did better in 2 of 3 tests. Negative ex5 everywhere. Proportional Ŝ shrink does nothing (92% of hours full size). Crowd mechanism holds on new data: corr(Ŝ, spread) 0.07 vs 0.24 vs purged spread. 180 MW rough estimate −43..−51k/d for the current strategy (near-circular; **withdrawn 01:27**) | KILL; "hidden long bet" finding | reclear + proxy |
| R6-TH | Upweight thermal increment γ 1.25/1.5/2.0 | 253 d re-clear; hist 550 d | γ1.5 live −5.2 €/d (t −0.11), ex5 −14.6k; hist +164 (t 1.83, all from 2023-07..2024-03, H2 −90 t −0.76); +14-day placebo +77 €/d beats real; 14 distinct live NUC events (<15); thermal off live −151/d (t −1.38), hist −718/d (t −3.53); z 1.22 | KILL (keep γ=1) | reclear + hist |
| R6-PV | Skill-weighted provider blend vs DA_WEIGHTS overlay | 253 d re-clear; hist 489 d proxy | wf γ live +938 €/d (t 1.16), ex5 **−50k**; H13 era (84 d) −914 €/d (t −0.97), 0/4 months +; flips 8.7% of hours, new side right 51.7%; top-5 days (+288k) exceed total (+237k); γ≡1 hist −1359/d (t −1.87); wf γ fits to 0 on hist; **corr(o, crowd net) +0.36 (all wind)** — not uncrowded; skill weights nearly equal (0.19–0.31 each). da-ref-live already killed (t 1.18, changes 6/307 d) | KILL | reclear + hist proxy |
| R6-UN | Cut size ×0.5 on high-uncertainty days | 251 d re-clear; hist 550 d | U1 (provider disagreement on residual load) live −511 €/d (t −1.08), ex5 −262k; hist −1.41k €/d (t −4.59), 16/18 months −; calibration Spearman(U1, \|spread − Ŝ\|) +0.05 (t ≈ 1), flagged/rest error 1.05×; H13 earns +4.5k/d on high-U1 days vs +2.9k/d other; 3 of 4 worst days not flagged. U2 live +67 (t 0.14), hist −1474 (t −4.70) | KILL ("4th independent sizing failure") | reclear + hist |

### 2f. Aggregate checks that recur

| Item | Numbers |
|---|---|
| Ŝ daily sign hit rate | 63–67% (Apr–Jun) → 45–55% (Jul–Oct; Oct 38%) |
| Daily corr(Ŝ, actual) | 0.21–0.42 → −0.09..0.09; 0.29 hist → 0.12 live → 0.04 (post-H13); R3-SH: −0.12 since 01-26 |
| Midday (08–14 UTC) mean spread by month (2025) | Mar −19, Apr −19, May −10, Jun −7, Jul +11, Aug +26, Sep +9, Oct −19 |
| Day-to-day spread autocorrelation | 20 MW 0.24; 60 MW 0.08; Aug −0.02 |
| Spread sd | unchanged 55–56; DA volume 23k→19k MW |
| Hourly direction accuracy (RE6) | 55.6% (+7.6 €/MWh) at 20 MW vs 48.7% (+1.4) at 60 MW |
| PnL by \|Ŝ\| bucket (live replay, `sf60_deadband`) | 0–5 +10k, 5–10 −74k, 10–20 +156k, 20–40 +455k, 40+ +89k; wrong-sign days −776k vs right-sign +1412k |
| Passive/aggressive halves (F) | passive +2.62 €/MWh, aggressive +0.66 |
| Position at cap | 92% of hours (full size from \|Ŝ\| ≈ 2.3 at 60 MW; from ≈ 7.0 at 180 MW per R6-180) |

---

## 3. What we learned

### 3a. Leaders (aLLMonds, gex, Gaians, Els, opice)
- **Size:** aLLMonds and gex hold full ±60 MW (|q| = cap in 99–100% of hours for every decoded team: SF60 L, RE4). aLLMonds every hour, gex 86%. No visible size model (all-or-nothing). Average 37–42 MW vs our ~27 MW at the time of SF60 L; later "we already hold 51 MW avg of 60". Leaders' hit rate on trend days 67% vs ours 38% (first-pass number).
- **Orders:** market orders or non-binding limits for aLLMonds/gex. Els could not be decoded at 60 MW (ladder/partial). Gaians: long 08–14, short 19–20 on mixed days.
- **Direction:** sign(Ŝ) agrees with aLLMonds/gex/Els in 74–79% of hours (RE4). All gate-known features together add +1..+4 pp. Agreement with D−1 morning spread 66–76%. Hourly hit vs spread 46–55%.
- **Adaptation:** a step change at the phase boundary. All top 5 short at 20 MW, long from game 08-01 (aLLMonds sold the whole day 07-31, bought the whole day 08-01). Leaders stayed long through Oct and Nov–Jan (tilt long: Aug–Oct market ≈ +11 €/MWh above DA in Aug). No moving-average rule with half-life 1–60 d explains it (RE3: "looks like a manual decision").
- **Profit sources (as decomposed):** Gap vs the average of 4 leaders over the first phase: 109k from 16 of 32 opposite-side days (mostly 08-24), 177k from same-side days (hour and size selection) [early agent R]. Later: +301k of +370k gap from 8 opposite-side days. RE5: uptrend days (25) gap −25.8k (t −3.47). Their money comes from few big one-direction days (08-24 +77k; 08-19).
- **Their model:** replicas (LR on gate features) reach 405k vs aLLMonds' 769k and 237k vs gex' 622k. Disagreement days drive the difference; "information we don't have or luck; these decodes cannot tell which" (RE4). Parent agent's later summary: "leaders have no better model; luck on a few trend days and good trades against the signal in weak hours" (01:28) — this was an agent conclusion, not shown by RE4.
- **Team PnL per day:** at 20 MW we were #1 (4.27k/d, t 4.94) with no significant difference from aLLMonds/gex/Els. At 60 MW, 91 d: we −0.41k/d; aLLMonds 7.42k; gex 7.86k; Els 4.20k.
- **Data limits:** the leaderboard API returns the current state only. Per-team daily PnL after game 09-03 (and later ranges, 10-29) is unavailable except by snapshot. RE1's poller records snapshots from now. After 09-04 orders cannot be attributed to teams. Local data: decoded days at 60 MW only 27–66 per team.

### 3b. Crowd and own price impact at 60 MW
- **Own impact:** K_self measured 0.0077 (RE6) / 0.0069 + 0.0125 realized (R2-K1) vs K0 0.0195 in the ladder; same at 20 and 60 MW; ≈ 0.47k/d. K0 left at 0.0195 (R2-K2: tiers spaced 0.23 €, cap reached from |Ŝ| 2.34).
- **Crowd decode:** team net decoded from 257 (CR) / 253 (R6) days of curves, sd per hour 453–514 MW, day-mean sd 390; net ≈ 18.5–18.9 MW per € of Ŝ, corr 0.76–0.77; crowd agrees with sign(Ŝ) 73–78%; ambiguous mass ≈ 222 MW/h.
- **Two methods, opposite answers (see §4):** br K = −0.029 €/MWh/MW, tax share 0.54 (reproduced by R6-180 at +0.0292, t 59.5); cr K ≈ 0 (+0.0028 pooled t 1.0; −0.0006 day-FE; +0.0052 day level). Naive (spread − Ŝ) ~ net without Ŝ control +0.025 (t 13.6) — cr's "spurious row".
- **Effect on edge:** corr(Ŝ, spread) +0.085 vs corr(Ŝ, spread + 0.029·net) +0.258 (R6-180 dry run); +0.07 vs +0.24 (R5-NH).
- **Edge by crowd agreement (R6-180 dry run, 253 d):** quartiles (against → with the crowd) edge 6.27 / −2.21 / 6.82 / 6.58 €/MWh; PnL/d +326 / −638 / +1642 / +1639. At |Ŝ|>25: 11.68 with crowd, −5.22 against. Earlier (parent 01:26): by quartile at 20 MW −3.0, +4.3, +8.7, +19.2; at 60 MW +4.0, −3.5, +3.8, +5.3 (flat).
- **Edge by |Ŝ| bucket (dry run, €/MWh / our PnL per day):** <5 3.13/−334; 5–10 3.15/+243; 10–13 1.58/−28; 13–25 3.29/+993; 25+ 9.25/+2094.
- **Not verified (parent 01:26):** the crowd claim; indistinguishable from "public signals stopped working for everyone". 180 MW loss estimate withdrawn.
- **Positions:** variance of team position rose 150 → 480 MW from 20 to 60 MW (BR). Other teams ≈ 1.7× our position (H4), not 3×.
- **Impact on the spread level:** when teams buy, the spread rises (H4).

### 3c. 20 MW vs 60 MW, differences that were measured
- Ŝ skill fell at the 07-31 boundary (CR: slope of spread on Ŝ 0.65→0.28; R3-SH: corr −0.12 since 01-26).
- At 20 MW positive in July too "no accuracy, cause not found" (BR).
- Leaders flipped from short-tilted to long-tilted at the boundary (RE3, gap decomposition).
- Night block: +135k (t 2.7) at 20 MW vs −182k (t −2.3, 83 d) at 60 MW (A1); −204k (t −2.56, −299k ex5) at 10-31; but +3.1M on 550-day history (t 9.9).
- 15–18 UTC block +133k at 60 MW (t 1.5, + every month); 08–14 +124k; 19–23 −44k; 06–07 −17k (game-10-31 snapshot).
- The 60 MW total over 88 d at 10-31 was −8k (rank 9th, 854k); 60 MW last 33 d with lag1 on, local +261k (+7.9k/d); post-H13 14 d −158k.
- Weekends: since 09-04 weekdays +115k, weekends −251k (W: not deployable).
- "Hidden long bet": any direction fix that flips short hours to long looks like profit in the long-heavy periods (Aug, 07-31..10-31 half 1); R5-NH found that a plain long shift often does as well.

---

## 4. Open questions, contradictions, 180 MW plan

### 4a. Contradictions between children
1. **Crowd impact on spread: CR vs BR.** CR: K ≈ 0 (+0.006 within day, +0.001 day level) when regressing spread on Ŝ and net. BR: −0.029 €/MWh/MW (t −40) decomposing the spread on fundamentals. R6-180 reproduces both (0.0292 and ≈ 0). The explanation in CR/R6-180: net ≈ 18.7·Ŝ so the two regressors are nearly collinear and b_Ŝ absorbs the crowd term (b_Ŝ = 0.30 vs 0.7–0.8 against fundamentals). BR claims CR "nets out the informed part of the crowd". Unresolved at 60 MW; the parent agent concluded "not verified".
2. **D−1 morning signal: RE2 vs RE7.** RE2: signals built on the sign of the D−1 00–10 mean spread work (hist t 4.86–5.42, live t 1.88–2.22, standalone). RE7: the morning lag-1 signal stopped working from August (corr ~0, rule −6.2k/d). RE4 (m010): hist t 1.36, live flat. sf_r3: lag1 ON in the book; hist OFF −476k.
3. **lag1 live vs history.** Live (VM, 10-09..10-27): OFF −7.4k/d vs ON +2.9k/d (confounded by time). Paired sf_r3: OFF +175k live but −161k ex5; same days OFF −30k. R3-SH raised "turn it off" (+231k Nov–Jan est.); user objected; withdrawn. The same pair of evidences flips with the chosen window.
4. **Night 00–05.** Hist +3.1M (t 9.9, 18/18 months) vs 60 MW live −182k..−204k (t −2.3..−2.56, −299k ex5) vs 20 MW +135k (t 2.7). A filter was deployed and reverted once (6603dbe); the current NAME has `nonight`. Which state is live is visible only in NAME (`h13-nonight`) vs the 00:29 deploy note.
5. **"Leaders just got lucky" vs "leaders do something better."** User rejects luck. RE4: gate features reproduce 74–79% of signs, but replicas earn ~half. RE5: gap is in uptrend + weak-|Ŝ| days. SF60 L: direction accuracy hourly 46–54%. Agent's final framing (01:28): luck on a few trend days + good trades vs signal in weak hours "not predictable from data" — no test isolates luck from information.
6. **RE3 vs R2-TL on tilt.** RE3: constant long tilt +132k live at 60 MW, loses at 20 MW, fails hist. R2-TL: tilt3 hist t 2.21 (+284k ex5), live t 1.53 (+17k ex5); live −119k on short days, +191k on long days. Hist positive, live marginal, and it is "more long".
7. **R6-TH side finding vs earlier KILL.** Re-clear: thermal off −151/d (t −1.38). Earlier `thermal-nuc-live-feeds`: on vs off −90/d (t −1.05), observed price. Different harnesses, opposite signs; both |t| ~1.
8. **Passive/aggressive and K0.** F: aggressive half +0.66 €/MWh; H13 shifts aggressive margin to +10 €. RE6 / R2-K1: measured K is 0.0077 / 0.0069 vs K0 0.0195; R2-K2: measured K slightly worse.
9. **R6-PV premise.** Parent launched PV assuming "provider deviations aren't crowded"; PV found corr(o, net) +0.36 (all wind).

### 4b. Open questions
- What explains the Ŝ drop on game 07-31 (slope 0.65→0.28)? Phase boundary vs coincidence; July 2025 at 20 MW also failed. Not identified by any child.
- Is the crowd's price impact real at 60 MW? Needs a method that avoids the Ŝ/net collinearity. No child separates "crowd takes edge" from "public signals decayed for everyone".
- Do leaders have information we lack (live forecast-error handling, RE4 hint) or is it timing/luck? Leader forecasts are not observable.
- Live forecasts for 2025 were not stored for a long time ("this we don't do? wtf???"); R2-FC back-filled 390 d (D−2 19:00, D−1 03:00, D−1 11:00). Ŝ log in the VM copy ends 2025-10-14; the traded Ŝ (s_final) is still not logged (R6-180 risk 2).
- Why does the market's level regime matter so much (Aug +26 midday vs Oct −19)? No regime detector works at gate (RE2 slow detectors fail; uptrend days P 0.28).
- Does position at 180 MW still saturate? Full size requires |Ŝ| ≥ 7.0 € at 180 MW vs 2.34 at 60 MW, so the book stops being sign-only.
- 88 MB pickle committed to master (221ecaa; untracked in 90f784d). History rewrite not done; user decision pending.
- Parent "pending background task": R6-180 (not reported at collection time).
- **Peer message received after this file was drafted (not verified by me, not read from disk):** another session ("Why We Suddenly Outperform Leaders") reports a mirror of all-team round-2 data at `data/krejzac/` (`overview_all.json` 523 days 2025-01-01..2026-06-07, per-team day PnL, hourly spread components) and analyses in `research/krejzac/` (commit de15a79). Its first findings, as stated: game 2026-05-10..06-07 we are −158k vs field median over 19 d (similar to Aug-2025 −211k and Feb-2026 −176k); leaders +340..460k in the same window; our loss is in solar-driven hours (−4.9k/d; 41% of hours solar-dominant) whereas Aug-2025 lost in wind/residual hours; a trailing market-persistence gate does not predict our bad days (t ≈ 0, k = 5..14). None of this is in the tables above; all data in this file ends at game ≈ 2026-04-25 (R5/R6) or earlier.

### 4c. The R6-180 check kit (`research/sf_r6_180/`, read-only, no `bot/` edits)
**Timing.** Game started 2026-11-28 19:00 UTC. The 180 MW block is elapsed 8:00–12:00 = 03:00–07:00 UTC on 11-29; 20 s rounds; 10 orders per side; 720 rounds in the block. First 180 MW round likely #692, delivery ≈ game 2026-11-23 (do not hard-code; pauses move it). Detect via brief `order_constraints.max_buy_mw_per_product = 180` and `round_interval_seconds = 20`; later `cap_mw = 180` in failover `api/teams/day`. Settlement lag ≈ 2 rounds = 40 s, so N = 5 by ≈ 03:03, N = 10 ≈ 03:05, N = 30 ≈ 03:12, N = 60 ≈ 03:22. Waiting to N = 10 costs ~1.4% of the phase; N = 30 ~4%.

**What it computes** (`check.py --from D0 --to D1 --cap 180 --fetch`): crowd decode (same as CR/NH: sd, MW per €, corr); K both ways (br and cr, plus the naive spurious row); tax share K_br·slope; edge by |Ŝ| bucket and by crowd-agreement quartile; re-clear of variants vs live H13 at K_self 0.0087/0.02/0.028; team day PnL table. If `--shat` is absent, Ŝ is inverted from the logged book (98.8% sign agreement with recomputed s_final, corr 0.989).

**Pre-registered variants (the only ones that count):** V1 flip |Ŝ|<6; V2 flip |Ŝ|<13; V3 cut |Ŝ|<13; V4 half size (cap 90); V5 Ŝ − 0.029·net_hat; V6 Ŝ − 0.0145·net_hat. net_hat is walk-forward ridge on prior 180 MW days (≥ 3), else the 60 MW Ŝ-only fit × 3. "no H13" is information only, never a trigger.
**Mechanism flag M** = (K_br·slope > 1.0 AND corr(Ŝ, spread) < 0).

**Decision rule.**
- **N = 5 (≈ 03:03 UTC), emergency only:** trigger if baseline mean < −20k€/d AND ≥ 4 of 5 days negative → propose V4 half size as damage control if V4 Δ > 0 on ≥ 4/5 days at all three K. If M and V2/V5 Δ > 0 on ≥ 4/5 days at all K, state as a lead only; no direction change at N = 5.
- **N = 10 (≈ 03:05 UTC), propose a change only if for one variant:** (1) paired daily Δ t ≥ 3.0 at all three K; (2) ex-top-5 > 0 and ≥ 7/10 days positive; (3) V1/V2/V5/V6 need M true; V4 needs baseline mean < 0; (4) if several pass, take the one with the largest min-over-K t; (5) history sign check on the main thread for V1–V4 (550-day engine at cap 180, Δ not negative); V5/V6 labeled live-only.
- Otherwise keep live and re-run at N = 30 and N = 60 with the same thresholds (t bar 2.7 at N ≥ 30).
- Keep-live confirmation: baseline > 0 and M false → no 180-specific change; the 60 MW KILLs stand.
- Never trigger on "no H13" or on unlisted variants (`sf-no-recent-window-flips`). The user's explicit yes is required to deploy anything.

**Dry run on 60 MW (253 d, 07-31..04-25, pretend-new-phase), `out_dry60.txt`:** baseline H13 re-cleared +3462 €/d (K 0.02) vs NH +3.47k; crowd sd 495 MW/h, slope 18.7 MW/€, corr 0.77; K_br +0.0292 (t 59.5), tax share 0.54; K_cr +0.0028 / −0.0006 / +0.0052; V1 −959/d (t −1.29), V2 −2646 (t −1.81), V3 −392 (t −0.50), V4 −1458 (t −1.48), V5 +591 (t +0.43, −250k ex5), V6 +525 (t +0.99, −30k ex5), no-H13 +159 (t +2.13, +9k ex5). No variant meets the N = 10 rule at 60 MW. End-to-end fetch test on game 05-25..06-06 (13 d, cap 60): rebuild-exact share 0.974, re-cleared baseline equals logged PnL (+168 €/d); we rank 6 of 21 over 06-01..06-06.

**180 MW readiness of the live bot (R6-180 read, not tested):**
- OK: cap read per round from `brief["order_constraints"]`; `run.clip` enforces sums/counts; no hard-coded 60; 10 orders/side (5 aggressive + 5 passive, 18 MW each at full size vs MIN_TRANCHE_MW 1); H13 is an € threshold independent of cap; NIGHT_OFF 00–05 UTC applies at every cap; timing ~14 s spare at 20 s rounds.
- Full size only at |Ŝ| ≥ 7.0 € (q = min(180, |Ŝ|/(2·0.0195))), so hours with |Ŝ| < 7 trade proportionally less (not sign-only).
- Risks: (1) the cap is not logged in `NAME` or `bot.jsonl`; (2) the traded Ŝ is not logged (only s_v2r); (3) mechanism risk from NH: if net scales ×3 (sd ≈ 1.4–1.5 GW) and K_br stays 0.029, tax share ≈ 1.6; the NH proxy −43..−51k/d was later withdrawn as near-circular; own ladder K0.0195 implies ~3.5 €/MWh own impact at full fill; (4) decode at cap 180 may misclassify more orders (ambig 222 MW/h at 60; > 600 means attenuated); (5) a curve-based net_hat in the bot would be tight at 20 s rounds (D−1 curve ~7 s after round open).

---

## 5. Collector notes (methodology issues; max 10)

1. **Many different evaluators.** The same name (e.g. "live") covers actual PnL, a fixed-price proxy (q = sgn·min(60, |Ŝ|/0.039), pnl = q·spread − 0.02 q²) that ignores limit prices and fills, and a curve re-clear. Numbers across tables are not comparable. Only the re-clear is validated (0.04 €/h on 232 d; R6 rebuild-exact share 0.90–0.97).
2. **History vs live conflict recurs.** Almost every candidate has |t| ≥ 2 on one of hist/live and the opposite or ~0 on the other. History (550 d, 2023-07..2024-12) is used as a "sign check" yet ~80 variants were already tuned on it (R6-TH note). History has no crowd, so crowd-based variants cannot be history-tested.
3. **Window selection.** Many positives sit in 07-31..10-31 (Aug long). Splits like 07-31 / 11-01 were chosen after seeing results; ex-top-5 is the standard guard, and it fails for almost every positive result.
4. **Top-days dependence.** Gains are carried by a few days (08-24, 08-19, 01-22, 01-11, 02-09). R6-PV: top-5 days +288k > total +237k.
5. **Tier thresholds changed mid-session.** Tier A/B were introduced at 00:24 after the user asked whether the bar was too strict; H13 passed Tier B on combined z 2.7 (hist 1.41, live 2.41) and is "best of 7 tried". tilt3 z 1.6 failed on first pass but later z 2.09–2.64 in R2-TL / R3-SH. Different baselines (pre-H13 vs H13) and windows change the z.
6. **"Hidden long bet".** Direction changes that flip short → long profit in long-heavy windows (R5-NH). Candidates (tilt, flip, Ŝ_eff) mostly share this signature; only some tests control for it.
7. **Agent assertions that were later walked back:** night cut, SELL filter, lag1 off, "crowd is the cause" (01:23 → 01:26), 180 MW loss estimate (−43..−51k/d, near-circular), "leaders have no better model". Source numbers above are the READMEs; parent-thread summaries are paraphrased in Czech and were translated.
8. **Mixed units for Ŝ and PnL.** Some children use k€ totals over different day counts (92, 235, 253, 276, 550 d); others use €/d. Daily sd ≈ 30k, so t values over 30–90 d windows are inherently noisy.
9. **Data coverage gaps:** live 2025 forecasts were not stored until R2-FC back-fill; Ŝ log ends 2025-10-14 in the VM copy; local log missing 10-30..11-08; per-team PnL after 09-03 not available except via snapshots; feeds missing 04-24/25; RE4 has 0 decoded 60 MW days for Els, 2Good, Mixstars; decodes cover 27–66 days per leader at 60 MW.
10. **I could not read some child results directly.** SF60 C, SF W and RE4 final messages were read via README / result files rather than the thread. The SF60 C row comes from `sf60_conf/out_live.txt` only. R6-180's final report to the parent had not arrived; its README and check.py were read directly. The R6 children's pre-registration was written before results (README says so), which I did not verify against git timestamps.
