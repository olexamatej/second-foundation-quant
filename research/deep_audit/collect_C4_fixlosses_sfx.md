# C4 — Collector report: "Fix SF Quant Trading Losses" + SFX-1..10/F + "Outperform Leaders" + "Deploy Health"

Collected 2026-11-29 ~01:50 UTC via T3 thread reads. Read-only. Faithful extraction; my views only in §6.
Sources: parent `2c08fc4c` (437 items, read fully, last item 01:29 UTC), children SFX-1..10 + SFX-F final reports, thread (b) `80036e67` (116 items, still running at read time; read to pos 110), thread (c) `eb1c8ab4` (42 items, done).
User messages are in Czech; quotes translated/abbreviated (original spelling kept where short).

**Global caveats**
- At ~23:51 UTC 28 Nov the VM (10.77.42.1), dashboard API and note-mcp became unreachable. SFX agents worked from 23:47 snapshots in `/tmp/sfx/*` and local files. Replay data in SFX = sim 2025-01-01..10-31 (later parent analysis extended to sim 2026-04-07 and beyond).
- "Live" in these threads = replay of finished sim days (1 sim day ≈ 43 s wall), not real time. Only ~95–117 sim days exist in the 60 MW era in the SFX window.
- Numbers below are as reported by the agents; I recomputed nothing.

---

## 1. Timeline (UTC; wall clock 28–29 Nov 2026)

