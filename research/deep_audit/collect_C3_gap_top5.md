# collect_C3: "Live Data Gap Analysis vs Top Five" thread, its fork and subagents

Collector: research sub-agent (read-only; only this file written). Written 2026-11-29 ~01:50 UTC.
Sources: parent thread 6b036e9f (about 512 items, read fully), fork 3f61e5b8 (475 items, own part read), child-thread results as reported in the parent, and repo READMEs/REPORTs under `research/`: orders_decode, own_impact, crowd180, crowd_sim, crowd_mech, crowd_hours, crowd_adapt, live_impact, live60_diag, sf_oos_adaptive, sf_r4_br, sf_r5_nh, rivals_60, leaders60, audit60 (the last four from my earlier read).

**Evaluation-type labels:** [LIVE] live PnL, [RECLEAR] replay with reconstructed clearing on live curves, [PROXY] fitted rule or q·spread without re-clearing, [HIST] 2023–24 archive backtest (no teams in it), [MECH] curve arithmetic.

**Caveats on this file**
- Child threads were not re-read in full. Numbers come from the parent's relays and the committed reports. The parent's relays are in Czech and are paraphrased by me.
- "Crowd A" (thread 71bfc70a) was **still running** at 01:44 UTC. It was refetching data after the VPN came back at about 02:43 CET. Only its v1 verdict (see §3) exists.
- Several repo reports now contain data past what the parent thread saw. The game clock has moved on: sf_r5_nh uses curves to 2026-04-25 and crowd A saw live days to 2026-06-24. The parent thread's "game date" (up to 2025-10/11) is out of date.

---

## 1. Timeline (UTC, 2026-11-28 → 29)

Times are T3 `updatedAt`. The user is Czech; quotes are translated from Czech and abbreviated. Game: 20 MW phase, then 60 MW from about 23:00 UTC 28 Nov (00:00 CET), 180 MW planned from 03:00 UTC (04:00 CET).

| UTC | Event |
|---|---|
| 21:46 | **Ask:** analyse live data and compare us with the top 5: "what we do, what we don't, what could be used". Report `rivals_live` (a8ea78d). Data 2025-01-01..05-17, 137 days. Ranking: Mixstars 659k, we 641k, Els 636k, Pastikari 566k, aLLMonds 561k. |
| 21:57 | User asks what a seasonal prior is and whether it can be used. |
| 22:01 | User: "all this sounds brutally interesting… launch N agents that dig it out and give me conclusions." Three agents are launched: season prior, crowd flow at 60/180 MW, Mixstars proxy. |
| 22:11 | Season prior: **HOLD** (550-day best +175k on 18.8M, t 0.37). |
| 22:12 | Rival proxy: P(1st) first claimed 0.97, corrected to about 0.75, conditional on rivals keeping their spring pace. |
| 22:19 | User: "are these positives? why do you believe 180 MW helps so much?" The assistant admits no new edge exists and calls 180 MW "a reasonable bet". |
| 22:21 | User posts a chart: "isn't this symmetric? :DD" (Mixstars mirror us day by day). |
| 22:24–22:29 | The "liquidity provision against the herd" idea appears. First claim: DA shift about 35 EUR. |
| 22:32 | User asks for 3× Opus-medium agents (crowd A mechanics, B top teams, C simulation). |
| 22:33 | **Self-correction:** 35 EUR is overstated; the measured mechanical shift is 12–15 EUR at 1,800 MW. "≈0 measured at 20 MW" was also wrong: on ≥6-seller days DA is already about 1.9 EUR lower. |
| 22:42 | Crowd C: **no correction is best** (`SF_CROWD_N=0`). |
| 22:45–22:46 | User: "so what they've been saying all along doesn't make much sense? :DDD" and "let them destroy themselves… so we don't trade at all? :D". Answer: mechanics true, "trade against them" wrong for P(1st). Keep v2rs. |
| 22:48 | User: "why are we so sure we know everyone's strategy and that it's simpler than ours?" The claim is downgraded to "their daily directional bet is readable". |
| 22:50–22:51 | User asks what to do and what separates top 1 from top 5. Asks about the 00:30 freeze. Answer: **not an organiser rule**, it is the team's own plan (`sf-restart-2300`: restart 23:00–23:25, backup window 00:30–03:30, "nothing after 03:30"). |
| 22:55–22:57 | User: "run agents on these points… 1) teams' orders, brutally exploit; 2) the simulator itself, down to fundamentals; 3) rivals' hourly structure; 4) own impact at 60 MW… objective tools, hard conclusions." Six agents launched (1a, 1b, 2a, 2b, 3, 4a). |
| 23:07–23:10 | Results of 3, 1b, 2a, 2b (all KILL or HOLD, see §2). SF 3 hit a rejected GET; the user was asked whether to allow `fetch.py`. No explicit answer was found in the thread. |
| 23:14 | **User:** "can it be said simpler? what can we use and what not? btw the new 60 MW round is on, can you rerun everything? we're falling and it pisses me off". D1, D2, D3 launched. |
| 23:19–23:21 | User: "what are the best fixes now? this is really acute" / "can we quickly test something and maybe deploy?" Quick 38-day tests give no fix. |
| 23:23–23:25 | crowd180 `live60` and D3 audit. D3 invalidates P(1st)≈0.95, "v2rs beats rivals" and pilefull. We are 14th of 21 at 60 MW. |
| 23:27–23:28 | User: "so? what about all this? why do the others win and we don't?" D2: six wrong-side days make the whole gap. Wind-level overlay was switched off at 00:25 CET by the coordination thread (+2.3k/day, t 1.55). |
| 23:30 | SF 1a: **KILL** for strategy change (the order decoder is kept as a monitor). |
| 23:33 | User: "so? do we have a fix or not". "No." Offers "defend ranking" vs "go for the win". |
| 23:38 | rivals_60 first update (e2bd72a). We make 29 EUR/MW/day against aLLMonds 139. |
| 23:59 | **User:** "go for the win? wtf, what are you solving now? what 180?" The assistant had to clarify the phase schedule. |
| 00:02 | **User:** ":DDDDD you were supposed to find strategies, mate, how to fix it." |
| 00:04 | R1 candidate (correct Ŝ by the last 5 settled days' error) spawned. |
| 00:19–00:21 | R1 returned **KILL**. The user asked "any new findings? btw it's already January". The other thread changed strategy at 01:11 CET (night off 00–05 UTC). |
| 00:25 | User: "are you still doing something?" The assistant takes up `v2a_pure_fast` (online retraining) from the other thread. Replay +613k vs −8k at 60 MW over about 60 days. |
| 00:47 | User: "which deploy candidate? what did you find?" The assistant recommends `v2a_pure_fast` and asks for an explicit yes. |
| 00:56 | **User:** "are you really sure about deploying? have you verified it? on March data?!" Replay on Jan–Apr 2025 gives March −25k (t −0.09). **Recommendation withdrawn.** Kill committed (36b81d8). Lesson saved to memory. |
| 01:08 | SF 4a: **keep the 180 MW book size**. The delegate had used the game API key directly (429 twice). The assistant said it would add an explicit prohibition. |
| 01:15 | User: "tldr?" Answer: no verified deploy candidate. |
| 01:17–01:20 | `load_solar_anom` replay over 2025: +918/day, t 1.16, all from Aug–Sep, last 86 days negative. **KILL.** `sf_r4_br` read out (crowd takes ~55% of edge at 60 MW; fix candidates fail t). |
| 01:19–01:23 | **Fork "hot-swap objections"** (see §4). |
| 01:25–01:27 | User: "do we have a model trained on old parameters?" Answer: core trained on 2023–24 only, live corrections are drift, D̂, thermal and H13. User: "so reject?" Yes. |
| 01:30 | User: "I already tried retraining in some thread, mate. OK, try to fit it for the 3× … but find something. any ideas?" The assistant corrects itself: crowd impact is verified only indirectly. "Trade only strong hours" killed. Suggests no change at 180 MW and a pre-registered `sf_r5_nh` check after about 10 days. |
| 01:40 | rivals_60 FINAL. Our problem began in July 2025, still at 20 MW (hit 63% in June, about 48% since July). The assistant offers to investigate "what changed in July 2025". The user had not replied at the time of the snapshot. |
| 01:44 | Crowd A: still refreshing data after the VPN returned. |

**Pattern in the user pushback:** the user objected to (a) accepting or defending a position without out-of-sample checks (00:56), (b) agents that only kill ideas instead of finding fixes (00:02), (c) confusion between phases and terms (23:59, 01:25), and (d) unexplained confidence in rivals' strategies (22:48). Memory notes confirm the rule "find fixes, not kills" (`sf-find-fixes-not-kills`).

---

## 2. Hypotheses and candidates

| # | Question | Data / window | Key numbers | Verdict | Type |
|---|---|---|---|---|---|
| 1 | Same-day top-5 gap vs us (rivals_live) | 2025-01..05-17, 137 d, 20 MW | Mixstars 659k, we 641k. Mixstars +294k on sell days, −276k on buy days; Els +364k/−369k. Spread negative since March (−10 to −14 EUR). Full-side teams follow D−1 direction 83–93%; we did so on 9 days of 137. Best simple rule 594k vs our 641k. | Descriptive. We win on mixed days and lose on one-way days. | LIVE |
| 2 | Seasonal consumption prior | 550 d backtest; live 2025 | Best +175k on 18.8M at 180 MW (t 0.37). Prior corr 0.07 with drift misses. Live +7.8k/d (t 2.1), but 68% from 3 days (t 1.2 without). Seasonal error repeats for load (0.974) but not wind/solar (≤0.06). | **HOLD** (code `strategy_v2rss.py` not wired) | HIST + LIVE |
| 3 | Mixstars/Els proxy, P(1st) | live 20 MW | Proxy corr: Mixstars 0.80, Els 0.77, gex 0.85, aLLMonds 0.75, Pastikari 0.56. Hist at 180 MW: v2rs 19.4M vs Mixstars proxy 13.7M vs Els 7.8M. P(1st) 0.97 → ~0.75. | **Invalidated at 60 MW** by D3 (P(1st)≈0.95, "v2rs beats rivals"). | PROXY |
| 4 | Counter-trade the herd (crowd C sim) | 550-d sim, subjective scenario weights | No correction: P(1st) 0.60–0.79 (no crowd), 0.86–0.95 (N=3); E=0.955, E[PnL] 19.7M. Weak correction E[PnL] 20.3M but P(1st) 0.913. Strong: E 0.34, E[PnL] 8.9M. | **No correction.** It lowers P(1st). | PROXY (sim) |
| 5 | Crowd mechanical DA shift | live curves, 20 MW | 0.0068–0.0076 EUR/MWh per MW (hist 0.0081–0.0086). 100 MW → ~0.8 EUR, 300 → 2.4, 900 → 6.3–7.3, 1800 → 12–15. | Confirmed. | MECH |
| 6 | Crowd effect on realised price (crowd_mech v1) | 185 d @20 MW | kk_DA 0.0075, kk_real 0.028 (CI 0.023–0.040), total 0.035 (CI 0.029–0.046). Each full-sell team lifts spread +0.62 ± 0.15; placebo on archive +0.0044. Within-day (day FE) in crowd180: +0.0069 ± 0.0044, which **rejects** −0.0195 at hourly level. | Large daily effect. **Confounded** (crowd reacts to the same regime). Crowd180 treats real k as 0..0.015. | LIVE |
| 7 | Do crowd corrections pay at 180 MW? (crowd180 backtest) | 550 d, simulated crowd | If crowd real (N10, k 0.0195): +77k/d (t 18). If crowd absent: −11 to −12k/d (t −3.4) at N10; −4k at N5; cut variants dominated. | **KILL** at the real crowd size. | HIST (sim) |
| 8 | Measure real crowd at 60 MW (crowd180 live60) | 42 d @60 vs 91 d @20 | Days with ≥3 same-side full teams 53% → 24%. Mean full-cluster teams 3.14 → 1.24. Crowd net |Fc| 62 → 74 MW/h (1.2×, not 3×). Implied 180 MW DA shift ~1 EUR/MWh. | **KILL** | LIVE |
| 9 | Live self-impact K (live_impact, pre-registered) | 282 d, to 2025-10-09 | K_DA taker 180: 0.0078 ± 0.0002 (hist 0.0086; R 0.91). K_real (day FE): all −0.0149 ± 0.0018; phase20 +0.0016 ± 0.0030; phase60 −0.0205 ± 0.0021. Others' flow −0.0167, own flow +0.011 ± 0.016. | Rule C, "no change". Phase60 K_real matches the bot's −0.0195. | LIVE |
| 10 | Own impact and 180 MW sizing (SF 4a) | 146 d | 60 MW: 0.38 EUR/MWh. 180 MW: ~1.1 (model 1.56); cost ~3.9k/d; never >5 EUR in 146 d. Cap 150: −3.8k/d, cap 120: −8.3k/d, other variants ±0.1–0.4k. | **Keep 180 MW book.** | RECLEAR / MECH |
| 11 | Decode teams' orders from curves (SF 1a) | 44 d, 20 and 60 MW | Self-check PASS: clearing max err 5e-5; our own order recall 99.2%, fill 8479/8479. Team attribution unique: 76% at 20 MW, 34% at 60 MW. Net others at 60 MW −27 ± 313 MW/h. Corr(hourly flow, spread) 0.0 ± 0.4. Mixstars/Els limits **not identifiable**. | Tool **SHIP as monitor**; any strategy change **KILL**. Reopen after ≥10 d @180 if |mean| > 2SE, sign as at 20 MW, corr < −0.2. | MECH / PROXY |
| 12 | Exploit orders (SF 1b) | live curves | D̂ bias −6.6 ± 1.3 EUR, ~85% regime not teams (t ≤ 0.6). "Don't rescue them": rivals hold no position when we oppose Mixstars. Placing ladder by their limits: rivals use market orders. **pilefull** (full size when on Mixstars' side): −600 EUR/d, worst-case P(1st) 0.60 → 0.72 (t 1.5). | KILL ×3, pilefull HOLD (conditions: Mixstars ≥ us at end of 60 MW phase AND Mixstars on full side ≥70% of days). **Pilefull invalidated by D3.** | PROXY |
| 13 | Realised-price formation (SF 2a) | hist + live | Linear map explains 93%; fixed spread steps 14.7/23.4/34.6/47.9 (dual-price band?). Merit-order candidate +774/d hist (t 1.6) but −1,255 live (t −0.9). Live Ŝ corr with spread ~0.15; 92.6% of our error is weather/load forecast error. "Others eat edge": slope −0.22 (t −16) vs Ŝ, absent in zero-team history, growing (Jul −0.29, Aug −0.31). | KILL | HIST + LIVE |
| 14 | DA-curve formation (SF 2b) | hist + live | Generator nearly decoded; predicts DA with error 5–6 EUR vs our D̂ ~22. But better D̂ **loses**: directional spread 16.9 EUR where limit fills vs 5.0 where it doesn't; precise D̂ → both ~11; even DA-oracle −2.3k/d (t −2.9). Live D̂ bias +6.4 = +5.6 seasonal model error + 0.8 teams. Sizing by predicted impact −430/d. | KILL. The noisy D̂ acts as a fill filter. | HIST + RECLEAR |
| 15 | Rival hourly flow (SF 3) | 3,153 h, 135 d @20 | Curves reproduce DA in 99.97% of hours. Crowd shape stable (split-half 0.88–0.97): buys 06–07, 17 UTC, sells otherwise; level drifts (Jan +55, Apr −185 MW/h). Same side as us in 83% of hours; those are our best (+14..+22 EUR/MWh with crowd vs +3..+7 against). Shrinking q when crowd is with us: 550 d −1..−14k/d; live replay −3.7k/d (t −2.6). | **KILL** | HIST + LIVE |
| 16 | D1/D2/D3 audit at 60 MW | 37–52 d @60 | See §3.2. We are 14th of 21 at ~54 EUR/MW/day; leaders 180–218. Direction hit 47–49% vs 62% at 20 MW. Leaders have no new trick. | Invalidates P(1st)≈0.95, pilefull, "v2rs beats rivals"; mechanics stay valid. | LIVE |
| 17 | Quick 60 MW tests (assistant, 38 d) | 38 d @60 vs 211 d @20 | Mean/day 4.3k → 3.6k; hit 62% → 51%. Small-position days: +2.3k @20 vs −5.4k @60. Turning off fuel-trailing: no change (~3.9k). | No fix. | LIVE |
| 18 | Wind-level overlay (D1/live60_diag) | 51 d @60 | no_wind +2,268/d (t 1.55, drop-top5 −344). Wind overlay corr(wind, residual) −0.39; archive gate −261/d (t −1.59). Thermal-nuc active 3 of 51 days. | **Switched off 00:25 CET** (the only verified change). | RECLEAR (inverted Ŝ) |
| 19 | Overlay/size replays at 60 MW (live60_diag) | 51 d | Drift k 1.0 +891/d (t 1.10). Tilt +10 (hindsight) +4,776 (t 1.59). 60 MW − 3×20 MW: −7.9k/d, t −1.03. Hit hours 0.464 vs 0.558; corr(Ŝ, s) in hour 0.007 vs 0.183. Losses mostly at night, |Ŝ| ≤ 10; same bucket was +310/h before July. | No overlay/tilt/threshold to deploy. | RECLEAR |
| 20 | R1: correct Ŝ by recent error | live from 15 Mar; archive 550 d | Live: 20 MW 190 → 230–255 EUR/MW/d; 60 MW 18 → 67–87 (t 0.8–1.8). Bot already has drift (weight 0.5). Sign flips lag 3 vs 4; loses on archive at 180. | **KILL** | LIVE + HIST |
| 21 | Online retraining `v2a_pure_fast` / `v2a_fast` | Aug–Sep 2025 (60 d); Oct–Nov (52 d); Jan–Apr 2025 | In-sample +560k (t 2.41), hit 0.548 vs 0.505. OOS Oct+: +173k (t 0.56), ex-top5 −259k. Mar 2025: −25k (t −0.09) for pure_fast, +107k (t 0.48) for fast. Mar–Apr fast +211k (t 0.77), ex-top5 −148k. | **KILL** (not deployed). The pre-registered archive sign check was never run. | RECLEAR |
| 22 | `load_solar_anom` overlay | 2025, 60 MW | +918/d (t 1.16), +358k total; Aug–Sep +304k, last 86 d t −0.41; combined z 1.52 < 2. | **KILL** | RECLEAR |
| 23 | Night block 00–05 UTC off | live 60 MW | crowd_adapt: night block −196,598 over 76 d at −9.9 EUR/MWh net; `night0` +891/d over `r2_h13` (7/1 months). Fork cites −179k over 250 d, ~0.7k/d saved. Other thread's `nonight` / `night20` log is mixed (December +11.8k/d, `night20` January −9.3k/d). | In production (re-enabled 00:50 CET as lead's decision, e43a749). | RECLEAR + LIVE |
| 24 | crowd_adapt variants (harness) | 549 d @60 hist; 76 d live replay; 165 d market_full | Hist: nothing beats base at gate; `crowd_k_mult=3` −571/d (t −4.55), `crowd_cost=8` −2,566, `night_damp=0` −4,058. Live 76 d: v2rs +191k vs v2rb (no aggression) +61k (−130k). 165 d R2: nothing beats live H13+nonight (+1,718/d) at t ≥ 2.5 (best `night0` +154 t 0.78). **Harness bug:** `market_eval.py:182` filters D−1 release on 162 of 165 days, so v2r-stage mechanics were not exercised. | KILL / no gate pass. Aggression removal (agg_off, passive) loses. | HIST + RECLEAR |
| 25 | Crowd tax: Ŝ_eff = Ŝ − c·net_hat (`sf_r4_br`, `sf_r5_nh`) | 60a/60b live 07-31..01-27; 81 new days 01-28..04-25 | Ŝ still predicts the fundamentals spread; the target now contains −K·net, K ≈ 0.029 (≈0.022 realised + 0.007 DA), t −40. Residual sd 14–16 → 21 from Aug 2025. Crowd net sd 165 → 470–500 MW, 18–20 MW per EUR of Ŝ. So the crowd takes ~52–58% of each EUR of Ŝ edge. Candidate #1 proxy: A→B +2,839/d (t 0.84), B→A +4,335 (t 1.92). **New data:** proxy −3.4k/d, re-clear −1.85k/d; F1/F2 t −0.01/+0.56; does not beat constant-long control. | **KILL at 60 MW**; sf_r5_nh pre-registered to be re-run on first ~10 days at 180. | PROXY then RECLEAR |
| 26 | "Trade only strong-forecast hours" | live | Dropping hours with forecast <5/<10/<15 EUR: −631/−1,080/−2,099 EUR/day vs active. | KILL | RECLEAR |
| 27 | Hot-swap objections (fork) | see §4 | All five objections already tested or stale. | No change. | — |
| 28 | Quick candidates at D3 | live 60 MW | D̂ bias correction by live trend; "don't sell against positive spread": failed the gate. | KILL | LIVE |
| 29 | Copy-the-leaders variants (D2) | 60 MW | Fail at 180 MW. Leaders' rules not replicable from public data. | KILL | PROXY |

---

## 3. What was learned

### 3.1 Top-5 and rival teams (what the data show)

**Ranking and PnL by phase**
- **20 MW, to 05-17 (137 d):** Mixstars 659k, we 641k, Els 636k, Pastikari 566k, aLLMonds 561k.
- **Game state 06-02:** Els 807.7k, Mixstars 783.0k, we 737.8k, aLLMonds 736.4k. **06-21:** Els 801.2k, Mixstars 794.8k, we 780.8k, aLLMonds 772.8k.
- **60 MW, rivals_60 (73–76 d, 07-31..10-11/14), EUR/MW/day:**

  | Team | EUR/MW/d | Team | EUR/MW/d |
  |---|---|---|---|
  | aLLMonds | 139 → 168 (final) | Watt Street | 76 → 92 |
  | gex | 125 → 150 | Margin Call Me | 109 → 90 |
  | Els | 98 → 117 | Mixstars | 36 → 25 |
  | fritezovane | 103 → 115 | **We** | **29 → 19** |

  Oracle capture: we 3% at 60 MW vs 20% at 20 MW. Rank 5th on 1,030k with aLLMonds 1,481k.
- Over the 60 MW phase we made about +100k and the leaders +320 to +420k (23:14 UTC check). Later: 6th at 999k vs aLLMonds 1,499k (gap about −500k, doubling in ~30 days).
- D3: 14th of 21 teams at ~54 EUR/MW/day; leaders 180–218 EUR/MW/day (about the same as before 60 MW).
- Monthly at 60 MW, EUR/MW/day (we / aLLMonds / gex / Els): August 73 / 259 / 231 / 195, September 0 / 120 / 64 / 45, October 56 / −86 / 54 / 14. July and August are buy months: full_buy gives +526 and +251 EUR/MW/day. Rivals take them; we don't.

**Where the gap comes from (D2, leaders60)**
- Normal days (32): we +215k, aLLMonds +143k, gex +129k, Els +84k.
- Trend days (20): we **−169k**, aLLMonds +389k, gex +270k, Els +198k.
- Six wrong-side days make the whole gap (+276k): 08-24 (sold into a +95..+209 solar rise), 08-19 (bought into a −112 wind drop), 08-26, 09-07, 09-14, 09-19 (mostly wind).
- Direction hit: leaders about 70% (day-sign 0.77 aLLMonds, 0.71 gex/Els at 20 MW spring); we 49% (day) and 46–47% (hour) at 60 MW, 55–62% at 20 MW.
- **Leaders are not structurally long.** Implied MW at 60-scaling, spring (avg spread −10.5): aLLMonds −40 MW, gex −45, Els −42. August (spread +7.9): aLLMonds +17, gex +30, Els +25.
- Paired diff (us − team) at 60 MW: aLLMonds −9.3k/d (t −1.57), gex −6.5k (t −1.33), Els −4.2k (t −0.96). **No |t| > 2.** Earlier quick test: at 20 MW aLLMonds − us −0.1k (t −0.15), at 60 MW +8.2k (t 1.2).

**Estimated strategies (all inferred from daily PnL; see "limits" below)**
- Shared skeleton (rival_proxy, rivals_60 OLS on daily PnL): sell-skew, plus full side after a strongly negative D−1 morning (`lagAM` sign, threshold c), plus a fundamental, plus hourly bias.

  | Team | short | hour bias | fundamental | R² | c (sell if am(D−1) < c) |
  |---|---|---|---|---|---|
  | Mixstars | 0.70–0.79 | 0.29–0.52 | 0.06–0.25 | 0.72 | −550 |
  | aLLMonds | 0.14–0.41 | ~0 | 0.55–0.69 | 0.65 | −400..−500 |
  | Els | 0.23–0.42 | 0.16–0.34 | 0.33–0.55 | 0.7 | −200..−550 |
  | gex | 0.60–0.66 | 0.18–0.21 | 0.25–0.34 | 0.9 | −600..−800 |
  | Gaians | 0.07–0.19 | 0.04–0.19 | 0.53–0.71 | 0.8 | −550 |
  | Watt Street | 0.67–0.70 | 0–0.19 | 0.14–0.20 | 0.75 | almost always short |
  | Pastikari | 0.12–0.26 | – | 0.28–0.33 | 0.3 | unexplained |
- Proxy fit corr/R²/OOS: Mixstars 0.80/0.64/0.84; Els 0.77/0.60/0.87; gex 0.85/0.73/0.89; aLLMonds 0.75/0.56/0.70; Pastikari 0.56/0.31/0.42. Mixstars proxy vs real, 30-day windows: corr 0.17–0.60, overall 0.43–0.45, below the 0.5 threshold. The monitor rule (Mixstars − us > 10 EUR/MW/day over 30 d) **fired at +45**.
- The proxy's "fundamental" input is **our own Ŝ**. R² 0.6 means about 40% is unexplained.
- **Exactly-readable full-side days** (PnL = cap·Σspread): Mixstars 27/137 (~20%), Els 60, gex 29. The 88 full-side team-days in the self-check were all consistent.
- Order mechanics (orders_decode, 60 MW, partly certain): leaders **buy at 1200** (aLLMonds, Gaians, Bazar, Watt Street, Margin Call Me) and **sell with limits just below DA** (aLLMonds −8 [−15,−6], gex −6, nahé op(i)ce −12, Lambda Mačka −15, Optimize −72). qs595 is symmetric ±15–20 around DA. Mixstars market-sell share 0.79, Els 0.26 (weak hint only).
- **Scaling to 60 MW:** ≈3× (Margin Call Me, Pastikari, Gaians, gex, Watt Street, Bazar, fritez, Els 2.7, aLLMonds 2.7); not scaled: Optimize 0.96, U235 1.3, qs595 1.4 (holds 20 MW, verified exactly), 2Good 1.5, **Mixstars 1.5**, Lož 1.6. All-or-nothing 60 MW days: Bazar and Watt Street 100%, gex 83%, aLLMonds 60%, Gaians 40%; Mixstars/Els/2Good/Lož/Pastikari 0–3% (ladders or partial sizes).
- **Limits:** only daily PnL is public. Orders from curves cannot identify Mixstars/Els limits (swap-equivalent fills); orders at plant-grid prices (~0.8% of ours) and market buys at 1200 are invisible in the curve; 60 MW attribution unique for only 34% of team-days.

**Adaptation speed (evidence)**
- **Herd at 20 → 60 MW:** within one phase change the sell herd dissolved. Full-sell teams after D−1 ≤ −800: 6.2 → 1.5; after −800..−300: 4.1 → 1.1. Groups of ≥3 teams with identical PnL: 18 of 30 days at 20 MW, 0 in the last 14 days and 3 in 30 days at 60 MW. Full buy after positive D−1 stayed (2.1–2.3 vs 0.9–2.1). The "clone cluster" before 60 MW had 10-team identical PnL days (06-08, 06-14, 06-19; also 05-16/17).
- Teams that stay full go to the full 60. Els and Mixstars left the full side altogether; they changed rule (less permanent short, more fundamental/hourly).
- The cluster rotates: 18 different teams in 30 days.
- rivals_60 estimate for P(adaptation, i.e. herd N≥5 not renewed at 180) ≈ 0.8. This is a judgement, not a measurement.
- The cause of leaders' skill was **not** found: they "play daily direction", no new trick, no identified signal source.

**Crowd model**
- N_sell ≈ 1.2–1.5 (range 0–3), N_buy ≈ 2–2.2 (0–4) at 60 MW. At full cap at 180: F̂ ≈ −220/+380 MW, DA shift ≈ 1.5–3 EUR/MWh (rivals_60) vs ~1 EUR/MWh (crowd180 live60). Do not enable crowd correction at N ≥ 5.
- Crowd net at 60 MW: others_net −27 ± 313 MW/h (orders_decode, 35 d) or +315..+463 MW (3 finished days, SF 3), so the sign is not stable. Net |Fc| 74 MW/h vs 62 at 20 MW.
- Crowd shape (SF 3, 135 d @20): split-half corr 0.88–0.97; variance 9% by hour / 66% by day; EWMA 7-day half-life is the best level predictor (OOS R² 0.34).
- Contradiction between 3 estimates of crowd size at 60 MW: crowd180 (74 MW/h), `sf_r4_br` decoded net sd 467–503 MW, orders_decode net −27 ± 313 MW/h. These measure different things (mean absolute flow, sd of net, mean of net) but the reports do not reconcile them.

### 3.2 Own price impact k and sizing for 180 MW
- **DA impact:** K_DA_live(180) = 0.0078 ± 0.0002 EUR/MWh per MW (hist 0.0086). Our own fills move DA 0.0084 ± 0.0004 per MW. At 60 MW our shift 0.38 EUR/MWh.
- **Realised impact (live_impact):** K_real phase60 −0.0205 ± 0.0021, phase20 +0.0016 ± 0.0030, pooled −0.0149 ± 0.0018. Others' flow −0.0167 ± 0.0023; own flow +0.0114 ± 0.0155 (own is not identified).
- crowd_mech: within our own position (day FE) −0.036 ± 0.025 per MW (t 1.5).
- **180 MW:** estimated ~1.1 EUR/MWh vs bot's model 1.56; cost ~3.9k EUR/day; mean >5 EUR/MWh on none of 146 days. Cap 150 costs 3.8k/d, cap 120 costs 8.3k/d. The bot's current sizing is "practically optimal" among variants (±0.1–0.4k/d). `size_k` also failed even at the 60 cap. **Conclusion: keep the book at 180.**
- Sizing in the bot: q = min(cap, |Ŝ|/0.039): full 60 MW already at |Ŝ| ≈ 2.3 EUR, so sizing is essentially binary (live60_diag: ladder saturates in both regimes).
- **Contradiction (important):** `sf_r4_br` reports the crowd's K = 0.029 on net team position, which taxes ~55% of edge. Crowd A v1 says kk 0.035 total. crowd180 live60 says the crowd did not scale, so the tax at 180 would be small. SF 4a, crowd180 and live_impact do not use the crowd net decoded by `sf_r4_br`. The report `sf_r5_nh` states that 75–80% of remaining score is at 180 MW and the mechanism predicts the live Ŝ-sign book turns negative there. It also calls its own proxy "nearly circular". So **no direct test of crowd tax at 180 MW exists.**
- "Others eat edge" (SF 2a): live slope of spread on Ŝ is −0.22 below the zero-team one (t −16), growing Jul −0.29, Aug −0.31.
- Pre-registered 180 MW checks: (a) orders_decode reopening criteria (≥10 days); (b) `sf_r5_nh` re-fit of K on the first ~10 settled 180 MW days (if sd(net) > 1 GW and K·c1 > 1); (c) crowd180: revisit if mean |Fc| > ~500 MW/h for several days with significant DiD; (d) pilefull conditions.

### 3.3 Diagnosis the thread settled on
- At 20 MW (to 05-17) we were competitive, with the highest profitable-day share (0.68). The break in direction hit (63% in June to ~48% since July) happened **before** the 60 MW switch (07-31), per rivals_60 FINAL and `sf_r4_br` (monthly residual sd 14–16 → 21 in August, which it ties to crowd position). The parent flagged "what changed in July 2025" as not investigated.
- live60_diag: skill falls in time by label: v2rs 16.7k/d (hit 0.61) → fuel 18.2k → +wind 7.5k (0.52) → +thermal 3.8k (0.50) → −fuel 5.8k (0.43); shape-corr inside the day 0.19 → 0.03–0.07. A constant daily shift cannot change it. So it is a base-model drop or a regime change, not the overlays.
- Our DA − D̂ = +26 EUR at 60 MW vs −5 at 20 MW. We fill 94% of hours; the fill filter that protected us is gone. Fill buy/sell 0.75/0.78.
- crowd_adapt live decomposition (76 d @60): full fills (≥55 MW) +154k, partial (<35 MW) −70k, night (00–05 UTC) −197k, solar (10–15) +222k, evening +86k. Net `slope(spread ~ our_mw)` +0.0036; `s_resid` slope −0.19, i.e. fundamentals edge +13.2 EUR/MWh on full fills, crowd/residual −10.9, net +2.3.
- 1,160 rounds remain (about 440 at 60 MW and 720 at 180 MW). If we keep playing as in the last 39 days P(1st) ≈ 0 (the audit's 0.001 is overconfident since the leader difference has t ≈ 1.2). If Ŝ recovers to spring level, 11–15%.

---

## 4. The "Strategy.py Hot-Swap Objections" fork

- **Origin:** forked at about 01:19 UTC from the parent at the `load_solar_anom` check. The user pasted objections "someone sent me" (Slovak, probably from a teammate or another AI) and asked: "is it a fix or what is it? do we need to deal with it?"
- **Content of the pasted objections:** (1) the local `bot/strategy.py` still has `NIGHT_OFF_UTC = frozenset(range(6))` while origin/master removed it (commit 6603dbe), because it "cost ~70k EUR in winter rounds"; `git pull --rebase` needed. (2) v2rs sizes via v2's q = min(cap, |Ŝ|/0.039), so full 60 MW at |Ŝ| = 2.34 EUR, and half of the orders go +20 EUR/MWh more aggressive (`OFF = 20`); the v2 model under it is frozen on 2023–24. (3) A QMAX_MW cap can be done in `bot/strategy.py` by editing `brief["order_constraints"]` before `decide` (prepared diff `research/sf180_search/qmax60.diff`). (4) OFF, FRAC and K_REAL can be wrapped/overridden from `bot/strategy.py` and hot-reload next round without restarting `bot/run.py`.
- **Resolution (01:20 UTC, run 1):** "partly true, partly stale; no need to deal with it now." Per item:
  1. **Night filter: stale.** Dominik turned it off at 00:22 (6603dbe) and back on at 00:50 as the lead's decision (e43a749); it is on master and live (`...-h13-nonight`). Later tests: night hours lost −179k over 250 days, switching off saves ~0.7k/d.
  2. **Aggressive sizing:** arithmetic correct, but smaller books lost (cap 150 −3.8k/d, cap 120 −8.3k/d, `size_k` failed even at the 60 cap); our own impact is smaller than the bot assumes.
  3. **Offset +20:** H13 live since 00:29 (|Ŝ| < 13 → offset +10).
  4. **Frozen v2 model: the real cause**, but the only direct fix (online refit) failed out of sample (March and Oct–Nov t < 1).
  5. **Hot swap:** technically true (file reloads next round) but says how to deploy, not whether the change is good. Overriding `strategy_v2rs.OFF` or `ladder` at runtime is fragile. `qmax60.diff` is exactly the cap variant that lost.
- **Run 2 (01:23 UTC), "so? what do you do with it?":** "Change nothing." It supplied a reply to the sender: night filter returned at 00:50 (e43a749); smaller book tested and lost; offset reduced by H13; frozen model is the real cause but refit did not pass; ask for a concrete variant to test on March and the autumn.
- **Unverified points:** the fork did not itself re-run tests; it relied on earlier results and on commit/log facts in the parent. I did not verify the commit hashes in git or the "~70k EUR" claim in the objection. In the fork's reply, the item "Job nothing after 03:30" is not repeated.
- **Open:** whether `bot/strategy.py` hot-reload plus an in-memory `_OBS` is safe: sf_oos_adaptive notes that `_OBS` is in memory only, so after a restart the online fit stays off for 30 days; a disk backfill would be needed before any swap.

---

## 5. Open questions and contradictions

1. **No direct measurement of the crowd tax at 180 MW.** `sf_r4_br`/`sf_r5_nh` say the crowd takes ~55% of public edge (K 0.029, t −40); crowd180/SF 3/SF 1a say the herd dissolved and the net flow is small and uncorrelated with spread. Both are consistent with the data they use, but the final recommendation (do nothing) rests on the second. Day-level K is confounded (crowd180 within-day estimate rejects −0.0195).
2. **P(1st) numbers changed repeatedly:** 0.97 → 0.75 (22:12) → ~0.95 (crowd C, with scenario weights chosen by the agent) → 0.001–0.15 (D3/D2). Proxy was built on 20 MW data where we looked best. The assistant's 22:19 admission: "no new edge; 180 MW is a reasonable bet".
3. **Contradicting statements about the fix path:** the thread stays on "no deploy" and "do not change the 180 MW book", while the user twice demanded fixes. No candidate has |t| > 2 anywhere except in-sample.
4. **The origin of the direction-hit drop in July 2025** (63% → 48%) was never identified. `sf_r4_br` ties residual noise to team position at 60 MW but the break is also seen at 20 MW in July.
5. **How leaders reach ~70% direction hit** is unknown. Not decoded from curves (Mixstars/Els limits are unidentifiable) and the proxy uses our own Ŝ.
6. **Fill filter vs D̂:** a better DA model loses (SF 2b) — our noisy D̂ is a feature. This conflicts with the sf_r4_br view that bias in D̂ is a crowd effect. SF 1b measured D̂ bias −6.6 ± 1.3 EUR (85% regime); SF 2b +6.4 (5.6 seasonal error, 0.8 teams).
7. **Overfitting by selection.** Wrong-side-fix: +613k in the window it was chosen from, 9 variants; OOS t 0.56; March −25k. `sf_r5_nh` F1/F2 proxy +2.8k/4.3k per day turned into −1.85k/day on new data. This pattern repeats and the thread's own gates caught it, but the assistant first recommended deployment on a single window.
8. **Harness bug (crowd_adapt):** `market_eval.py:182`/`live_market.py:92` drops D−1 on 162/165 live days, so v2r-stage replays (lag-1 etc.) are silently the plain v2 strategy there. Do other replays that depend on D−1 inherit this? Not checked (only the replays using `live_market`).
9. **Data gaps:** the dashboard/VPN were down from ~00:59 CET, so the 60 MW analysis ends at 10-11/14 (60 MW data) for most agents; note-mcp was unreachable for hours (stale `sf-own-impact` and `sf-rivals-60` notes). Crowd A was blocked until 02:43 CET and still running.
10. **Process violations:** SF 4a (and SF 3 earlier) used the game API key directly, which shares the rate limit with the live bot (two 429s); the assistant said it would add a prohibition. Whether that was done is not visible.
11. **Time frame:** the deploy window "00:30–03:30" is the team's plan, not the organiser's. Rivals can change at any time; no organiser rule on strategy changes was found in what I read (I did not read the full kit).
12. **Ambiguity of the "60 MW diffs":** one agent says leaders earn "about 200 EUR/MW/day, the same as before" (D2), another (rivals_60) gives 139–168. D3 gives 180–218. They use different windows and teams.
13. **Terminology confusion with the user** (phases, "model trained on old parameters", "go for the win") came up several times. Important for the later judges: the user may not be fully across what was tested.

---

## 6. Collector notes

- Almost every candidate was evaluated on a single window chosen with hindsight, or on proxies; the ones that passed in-sample (wrong-side-fix, tilt, overlays) all failed on the first different window. This suggests a systematic selection/overfitting problem rather than a lack of ideas.
- The thread never tested a **structurally different** approach (e.g. a day-direction model, sizing by day-level confidence, trading only mixed days). The closest are the day-level/tilt ideas, labelled "hindsight". Direction on trend days is where the entire gap is (six days), so the decisive question is how the leaders get it.
- Everything is conditioned on the Ŝ model (trained on 2023–24, no teams in the history). The gap analysis attributes the loss to "Ŝ skill / regime" but never replaces the base model. The only replacement tried (online refit) was selected on the same window.
- The crowd analysis took the most agent effort and ended in "no action". Yet the crowd explanation of the 60 MW loss (`sf_r4_br`) was the only mechanism with t ≈ 40 evidence, and the thread's later reading ("probably not the main problem") rested mostly on crowd180's smaller crowd count. Both can hold at once.
- The rivals' strategy readouts are PnL-regression fits against a benchmark built from our own Ŝ; they should be read as "daily direction is predictable from public data", not as strategies. The user raised the same objection at 22:48.
- Survivorship in P(1st): scenario weights were the agent's own, and the Mixstars proxy was more correlated with us than the real team. The 0.95 figure fell apart at 60 MW within hours.
- 20 MW results are consistently different from 60 MW results (hit rate, small-position days, D̂ fill filter, herd size). Conclusions drawn at 20 MW were reused for 60/180 MW several times and had to be retracted.
- The 180 MW sizing check (SF 4a) uses a linear impact model on 146 days of ≤60 MW data; nobody measured impact at the cap. Cost estimate ~3.9k/d at 180 MW is about the same size as the 60 MW fix candidates the thread rejected.
- Many results are labelled by `t` between 0.5 and 1.9 with ~50 independent days, so power is too low to tell most of these ideas apart from zero. "KILL" is often "not proven", not "disproven" (the thread itself flags several this way).
- The leader gap rests on six days; the leaders' 70% day-direction hit over 50 days is also compatible with luck (t about 1.2 for the paired difference).

### Late addition (unverified, outside this file's scope)
A peer session ("Why We Suddenly Outperform Leaders") messaged at ~01:50 UTC. It says full all-team data now sits in `data/krejzac/` (523 days to 2026-06-07, gitignored). It also says we are −158k vs the field median over 2026-05-10..06-07 (19 d), the same size as Aug-2025 (−211k) and Feb-2026 (−176k), while leaders made +340..460k. I did not check this data or those numbers. If true, drawdowns recur, which bears on the "July 2025 break" in §5 item 4.