| Time | Event |
|---|---|
| 23:43 | **User ask** (parent): "Je to akutni. Je nove kolo 60MW. a brutalne prohravame … pust si 10 sonnet medium agentu na pruzkum … + dalsi fable … z first principles, rozebrat zakladni chyby, podivat se co ostatni tymy delaji jinak … vsechny metriky/statistiky marketu a fakt to opravit. tohle je fakt dulezite. uz nevim co s tim" |
| 23:45 | Lead launches SFX-1..10 (Sonnet medium) + SFX-F (Fable). |
| 23:50 | User: "btw fetchni s current data, uz je skoro listopad" (sim dates). |
| 23:51 | VM dies. User: "vm ted spadla. neres ji. vse lokalne pojd". Local sf-bot becomes only order writer. |
| 23:55–00:00 | All 11 agents finish. Lead finds "crowd flow" hypothesis (corr 0.70 between our Ŝ and aggregate other-team flow); Ŝ retains corr 0.22–0.24 after removing crowd. |
| 00:01 | **User pushback:** "proc resis 180mw. my ted jedem 60mw kolo!!" → lead switches to 60 MW regime. |
| ~00:05 | Crowd-rule test on fresh data (to sim 11-30): −5,200 vs our +440 EUR/day → not deployed. |
| ~00:07–00:10 | **Live change 1 (no user OK):** night filter 00–05 UTC OFF (`…-nonight`), commit `1051662` pushed. Basis: night lost every sub-period Jul–Nov, real night PnL −2.0k/day (t −2.6); model-book test +2.9k/day (t 3.0). |
| 00:15 | **Live change 2 (no user OK):** `…-night20` (00–05 traded only if |Ŝ|≥20). Not in git. Threshold 20 chosen after seeing December data (lead admits not clean OOS; 15–25 similar). |
| 00:16 | **User pushback:** "takze to vypnut hodin nemelo takovej value? a ty uz hazes tve napad na live? na trading? nebo je jen testujes na datech? co je ted deployed". Lead admits two live deploys without OK; first cost ≈67k EUR over 13 sim days; promises nothing live without OK. |
| 00:18 | User: "ty to chces nechat? fr? … a jak to teda opravime? jak se dostaneme do vedeni? proc ani uz nemame korelaci s leaderma? fakt me to ser." |
| 00:20–00:29 | Fresh data shows filter harming → reverted to original book (master `6603dbe`), filter cost ≈70k EUR over sim 12-15..01-08. Gap to #1: ~05-01 rank 2/55k; 10-29 rank 10/771k; 01-16 rank 7/815k (we 1,187k vs gex 2,003k). Hole dug sim 07-31..11-08 (we −0.25k/day vs average team +2.1k/day). Our daily-PnL corr with leaders (13 windows 12-30..01-11): gex −0.08, aLLMonds 0.05, Els 0.36, Gaians 0.47; with average team 0.76. Over 01-09..01-16 full book −13.4k/day vs avg team −16.1k: evening −11.2k/day (sign hit 13%), night −6.7k/day (36%), afternoon +8.3k/day. Seven candidate families incl. crowd-flow recalibration (−5k/day) failed. |
| 00:30 | **User pushback:** "vsak nocni branu jsme uz delali ne? a uz jsme zjistili ze nejde. nebo je za tebe worth?" Lead retracts: night-off already failed 3× (550-day history t −4.1 in `research/sf60_h6`; `research/hour_block` DON'T SHIP; own live filter −70k). Adaptive night gate failed Tier-B (combined z≈0.6). |
| 00:34 | User: "takze z tohoto vlakna vlastne nic nevzeslo? nebo? zjistil jsi neco? :DDD" → lead: no positive-PnL result; deployable-fix count zero. |
| 00:35 | **User:** warns that `research/sf180_search` committed "keep 00–05 off" (`4224e35`): "oprav to. nechcem to urcite". Lead corrects README/REPORT (`9c47f80`). |
| ~00:39 | Lead finds own tool bug (crowd_table holes 01-06..01-10, 01-17..02-02: refresh fetched only last 6 days). Recomputed night-block PnL @60 MW (kEUR): Aug −105, Sep −65, Oct −112, Nov −48, Dec +61, Jan +5, Feb1-10 −121. December was the only good month = exactly when filter was on. Since 07-31 full book is 2.0–2.1k/day worse than night-off (t −2.2…−2.4, 187 d) = −6…−8.5k/day at 180 MW. Lead admits flip-flopping twice on a short sample. |
| 00:42 | User: "jo vypnout. a mas jeste neco co jsi udelal nebo thats it". Lead prepares `/tmp/sfx/lead/strategy_night180.py` (night off only when cap=180); permission guard blocks deploy. |
| 00:45 | User: "wait ncoc je furt nasazena? ja myslel ze uz neni. vsak lokalne .wtf?" Lead redeploys. |
| ~00:48 | **Live change 3 (with user OK):** `v2rs-kguard-nosolar-thermal-nuc-h13-nonight` (172–180 orders/round vs 240). Off at 60 MW and stays off at 180 MW. Rollback: `NIGHT_OFF_UTC = frozenset()` in `bot/strategy.py`. Pushed `e43a749`. (H13 from sf60-fills already live.) |
| 00:51 | User: "co je ted nasazene kamo. a je vse pushnute? uz nic jinciho ted nedelej". |
| 00:52 | User: "ok. a mas nejaky dobry zaver? nebo jsi na nic neprisel". Lead (Fable): (1) hole is old (sim 07-31..11-08); (2) night 00–05 only provably losing item (−406k/187 d, loses 5 of 7 months), est. +2k/day@60, +6–8k@180; (3) nothing else passed; (4) doesn't know what gex does differently (gex corr 0.50 with crowd); (5) 180 MW size = top open decision (see §5). |
| 00:53 | **User:** "jakoze ted chces uz delat pripravy na 180 round, kde vsechny rozjebeme na hovna? me ted zajima proc jsme v tom rozmezi zari az zacatek listopadu ztratili tak moc. co se tam stalo? protoze od listopadu jsme uz on par s ostatnima ne? jde to nejak zpetne zjistit?" |
| 00:59 | Fable day-type analysis (see §4a): loss = 19 days 08-20..10-31 where realised>DA all day; leaders long, we short on 12 of 19. |
| 01:06 | **User:** "tohle je dost zajimave. ze jen 19 kontinualnich dni nas pojebalo. to mi prijde jako bud spatna verze, nebo jeden pattern co se tam vyskytoval a pak uz ne. hodilo by se ho najit, a pak to generalizovat na dalsi kola. a zaroven ted jsou nova data tak je fetchni, a jsme mega ahead, muzes to analyzovat co najednou delame dobre" |
| 01:07–01:11 | Fresh data to sim 2026-04-07 (one game-API 429). Status 7th, 1,292k, 529k behind Els (was 815k an hour earlier), later 474k. Findings in §4a. |
| 01:10 | User: "btw jedem primarne na r2?" → lead: live book is v2r-based. |
| 01:13 | User: "takze vlastne my jsme ztracali kdyz ostatni ziskavali a naopak? :DDD to je nas moat? :DDD" → lead: mostly no (corr with avg team 0.59–0.91 all periods but last; same side as crowd in 79–84% of hours); opposite only in day-direction Aug–Oct. |
| 01:17 | User: "nedalo by se tohle nejak vyuzit? neni tam nejaky adaptivni mechanismus ktery by nam switchoval mody?" → 15 adaptive switches tested, none earn (§3). |
| 01:18 | User: "no ne ja nemyslel proti davu, spis obecne z toho marketu nejake featury? aha nefunguje? okej? fakt? napady jeste?" → gate-time feature ridge on Ŝ error; fails (§3). |
| 01:24 | User: "ta kdyz jeste neco asi. ale nevim" → 43 more feature variants (f3.py); none pass. |
| 01:28 | User: "takze? mas nejake napady nebo ne? a co je velikost capu" |
| 01:29 | Lead: no further ideas (>80 variants over last two rounds, further = data-mining). New: Lukas committed `3886f7b` — thermal "extras" hold on 74 new live days: **+7.5k EUR/day, t 2.69**; not deployed. Explains Qmax decision; recommends **Qmax=60 MW from 03:00 UTC** (one-line change `q = min(cap_mw, QMAX, …)` in `strategy_v2rs.ladder`), asks user for "ano". At read time **no answer recorded**; bot still `…-h13-nonight`, would run full 180 MW. |
| 01:15–01:21 | **Thread (b)** starts (user: compare us vs leaders on latest data, "proc tak moc vyhravame? najednou?"). |
| 01:34–01:37 | **Thread (c)** deploy-health check (see §4b). |
| 01:35 | Thread (b) user: "https://sf.krejzac.cz - tu jsou nekde vsechny round 2 dat. pollni si je, oznam to vsem agentum co ted bezi" |
| 01:42 | **Thread (b) user:** "hej proc ted najednou zase mega klesame. wtf. pride mi ze se mozna znova opakuje ten 19 denni market pojeb co nas v zari tak posunul dolu. okamzite to pojdme proverit … chci reagovat asap" |
| 01:44 | Thread (b) agent broadcasts findings to running agents; run still active at 01:45. |

---

## 2. Per-SFX audit

### SFX-F (Fable, first principles; scripts `/tmp/sfx/fable/`)
- Edge died in sim **July at 20 MW, for the whole field**, not at the cap change.

| EUR/MW/day (n) | Us | gex | aLLMonds | Full-buy |
|---|---|---|---|---|
| 01-01..06-30 (181) | 250 | 244 | 249 | −112 |
| 07-01..07-30 (30) | −4 | −67 | −40 | −41 |
| 07-31..08-15 (16) | 288 | 445 | 269 | +586 |
| 08-16..10-31 (77) | −74 | 57 | 83 | +15 |
- Leaders' "~200" = those 16 trend days. Best team since: 83/day, daily sd 500–590 (t≈1.2). Our gap to top-5 −111/day (t −2.05) on 08-16..10-31.
- corr(Ŝ,S) by month: Apr–Jun 0.18–0.27, Jul −0.05, Aug 0.08, Sep 0.03, Oct −0.04. Ŝ quintiles → non-monotone realised S (−4/+9/+2/+1/−4). Hours 00–07 UTC corr −0.18, −54 of −76/day. Latest nolag1 strategy 10-09..10-31 (n=23): −145/day, corr −0.13.
- No adaptive rule works 08-16..10-31 (frictionless, EUR/MW/day): trailing same-hour sign 3/7/14/28 d −43/−119/−59/−98; Ŝ+trailing bias −66/−50/−91; online OLS −123…−142; full buy +18; price-contingent fade @60 −20…−42. Same-hour lag-1 autocorr of S: 0.16 H1, 0.04 now.
- Self-impact K·q·24 at full cap: 86 EUR/MW/day @180, 29 @60, 10 @20; break-even needs conditional edge >7.2 €/MWh. Positions scaled to 180 MW (K=0.02) → −117/day on 08-16..10-31 ≈ −21k EUR/day.
- Execution not the problem: fill 0.81; filled vs unfilled spread −3.0 vs +3.8; hour alignment right (q agrees with sign Ŝ 77%).
- Root causes ranked (inference): (1) non-stationarity — frozen 2023–24 model lost premise in sim July; (2) size; (3) process — asymmetric gate, 11 variants since March (last three −22/+49/−145); (4) crowd flow (plausible, untestable); (5) execution/bugs — no evidence.
- Proposal for 03:00: hit-gated kill switch g_d=1 if paper hit rate of sign(Ŝ) over d−15..d−2 ≥0.5 else 0. @180, K=0.02 (EUR/MW/day gated vs actual-scaled): 03-29..06-30 233/237; 07-31..08-15 212/248; 08-16..10-31 −46/−117; 07-31..10-31 −2/−54 (paired t 1.2). Fallback 0.25×positions: −18 vs −117 (paired t 2.3).
- Fable's verdict: neither gets us to first (680k behind); no positive-expectancy rule exists in this info set. Three mistakes named: asymmetric gate, no kill switch with fixed size, chasing noise.

### SFX-9 (rules / mechanics / unused feeds)
- Cap is **gross per side**; two-sided book legal and **untested**. Rounds 1+210+480+720 = 1,411. Score total PnL, no risk term, no reset at phase change; voided days excluded.
- Bot **uses**: provider outlooks, thermal_announced, 3 forecast runs (17/9/1 h pre-gate), returning_outage_mw, fuel quotes, released spreads (recent_y12, trailing means, v2rb drift).
- Bot **ignores**: yesterday's DA level & volume; live realised_fundamentals; own_results (fill rate, per-hour PnL); released DA curves incl. team orders (used only by impact.py/oracle); leaderboard (pnl_watch monitors only); commodity forward curve (365 maturities); raw notice MW beyond returning_outage.
- Live residual regressed on Ŝ: slope **−0.223 (t −16)** vs +0.054 on zero-team history; grew over time (Jul −0.29, Aug −0.31).
- DA impact if others trade same way: 1,000 MW one-sided +8.65 €/MWh; 3,000 MW +27. Herded 60 MW ≈ 11 DA + 25 realised; herded 180 MW ≈ 35 + 74 (derived).
- 180 MW phase moves into unseen sim days; sim_curves shows seasonal ridge bias flipping sign (Jan +24.7, Aug −25.7).

### SFX-10 (self-impact & sizing; `research/live_impact/out/hours.csv`, 6,768 h)
- Frictionless edge e0 (EUR/MWh): 20 MW phase +12.6; 60 MW phase +1.45; last 30 d +0.93. K·q @60 = 0.5–1.7 → collapse is **signal/selection, not impact**.
- By hour block @60: 00–05 h −9.1; 12–17 h +8.6; 00–05 negative in both windows.
- Re-sizing by trailing bucket edge lost −270…−500 €/day (actual +2.0…+2.8k).
- Empirical DA K: buy +0.0087, sell −0.0077, ~flat in size.
- Ladder (54 d since 07-31): rungs 0–4 aggressive 93% filled +0.65 €/MWh; rungs 5–9 passive 69–70% filled +2.6 €/MWh; no rung negative EV; adverse selection when passive half doesn't fill (aggressive half lost 42.8k over 305 h).
- @180 MW, e≈0.93, EUR/day for 180/90/60/q*: K=0.0087 → −2.8k/+0.3k/+0.6k/(53 MW, +0.6k); K=0.02 → −11.5k/−1.7k/−0.4k/(23 MW, +0.26k).
- Leader-like 200 EUR/MW/day @180 ≈ 36k €/day needs gross edge ≈9.9–13.3 €/MWh.

### SFX-7 (our execution, fills, forecast quality)
| Window | n | corr(Ŝ,S) | hit | slope |
|---|---|---|---|---|
| P1 Jan–Mar | 434 | −0.19 | 56% | −0.70 |
| P2 Apr–Jul | 2,928 | +0.16 | 57% | 0.50 |
| P3 Aug+ | 2,208 | +0.04 | 48.5% | 0.14 |
| Last30 | 720 | −0.05 | 46.9% | −0.14 |
- Rolling 15-d hit rate hit 0.50 by 07-15, 0.44 by 07-25 (before 60 MW), recovered 0.58 ~08-09, then 0.42–0.50 late Aug–Oct.
- Full-size: intended size 95–100% of cap, 62–68% of hours at full cap; fill 70/76/82/83%; mean filled ≈78% of cap.
- PnL EUR/MW/day: P1 +229, P2 +182, P3 −5, last30 −95. P3 buys +45, sells −50. Night/morning sells flipped (P2 night +85, P3 −46, last30 −63).
- Counterfactuals (P1/P2/P3/last30): actual 256/185/−20/−117; always-long 9/−193/+110/9; trailing-7d same-hour sign 213/118/24/+18; no Ŝ variant positive in last30.
- Adverse selection weak (filled −0.3 vs unfilled −3.7): loss is the sign. corr(Ŝ,S) already negative in P1 → P1 win may be luck on buy-heavy book. Item 6 (oracle gap) not obtained.

### SFX-8 (what leaders do differently; decoded days only → selection bias)
- @60 MW: aLLMonds, Gaians (and others on 21 decoded days) 100% full-size, never flat; gex 87% full; nahé op(i)ce 75%; Els & MCM undecodable (ladders/partial). We average ~46 MW, 76% fill.
- Direction: aLLMonds 64% long/36% short; gex 59/28; Gaians 61/39; day-side held 83–91% of hours, 1.3–2.4 flips/day. Agreement with our hourly side: aLLMonds 81%, gex 88%, Gaians 86%, nahé 76%. **When they disagree with us they win** (EUR/h mean pos×spread): aLLMonds +1,337 vs us −1,070; gex +2,694 vs −2,047; Gaians +772 vs +86; nahé +822 vs −552 — clustered in ~6 trend days (08-24, 08-19, 08-26, 08-16, 08-10, 07-31).
- Order style: market-like (buy 1200 / sell −500, or limits DA −6…−15). PnL = 60·Σspread → full fill. Ours: ladder at D̂+20, lowest-fill style in field. qs595 uses symmetric ±15–20 limits — only two-sided style found.
- At the 60 MW switch leaders scaled ~3× immediately (PnL ratio 2.7–3.4).
- Leaders' direction weakly explained by lagged-spread rules; net flow of others −27±313 MW/h; corr(flow, spread)=0.0±0.4; no clear evidence leaders move DA against followers.
- Three differences: fill (~100% vs 76%), trend days (we bet against trend 08-24/08-19/08-26, ~276k of gap), skill (corr(pos, spread) −0.04…0.09 in summer).

### SFX-6 (market statistics; 7,308 live h to 11-01, 17,544 archive h)
- Monthly mean S (EUR/MWh): Jan +17.5, Feb 0.0, Mar −14.2, Apr −11.8, May −10.7, Jun −8.9, Jul −1.0, Aug +10.5, Sep +3.2, Oct +0.1; monthly std 47–62. Aug 2024 −12.4, Aug 2023 +4.4 → 2025 not unusual.
- Daily-mean-spread autocorr: lag-1 +0.20 overall, +0.07 from Aug. P(sign today = yesterday): Jan 0.80, Mar 0.48, Jul 0.39, Aug 0.45, Oct 0.55. Trailing-mean sign accuracy from Aug ≈ coin (3 d 55%, 7 d 50.5%, 14 d 44%).
- Ex post S~forecast errors R² 0.83–0.90, stable coefs; ex ante every gate-time corr <0.16.
- DA std 36→43 across phases. S mean +1.2 (Jan–Mar), −8.1 (Apr–Jul), +4.7 (Aug–Oct). 14 d before 08-02 avg S −9.9; 14 d after +27.3, decayed to ~0 by Oct. Confounded with seasonality, cannot separate from team flow.
- Frictionless 1 MW rules EUR/MW/day (Jan–Mar/Apr–Jul/Aug–Oct/last30): always buy +28/−194/+115/+9; yesterday's same-hour sign +249/+152/+98/+87; 7 d trailing mean +209/+117/+25/+18; 30 d same-hour sign +153/+150/−16/−168; oracle ≈1,000. Trivial adaptive rules +150–250/day pre-Aug, ~+90 after. A 53% hit rate is mostly noise.

### SFX-4 (live code path)
- VM ran git `cf02c85` + uncommitted `bot/strategy.py` (".bot-revision a34e9f3-dirty"): adds `LAG1_ENABLED=False` (strategy.py:22) and `_decide_without_lag1` (strategy.py:92-116) that **monkeypatches** `_v2r_core.overlay` and `_v2rb_core.record/store` to zero the lag-1 term. No SF_* env overrides. Local HEAD then 28917ea.
- Ridge frozen at 2023–24 archive end. Only drift shift and D̂ bias are live-adaptive. Cap read from brief.order_constraints and clipped in run.py:114-132.
- **Saturation:** q saturates at |Ŝ|≥2.34 €/MWh @60 (≥7.0 @180); Ŝ std 17.8 → sizing effectively binary full-size; ladder spans only 2K·q (2.3 €/MWh @60, 7 @180); +20 half ≈ market order.
- **Calibration:** over 5,570 live h corr(Ŝ_v2r,S)=0.12, slope 0.38; @60 corr 0.048, slope 0.155 → Ŝ overconfident ~6× (in-sample; includes lag-1 term now off).
- **Quirks:** D̂ bias b same for all hours (DA−D̂ @60 ≈ +15 live, +26 in notes); `.fillna(0.0)` on recent_* (_v1_core.py:117) → silent false zeros; NaN lag → v2rb silently falls back to v2rd (skips drift+thermal terms, no log marker); bare `except Exception` fallbacks (v2rb :90-91, v2rs :78) and logged name stays v2rs-… whichever path ran; drift store seeded from `shat_v2r_live.parquet` (Ŝ without feeds) while live Ŝ uses feeds; no CET/DST handling (hour dummies UTC).
- Hard-coded: λ=50/20, K_REAL=0.0195, BETA=1, OFF=20, FRAC=0.5, drift K=0.5/HL=10 d/CAP=15, bias window 7 d, MIN_HOURS 12.

### SFX-5 (all-teams PnL structure; fresh `teams?days=all` to 10-31)
- Cap 20 until 07-30 (211 d), 60 from 07-31 (93 d). We = `bahnaci.cz`, rank 9, 834.6k; #1 aLLMighty 1,532k, gex 1,457k (gap ≈684k).
- EUR/MW/day (20E Jan–Mar / 20L Apr–Jul / 60 all / 60 first30 / 60 last30): gex 243/168/128(t 2.1)/274/106; aLLMighty 200/214/119/270/−3; fritezovane 189/132/76/249/1; Els 231/182/67/230/−29; Watt Street 81/203/55/244/−35; us 229/202/−9.6/98/−80. Our rank by phase 4,3,18,16,16. Top-5 mean @60 88.9, median team 34.9; to match top-5 need +98/day.
- Almost every team lost per-MW edge at 60 MW (ratio 60 vs 20L: gex 0.76, aLLMighty 0.56, others 0.3–0.4, ours −0.05; only Lambda Mačka scaled up 19→53).
- PC1 explains 44% of variance, we load 0.77 (gex 0.78) → no missing common factor. Our full-buy beta 0.12 vs gex 0.40, Watt Street 0.39. Full-buy EUR/MW/day: −199 Apr–Jul, +333 first 30 d @60, +20 mid, +4 last 30 → directional drift flipped at switch.
- 48 full-buy-up days: we +3.5k vs top-5 +17.8k; 44 full-buy-down days we beat them by 3.3k. 73% of our 15 worst relative days are full-buy-up (08-24, 09-14, 10-14 ≥ +85k). Top-5 PnL corr with full buy 0.57; ours 0.18.
- Decline began before switch (rolling-15d rank 4–12 Mar–Jun; dip ~07-29 rank 18). Welch t for our 20L vs 60 drop 2.61. Median other team also fell (217–295 Apr–Jun → 144 Aug, 11 Sep, −27 Oct). Rank persistence nil (prior 10-d mean vs next day +0.03; −0.054 @60): leaders rotate.

### SFX-3 (60 MW-era notes audit; read-only, recomputed nothing) — see candidate table §3
- Power: daily PnL sd ≈40k €/d. t 2.5 in 40 d needs Δ≈0.4·sd: 0.8–0.9k for limit/fill tweaks, ~4k overlays, ~16k whole-book. Leaders' edge 6–9k/d only reaches t≈1 → gate cannot confirm real effects. **Status quo (v2rs) never gated**: history t 1.84–1.92, live @60 Δ never measured.
- Recurring raw facts: we 53–57 EUR/MW/day @60 vs aLLMonds 218, gex 213, Els 180; @20 we 184–202. Full buy +476–499k over 08-02..09-03 vs our +109–121k; oracle 2,100k. Our buy +280k, sell −128k. Hit 63–67% → ~50%. Night block −182…−211k live @60 (t −2.3) vs +3.1M history (t 9.9). Gap sits in 6 trend days. Crowd: 0.42 full-sell teams/day @60 vs 5.4 @20.
- Never tested: replace model with simple rule as main book; day-level direction model; predict realised directly; smaller 60 MW book; trade only |Ŝ|≥20; night flip; full buy as gate benchmark; live A/B on separate hours.

### SFX-2 (deploy timeline from VM pnl/bot/leaderboard jsonl)
| Wall UTC → sim day | Change | Our EUR/day |
|---|---|---|
| 19:19/19:33 (01-01/01-05) | v0 then v2 | 5,270 (rank 3 by 03-18) |
| 20:42–20:56 (03-15..03-29) | v2rb/v2rs/no_dhat flip-flop, 5 swaps in 14 min at n=1–2 d each | — |
| 20:56 (03-29) | v2rs (half book @+20) | 5,583 |
| 21:52 (05-24) | fuel/trailing limits | 6,059 |
| 22:12 (06-13) | kguard + solar off | 2,787 |
| 22:23 (06-24) | wind-level | 2,515 |
| 22:52 (07-23) | thermal/nuclear terms | −3,901 |
| 23:01 (08-02) | cap 20→60 | 5,742 (rank 1 on 08-06, 08-15) |
| 23:14 (08-29) | fuel limits off | −1,319 (rank 6) |
| 23:26 (09-21) | wind-level off | 2,945 |
| 23:35 (10-09) | `LAG1_ENABLED=False` "nolag1" | −7,242 (rank 9 on 10-29) |
- Per MW edge fell ~4×: 203 (20 MW, n=209) → ~44 (60 MW pre-nolag1) → 6.2 incl. nolag1. SE per window 2–8k EUR/day → no change separable.
- Not a clean break at 08-02: rank 1 until 08-15, #4 on 08-20, #5 08-25, #6 08-29. Monthly hit rate 0.60–0.66 Jan–Feb/Apr, 0.57 May, 0.61 Jun, 0.49 Jul, 0.47–0.48 Aug–Oct. July −1,497 EUR/day @20 MW.
- Deployed flags then: FUEL_LIMITS=False, LAG1_ENABLED=False, WIND_LEVEL=False, THERMAL_MERIT=True; rsync deploy, nolag1 edit not in git.
- Reversals: wind-level on 06-24→off 09-21; fuel limits on 05-24→off 08-29; solar on 21:24→off 22:11 after gate t=1.04; lag-1 adopted at gate t 2.05 (history) then removed 10-09 via unrecorded VM edit.
- NOC belief: root cause is base Ŝ_v2r (short on up-trend days: Ŝ −3.6, −4.0, −9.6 on 08-11, 08-24, 08-26); recommendation "NOTHING" for 180 MW. +5…+10 EUR long tilt rejected (+4…+10k/day late, −3.6…−11.6k/day over 03-29..07-30).

### SFX-1 (A1–A6 / RF2 digest)
- A1–A6 pre-registered rule (history t≥2 on 550 d AND not worse live AND positive ex-top-5): all FAIL/KILL.
  A1 no rule built (81 d since 08-02: us −16k, top-5 +349…714k); A2 LightGBM history −2,598 (t −2.85), best arm stack with Ŝ history −1,618, live n=55 +266 (t 1.71, ex-top5 +35); A3 D̂ gates −1.4M…−5.4M, Ŝ+0.05·D̂ +15k (t 0.17); A4 history +181…+488 (t 2.6–2.9), live t≤0.5; A5 history −0.5…−5.4M, TOP8×3 live +20.6k (t 2.4) all from Jan–Jun; A6 all 24 configs negative.
- RF2 (full-feature live refit) still running, no PnL numbers. Frozen model rebuilt on live briefs reproduces logged Ŝ_v2r exactly (corr 1.0000, 171 d). Earlier reduced refit (sf60_refit): Jul–Oct +277k (t 1.57), Jan–Jun −20k, ex-top5 −27k; 276 d +257k (t 1.23).
- Method caveat: every candidate is an overlay on Ŝ; none asks how to replace it. History window 2023-07..2024-12 is in-sample for v2 core. Live test is a **proxy** (q=sgn·min(60,|Ŝ|/0.039), pnl=q·y−0.02q²), not the real engine; all "live" = replay.
- Raw: hourly sign hit 0.601 history, 0.546 live, LightGBM live 0.552. 00–05 UTC block lost every month since July (Jul −786, Aug −1,628, Sep −376, Oct −1,481 €/MW-of-cap), ≈−211k over 08-02..10-21, full buy same hours +4k; 15–18 UTC only block positive every month. Burst days we lose 30–80k while leaders flat: 08-24 +104, 09-14 +90, 08-19 +81, 09-19 +74. A4's morning-error corr flips by quarter (−0.27/+0.17/−0.15). Ŝ within-day corr +0.22 history, +0.086 live; A6: our Ŝ makes 2,362k live-2025 vs 900k next-best simple expert.
- Flagged: night block never tested cheaply as a flip; refit cadence unclear.

---

## 3. Candidates tested — verdicts & evaluation type

**Pass tiers (from memory/notes):** Tier A (big changes): history t≥2 on 550 d AND live not worse AND positive ex-top-5. Tier B (small tweaks): combined z≥2 (H13 deployed under it).
Eval types: H=history (2023-07..2024-12, zero-team, in-sample for v2 core), L=live replay proxy (not real engine), R=real bot PnL log, P=paired test.

**From SFX-3 (notes audit; live Δ @60 / history Δ):**
| Candidate | Live | History | Verdict/Killer |
|---|---|---|---|
| sf60-level resid hl3 | +281k t 2.16 (ex-top5 +33k) | −546k t −1.1 | KILL (history) |
| aggr-limits agg10 | +101k t 2.0 @180, 57 d | −288k t −1.8 | KILL (history) |
| lagdis | +100k t 0.62 | −1.80M t −4.9 | KILL |
| twoside X=0 | +118k | −335k @180 | KILL (history) |
| sf60-fills H13 | +294…+310 €/d t 1.9–2.0 (p180 t 2.4–2.7) | +94…+113 t 1.2–1.5 | history t<2, **deployed later under Tier B** |
| T6 | −28…−52 €/d | +171…+205 | KILL (live, top-5) |
| conf10 | −29 €/d | +770 €/d t 2.42 (hold-out t 0.16) | KILL |
| conf asym0.5 | −14k | +44k | KILL |
| confd | +6.5k t 1.36 | +2.4k | KILL (t) |
| refit w1 | +257k t 1.23 (ex-top5 −27k) | – | KILL |
| A4 midday solar | 0 | t 2.9 | KILL (live) |
| tilt Ŝ+5..+15 | +4.4…+10.5k/d t 1.8–1.9 (29 d) | earlier 100 live d −3.6…−11.6k/d | KILL (top-5, earlier window) |
| no_wind overlay | +2.3k/d t 1.55 | archive −261 | **deployed 23:26 on weaker evidence than gate** |

**From SFX-1:** A1–A6 all KILL (above, H+L).

**From SFX-F / SFX-6 / SFX-7 (frictionless, replay):** trailing same-hour sign, trailing bias, online OLS, price-contingent fade, hit-gate kill switch (gated −46 vs −117 @180; t 1.2, unproven), 0.25× size fallback (t 2.3) — none deployed. Fable's hit-gated switch and 0.25× fallback = **only active size/kill proposals; no decision recorded**.

**From parent lead (night 00–05 filter):**
| Variant | Evidence | Verdict |
|---|---|---|
| Night off (nonight) | R: live −2.0k/day (t −2.6); model-book +2.9k/day (t 3.0); since 07-31 full book 2.0–2.1k/day worse (t −2.2…−2.4); but history t −4.1 (sf60_h6), hour_block DON'T SHIP; Dec +61k only good month | **Deployed (R, user OK) as `h13-nonight`** after 2 flip-flops; own earlier live filter cost ≈67–70k to 12-27, ≈28k to 01-08 |
| night20 (|Ŝ|≥20 at night) | threshold chosen post-hoc on December data | deployed then reverted |
| Crowd-aware rule | L fresh data −5.2k vs +0.4k/day | KILL |
| Crowd-flow Ŝ recalibration | est. −5k/day | KILL |
| Position size by hour, buy-only, flat long, daily shift | t<1.2 | KILL |
| Adaptive night gate | combined z≈0.6, no history test | KILL |

**15 adaptive switches (01:17, all lag-2 data, all periods incl. 20 MW), best +83 EUR/day (t 0.09), most −0.5…−1.7k/day:** trade only against-crowd hours when with-crowd lost −464…−1,695 (t −0.4…−1.7); always only against-crowd −1,004…−3,157 (20 MW t −4.3); switch off model shape +83…−1,419; half-book after losing days −40…−370. Reason: crowd side predictable only 63–65%, day direction no persistence, autumn shape reversal lasted ~8 weeks, rolling estimate lags.

**Shape correction (7–56 d windows):** best −42 EUR/day; fixed model shape adds ≈+3.7k/day overall.

**Gate-time feature ridge (01:18–01:21; walk-forward, weekly refit, predicts Ŝ error, weights 0.25/0.5/1):** hourly w0.25 −713 (t −1.6); daily w0.25 −504 (−1.0); demeaned hourly w1 +325 (+0.15, all from 01-09..02-18); within-day shape only −531 (−2.1); training on 60/120 recent days ≈0. Out-of-sample corr of correction with error 0.24–0.35 since Sept but no money.

**f3.py (43 variants, features change size/one side only; 01:25):** best +873 EUR/day t 1.57 (half-short when wind forecast above normal, 3/5 periods positive); half size after big D−2 model miss +622 t 1.46 (3/5); half size on big wind revision +451 t 0.95; rest −2,000…+600 (t<1). Trend-following side limit −2k/day (t −2.25); skipping hours where features disagree with Ŝ worst (−8.7k/day Sep–Oct). Shrinking position almost always hurts at 20 MW. Lead: expected max t≈2 from 43 tries by chance; "nedoporucuju nic menit".

**Externally noted (not in this thread's own work):** Lukas `3886f7b` thermal "extras" holds on 74 new live days +7.5k/day t 2.69 — strongest candidate, not deployed.

**Cap-size scenarios (research/sf180_search/REPORT.md, proxy, EUR/day Qmax vs full 180):**
| World | Qmax 60 | Qmax 90 |
|---|---|---|
| crowd doesn't grow (×1) | −4.8…+1.4k (t<1) | −3.3…+1.9k |
| crowd ×2 (effect ×1.68) | +5.6…+11.8k (t 1.0–2.2) | +4.4…+9.6k |
| crowd ×3 (effect ×2.36) | +16…+22k (t 3–4) | +12…+17k |
Full 180 in growing crowd: −7…−13k/day (worse world −23…−29k). Max regret: Qmax 60 ≈5k/day, full 180 ≈19–26k/day. Counter: 550 d zero-crowd history favors bigger cap ("×0" world; lead says won't occur live). Between 20→60 MW crowd grew ≈×3.4 and ate half the S-vs-Ŝ slope.

---

## 4. Thread (b) and (c)

### 4a. "Why We Suddenly Outperform Leaders" (`80036e67`) + parent's 19-day analysis

**Outperformance question (thread b run 1, 01:16–01:21, sim state ~2026-05-04):** we are 7th of 21 with 1.41M; leader Els 1.94M. Not leading rank, but since sim **2026-03-05 we grow faster than all top-6**. Break at exactly the day `h13-nonight` deployed.

| kEUR/day | us | Els | Gaians | fritezovane | aLLMighty | 2Good | gex |
|---|---|---|---|---|---|---|---|
| 2025-12-01→01-26 | 3.7 | 7.4 | 10.2 | 7.0 | 0.0 | 2.6 | 6.4 |
| 2026-01-26→03-05 | −1.4 | 1.9 | 1.6 | 2.5 | 4.0 | 5.7 | −1.9 |
| 2026-03-05→04-30 | +3.6 | 1.0 | −1.2 | −0.4 | −3.9 | −1.0 | −9.1 |

Agent's explanation: (1) daily-PnL corr with top-5 avg 0.74 (individual 0.6–0.75; Pastikari −0.14) → same market direction, difference is exposure; beta to field fell 1.13→0.73; when field loses: before 03-05 we −14.1k vs top-5 −14.3k, after we −8.9k vs −25.2k (e.g., 03-08..03-12 leaders −45…−78k/day, we −10…−22k); when field gains we take 12.5k vs 15k. = loss protection, not better prediction. (2) night off (00–05) — night had cost −1.4k/day. (3) smaller volume 739 vs 1,127 MWh/day. (4) partly luck: mean (realised−DA) flipped −6.8 → +4.8 EUR/MWh; buys from −3.9k/day → +3.3k/day (not attributable to strategy). Caveat: API cannot return historical leaderboard (`reference_round_id` returns current state), full-field daily data only for 40 days (Dec–Jan, Feb–Mar, 3 days May); post-03-05 only 16 full-field observations → protection numbers indicative. Background poller `research/sf_leaders_q1/lb_poller.py` denied by permission; user later supplied https://sf.krejzac.cz (Strategy Lab dashboard, `api/teams/day?day=…` per-day all-team data); data downloaded 01:42.

Parent thread's own analysis of the same "good" window (01:07–01:11): from 03-05 +5.4k/day vs avg team −3.2k/day; corr to crowd 0.09; 02-11..03-04 (H13) +11.2k vs +10.2k avg. All edge from **hours against the crowd** (21% of hours, +5.4k/day, hit 70%, t 2.1) — but those hours lost before November (−1.2k/day, hit 47–49%) → single 34-day window; nonight filter cost 0.9–1.5k/day in this window. Fresh estimate matches bot PnL log (corr 0.997).
**Real vs noise (as concluded by the agents):** partly real (hour-level edge vs crowd, loss protection from size/night-off), partly market regime luck (spread sign flip); evidence is one 34–56-day window, t≈2; not established as durable.

**Then the reversal (thread b run 2, 01:42–01:45):** user: "zase mega klesame … stejny pattern jako 19 denni?" Agent findings: pattern is the same as Aug/Sept — daily position follows yesterday's market direction, which autocorrelation (+0.26) then supported but is now −0.06; lag-1 overlay survived an honest paired test (switching off would cost −476k on history) so agent did not switch it off; a persistence gate predicts nothing (t≈0 in all windows) → not deployable quick fix; leaders make 340–460k in this window vs our 38k (August similar: +200–290k vs −49k) → market not broken for everyone, specific to us; losses concentrated in 06–15 UTC solar hours, consistent with season and live `nosolar`. Agent broadcasting to running agents at 01:44; no conclusion yet. (Note: bot has `LAG1_ENABLED=False` since 10-09 on the VM; whether the local bot has lag-1 on is **not clear from the threads** — the agent speaks of a "lag-1 overlay" being live-adjacent.)

**Parent Fable 19-day analysis (00:59), sim 08-20..10-31 (72 days):**
- k EUR: to 07-30 we 901 / gex 751 / aLLMonds 872; 07-31..08-19 +186/+416/+370 (buy-only +404); 08-20..10-31 −239/+289/+289 (buy-only +241); 11-13..03-14 +296/+238.
- Day types: all-above-DA 19 days we −214 vs top-3 +373; all-below 12 days we −159 vs −298; mixed 41 days +134 vs +118.
- Leaders have no better day estimate, just long tendency (gex lost 286k, we 133k between 01-08 and 02-14 when market turned down). Our day direction @60 is coin flip (34/72 ≈47%; 9/25 in 08-20..11-08; 12/23 in 11-09..01-08). Hourly signal didn't earn (corr −0.09…+0.08). Same settings since ~sim 09-19; nothing fixed since Nov. We hit 10 of 13 buy days then (+326k vs +120k avg team). First 20 days @60 we lost 230k: market rose, leaders ~all-in long, we ~40% of full size. Bot sent nothing for 5 days between sim 10-28 and 11-08 (VM gap, small cost).
- Fresh-data refinement (01:07): bot version does not explain the loss (versions changed 05-25..11-06; exact current version ran from 10-03 while losses continued); on the 19 buy days the model itself was short (−174k), overlays only −15k. Two simultaneous causes: (1) day direction unpredictable from gate data (corr with yesterday/previous morning ≈0); (2) intraday shape inversion — fixed shape (night short, day 06–17 long) worked in summer but in 09-12..11-06 true shape inverted (night above DA, noon below), taking hourly profit +1.2k/day → −1.6k/day.

### 4b. "Check SF Quant Olexa Deploy Health" (`eb1c8ab4`, 01:34–01:37, done)
- All running **locally** (VM 10.77.42.1 still down). `sf-bot` up since 23:50 UTC, no restarts; rounds ~every 30 s, last 01:34 (sim 2026-06-04); 208 rounds since restart, no sim day missing or repeated. Every round sent 164–180 orders; ≥19 s slack to deadline (median ~24 s); feeds ≤2.05 s. Strategy `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`. `sf-pnl` clean (404 results_not_ready normal). Leaderboard: 8th of 21, 1.63M; first 2.65M.
- Oddities: 4× HTTP 429 in bot.out 01:05–01:16; one affected a round: sim day 2026-04-15 ran **without feeds** (book ran without them, but 166 orders sent). Suspected shared limit with `sf-shadow` timer (unverified). Repeated 2025-01/03 days and 2025-04-16→2025-11-09 jump in log explained by earlier restarts/switch to local bot.
- **Problems found:** (1) `sf-watch` was manually stopped at 00:51:19 UTC (clean stop, alerts.log frozen at 00:47) → no one watching PnL drops/rank/stale rounds/fill; uncommitted `bot/watchdog.py` + `bot/test_watchdog.py` add alerts `pnl_sum20` and `low_fill` (likely other thread's WIP). (2) `sf-bot` had `Restart=no` — a crash would leave no order writer.
- **Fixed after user "jo tak to tam strel":** drop-ins `~/.config/systemd/user/sf-{bot,pnl}.service.d/restart.conf` (`Restart=on-failure`, `RestartSec=5`, max 10 restarts/10 min); daemon-reload, PIDs unchanged, crash not tested; services are transient (gone after reboot); `sf-watch` restarted 01:37 with uncommitted version (10 tests pass, run directly, pytest absent), also auto-restart. Immediately wrote 2 PnL alerts: last-10-rounds sum −10.6k EUR (to sim 2026-06-07), day 2026-06-08 −46k (>3× median |pnl| 13k). Watchdog is read-only, sends no notifications (log only). Nothing committed. Must run exactly one bot if VM returns.

---

## 5. Open questions & contradictions

1. **Qmax / 180 MW cap (due 03:00 UTC):** lead recommends Qmax=60 pending user "ano"; no reply recorded at read time. Default = full 180 MW. Fable's kill switch (0.25× fallback paired t 2.3) and the lead's Qmax proposal are different answers to the same size question; no comparison between them in the threads. Both rely on proxy/replay; Qmax result depends on unobservable crowd scaling (leaders scaled ~3× at 20→60).
2. **Cause of the drop** (all contradictory/overlapping): Ŝ regime break in sim July (SFX-F, SFX-2 hit rates) vs trend-day long bias (SFX-5/8, 19-day) vs overlay/versions (SFX-3: wind-level, long-bias reversal) vs base v2 Ŝ (NOC) vs intraday shape inversion Sep–Nov (parent 01:07). The lead's own 01:07 test says versions don't explain it; model itself was short on buy days.
3. **Is the edge dead or crowded?** SFX-F/SFX-10: signal/selection collapse, not impact (K·q 0.5–1.7). Lead/SFX-9: crowd eats edge (corr crowd flow vs Ŝ 0.70–0.78; slope −0.223). Memory index says crowd-tax "indirect-only, direct tests null; Ŝ_eff killed". Unresolved.
4. **Leaders long or not?** SFX-8 "long-tilted day-side traders"; SFX-3 lists "not structurally long" in notes; Fable: only long tendency, no better day estimate.
5. **"6 trend days" vs "19 days"** as the concentration of the gap (SFX-3: 6 days; SFX-3 also 177k of 286k same-side days; Fable: 19 days; SFX-8 ~276k from 3 days).
6. **Sign of DA−D̂:** +26 (notes) vs +15 (SFX-4 live 60 MW) vs −6.6 vs "never positive".
7. **Night filter:** off-hours decision has flip-flopped (off → threshold → full → off). Evidence: live/real −406k/187 d (t −2.2…−2.6) vs history t −4.1 (sf60_h6) vs hour_block DON'T SHIP; December +61k reversal. Currently OFF through 180 MW; no re-evaluation rule. Memory index notes the user's Tier-B pass criteria; the night filter passed on live-only sample (no history test).
8. **Fill style:** leaders ≈100% fill with market-like orders vs ours 76% with +20 ladder; SFX-10 says passive rungs are +EV (2.6 €/MWh) and adverse selection only when passive half doesn't fill. No head-to-head of "market-style full-size" vs ladder was found.
9. **Recent drop (thread b, sim ~2026-06-08): −46k day, −10.6k 10 rounds** — same pattern as Aug/Sep per agent, but this thread's own analysis says persistence gate t≈0 and lag-1 survived paired test; unresolved whether current drop is regime or noise. Lead's own earlier gate lists "same sign on both samples" not met.
10. **Whether lag-1 is on locally:** VM ran `LAG1_ENABLED=False` (nolag1, since 10-09, unrecorded edit not in git) but the current bot is the *local* repo; thread (b) discusses lag-1 overlay as the mechanism ("follows yesterday") — local state unverified. Strategy name no longer carries "nolag1".
11. **Data holes / tool bugs:** crowd_table gaps (fixed by lead); SFX-7 oracle gap not obtained; RF2 refit never reported; shadow logging (C6/F20/E_nlrw) results not in these threads.
12. **Status of Lukas's thermal extras (+7.5k/day, t 2.69, 74 d):** strongest recent candidate, undeployed; needs user OK; unresolved whether it passes Tier A (no history number reported).
13. **Unused data feeds** (SFX-9): yesterday's DA level/volume, realised fundamentals, own_results, DA curves incl. team orders, forward curve, leaderboard, raw notices — none tested as inputs to strategy; lead's gate-time-feature ridge used forecasts, revisions, D−1 DA, D−2 spreads only.
14. **Data-limitation:** all "live" evaluation is sim-day replay; 60 MW era n≈95–190 days; SEs 2–8k vs effects 1–4k → gates cannot separate.

---

## 6. Collector notes (my views, max 10)

1. Everything tested is an overlay on Ŝ (SFX-1's own diagnosis); I found no thread that tested dropping the model as the main book or a day-level direction model — SFX-3 lists these as never tested, and the lead did not run them after.
2. The decision rule (t≥2 history AND live AND ex-top-5) is, per SFX-3, underpowered by a factor of ~5–20 for the effect sizes in play, and the status quo was never gated. Verdicts "KILL" therefore mostly mean "unmeasurable", not "negative".
3. Two live deployments (night filter, night20) and one revert happened inside an hour on short samples, one of which the lead itself called non-OOS; the user's pushback at 00:16/00:30 is consistent with the memory notes (no live change without OK).
4. Strong evidence the loss is concentrated in trend/all-day-above-DA days and a Sep–Nov intraday shape inversion; weaker evidence for any specific bot-level cause (version, overlay).
5. Sizing is effectively binary (|Ŝ|≥2.3 → full cap) despite Ŝ overconfidence ~6× (SFX-4); every sizing/shrink test (SFX-10 re-sizing, f3.py) said "shrinking hurts at 20 MW, helps only in a crowded 60/180 world".
6. The cap decision (Qmax 60 vs 180) is the largest-dollar, least-testable item: its sign depends on crowd scaling the proxy cannot observe. Lead's recommendation rests on minimax regret.
7. "Outperforming leaders" since 03-05 may be mostly survivorship of a quiet/short window and a market sign flip (S −6.8 → +4.8); the agent itself calls beta reduction "loss protection", not skill.
8. Several explanatory numbers are in-sample or derived (Ŝ 6× overconfidence includes the now-off lag-1 term; herded 180 MW impact is derived; Fable hit-gate paired t 1.2).
9. Operational: bot runs locally with no VM; watchdog was off ~46 min and bot had no auto-restart until 01:37; one round (sim 2026-04-15) ran without feeds due to 429. Low impact but a single-writer risk before 03:00.
11. Addendum (~01:50 UTC, peer message from the thread-(b) session; unverified by me): new all-team data mirrored at `data/krejzac/` (523 days to 2026-06-07; refresh `research/krejzac/fetch.py`; analyses `research/krejzac/{drawdown,persist_gate,leaders_side,solar_check}.py`, commit `de15a79`). Their first finding on the current drop (2026-05-10..06-07): −158k vs field median over 19 d, same size as Aug-2025 (−211k) and Feb-2026 (−176k); leaders +340…460k in that window, so loss is ours. Our loss is in solar-driven hours (−4.9k/d; 41% of hours solar-dominant) whereas Aug-2025 lost in wind/residual hours, so hour pattern differs from the earlier episode. Trailing persistence gate does not predict bad days (t≈0, k=5..14). Advice not to flip lag1 (sf_r3 paired test: OFF −476k history). This refines §4a: "same pattern as Aug/Sep" holds in size and day-direction logic but not in hour/driver composition.
10. I did not find the threads' treatment of the "two-sided book" (cap is gross per side) beyond SFX-9's note and the failed `twoside X=0` candidate (history −335k @180).
