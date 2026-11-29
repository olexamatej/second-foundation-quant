# C1 collector report: "Round 2 Strategy Performance Drop" (SF quant hackathon)

Collector: research sub-agent, read-only. Written 2026-11-29 ~01:35 UTC.
Sources: T3 thread `30f61a82` "Round 2 Strategy Performance Drop" (read in full, ~470 items, to 2026-11-29 01:27 UTC); fork `b845f8fe` "60MW Drop: Why Disable Wind-Level" (read in full); child threads via the parent's relays; repo READMEs listed per row.

**Provenance caveat.** Numbers for children I did not open (SF60 RT/F/R/L/C/RF2, SF A/B/C, SF W, SF S1, F1/F2/F3, SEARCH, R3b) come from the parent thread's relay of their results, not from the child threads. Their older threads were not in the newest-100 thread list. Treat those rows as "reported by the parent". Rows marked [README] were checked against `research/*/README.md` or `REPORT.md`.

## 1. Timeline (UTC; the thread started in the night of 28 to 29 Nov, game clock ~30 s per round)

| When | Event |
|---|---|
| ~28 Nov evening | User: "CO SE TEd deje na druhem kole? 60mw. mega padame. reversni vsechno, porovnej nase stregie a ostastni." Round 2 = 60 MW cap since 07-31. |
| early | Agent compares us with the leaders on stale data (ending 09-03, while the game was at ~10-28). It later admits this. Wind-level overlay is identified as a suspect. |
| early | User asks for easy fixes and links threads `6b036e9f` "Live Data Gap Analysis vs Top Five" and `decca8b7` "Diagnose Quant Thread Bottlenecks". Agent proposes deploying wind-level OFF at once. User: "takze to checs nadsait ted co nejdriv?" |
| deploy | **wind-level turned OFF live** (commit 6a4961d). Strategy then `v2rs-kguard-nosolar-thermal-nuc` (lag1 on). |
| ~mid | User: "kamo nerse ted 180MW. resime ted 60mw ne.", "okje vypni to. a pak mi dej opravy co fakt udelat", "poustej na to agenty ... parlalizujeme". Agent fans out SF A/B/C, SF60 RT/F/R/L/C/RF2, etc. |
| mid | User: "ty tvoje vymlvy, ze mlel stesti, nezajima, ja chci okamzite z dat opravit nas model a nasadit." Agent offers "fix day estimate?" or "be less confident?". User: "kamo 35 minut ne ... tady jde o penzie :DDD", "jak 45 minut prace? vsak trenovani udelat za 5 minut ne?" Agent launches retrain and refit work in the background. |
| mid | User pushes on "proc tohle nemame pretrenovan? ... a proc jsme tak confident wtf?" Agent: the live model is trained only on the 2023 to 2024 archive. Pretraining/refit results (sf60_refit, refit2, S1, OOS online refit) show no robust gain (see table). User: "wait what? predtrenovani nic nefixlo? ... takze forecast je furt stejny?" |
| mid | User: "a lag1 by nam pomohl?" Agent first says lag1 is the fix, then retracts after R3b (lag1 ON/OFF/HALF paired test). Local deploy is possible ("ted nam bezi deploy lokalne ... deploy lag1 deploy lokalne"). |
| mid | User: "ze zarijove data by neco zmenily? vsak jsme uz trenovali na cervenci, srpnu" and "ze live model na 2025 nikdy trenovany nebyl - jsi si jisty? projdi vlakna". Agent finds the olexamatej thread's online refit (`v2a_pure_fast`). OOS check on 10-01..11-21 fails (t ~0.57). |
| late | Night changes: `nonight` (drop hours 00-05 UTC) and `night20` are switched on and off by other threads (commits 1051662, 4224e35, 6603dbe, e43a749). H13 deployed (fdf9756) as a Tier B pass. Live strategy becomes `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`. |
| late | User: "btw uz je leden", "wait takze ted jedeme uz fakt dobre? ... ten 19 dni pojeb co nas znicil, nebylo to treba starym deployem? btw jo zapni shadow logging". |
| 01:13 | Shadow logging child `96324a43` (C6, F20, E_nlrw) started. It was still running at 01:33 (112 items). |
| ~01:27 | Parent ends with the crowd-fade KILL. No fix passed. Live book unchanged. Only remaining lever: V1 (consensus x0.5 at 60 MW), which needs ~120 more days of data. |
| fork | User asks "proc jsme vypinali wind-level? ty mas fakt potvrzene, ze nam prohravala neco?" The fork re-checks; see the wind-level row and contradictions. |

## 2. Hypotheses / candidates tested

Test type: LIVE = actual live PnL; REPLAY = engine re-clear of stored DA curves plus self-impact; PROXY = q·spread − 0.02q² with no limit prices or fills.
"Source" is [README] if I read the file, otherwise "parent relay".

| # | Candidate | Question | Data / window | Metric and result | Verdict | Type, source |
|---|---|---|---|---|---|---|
| 1 | Wind-level off | Did the wind-level overlay cause the 60 MW drop? | Round 2 live (60 MW) plus 550-day history | The parent said "fits both directions" and then retracted. The fork found no confirmed live loss that the overlay caused. Deployed OFF live (6a4961d) at the user's urging, with weak evidence. | HOLD (deployed, not proven) | LIVE and PROXY, relay (sf60_level) |
| 2 | Lag1 overlay ON/OFF/HALF | Is lag1 harmful or the fix? | R3 `research/sf_r3` paired test, 550-day history and live 2025 | Not decisive. The agent claimed "lag1 is the fix", then retracted after R3b. The `lagdis −1.80M` figure was mistakenly read as a lag1 test. | HOLD (stays ON) | REPLAY [README sf_r3] |
| 3 | Pretrain / refit on 2025 data (sf60_refit, refit2, S1, SF OOS) | Does retraining on 2025 live data fix the forecast? | Aug to Sep in-sample, then OOS 10-01..11-21 (52 d) | In-sample: pure_fast +615k vs the teammate's +614k, t ~2.4. OOS: paired t 0.56 to 0.59, ex-top-5 −172k to −259k, wins only 29 of 52 days, hourly sign hit 0.494 to 0.512/0.523. The gain over active comes from 5 days. | KILL (do not deploy) | REPLAY, fixed-price fill, no self-impact [README sf_oos_adaptive] |
| 4 | Confidence sizing (sf60_conf / sf_conf_size) | Does sizing by confidence beat flat 60 MW? | 7 variants | All fail the tier rules. | KILL, except C6, which stays in shadow | PROXY [REPORT sf60_conf] |
| 5 | Dead-band (sf60_deadband) | Skip hours with small \|Ŝ\|? | live 60 MW window | Fails. | KILL | PROXY [RESULT sf60_deadband] |
| 6 | Fill / limit-price tests (sf60_fills) | Is the loss from order fills? | live 60 MW | The user's own framing: "loss days are caused by wrong forecast direction, not by how orders fill". Fills are not the main cause. | not the cause | LIVE, relay |
| 7 | Leaders comparison (sf60_leaders, sf_leaders_q4, sf_leaders_q1) | What do the leaders do that we do not? | P1 07-31..10-29, P2 11-01..03-15 | P1 gap was +5.8 k€/day: leaders were long-tilted and better on weekends (weekend gap 13.0k vs 2.9k/day). P2 gap +0.8 k€/day. On the 35 exact daily windows 12-29..03-14, we earn +7.1 vs leaders' 2.9 k€/day (we lead). Leader-style factors (load level, weekend, lag-1 strength) have the opposite sign in history vs live 2025. | no Tier A or B pass | LIVE team PnL plus PROXY factor legs [README sf_leaders_q1] |
| 8 | Long-tilt (tilt3, from sf_re_re7) | Constant long bias to match the leaders? | history | history t 1.87 | not passed (below Tier A) | relay |
| 9 | Factor atlas (sf_factor_atlas) | Any single factor explaining losses? | multi-factor | no single factor passes | KILL | relay |
| 10 | Breaks (sf_breaks) | Structural break detection for the 60 MW round | live 2025 | The relayed finding: forecast/realised correlation fell to ≈0.03 and direction hit ≈48% since 07-31. | descriptive | relay |
| 11 | SEARCH level / E_nlrw_w90_c10 (sf_search_level) | An evening ridge on net load, ramp and wind adds skill? | evening hours 16-23 | passes in research only for the tested windows; flagged for shadow. | shadow only | PROXY, relay |
| 12 | sf_stage1_refit | Refit the stage-1 model? | history plus live | no robust gain | KILL | relay |
| 13 | sf_r3 R3b lag1 counterfactual | Is lag1 hurting on 60 MW? | paired daily | not significant; claim "lag1 is the fix" retracted. | HOLD | REPLAY |
| 14 | H13 (aggressive half +10 € not +20 € when \|Ŝ\|<13) | Cheaper aggression helps? | Tier B | passed Tier B; deployed (fdf9756). | PASS (Tier B) | REPLAY, relay |
| 15 | Nonight / night20 (drop 00-05 UTC) | Night hours lose money? | history plus live | Deployed after toggling by several threads. Night-off base 6294.4k vs 8258.5k without night-off on the 550-day engine, so history alone favours trading the night. The decision rests on live evidence. | PASS (live, by recent window) | REPLAY (history, negative) vs LIVE (positive), [README sf_uncrowded] |
| 16 | sf_losses_q4 decomposition | Where did 08-02..10-27 PnL go? | per-config PnL | per-config decomposition; shows the loss is directional, not fills | descriptive | LIVE [REPORT] |
| 17 | Crowd-fade (sf_crowd_fade) | Fade the crowd's consensus signal? | aggregate-position hypothesis, K ≈ −0.029 €/MWh per MW | fails Tier L; KILL. No fix passed. | KILL | PROXY and REPLAY [README] |
| 18 | Crowd tax (sf_r4_br, 5d621ac) | Does the crowd's position move realised price? | live 60 MW | teams hold ≈±480 MW at 60 MW; ~55% of each euro of edge on public consensus lost; our Ŝ correlates 0.77 with the crowd's signal. Indirect only; direct tests null. | explanatory, not actionable | LIVE, relay |
| 19 | Uncrowded reweight (sf_uncrowded) V1 cons50 | Down-weight the consensus parts of Ŝ' | 8 variants | 07-31+ Δ +452k (t 2.12); newest block L5 +1549 €/d (t 0.81); history t 0.26 with ex5 −138k; the 20 MW window L1 −3.4k €/d (t −2.82); pooled live t 0.05, z 0.22. V8 fixF: 07-31+ t 2.22, hist t −0.16, L1 t −3.14. Composition not size: mean \|q\| 56.9 vs 57.3. | HOLD (no tier pass; V1 is the only lever, needs ~120 more days) | PROXY live plus REPLAY history [README] |
| 20 | F20 (full book at +20 when \|Ŝ′\|≥20) | More aggression on strong signals | research/sf_conf_size | proxy cannot see fill effects, so its PnL is an upper bound | shadow only | PROXY, relay |
| 21 | C6 (m=0.5 where sign(sstr)≠sign(Ŝ′), only while trailing 28-day edge <1.8 €/MWh) | Size down on disagreeing hours | sf_conf_size | passes research tier; shadow only | shadow only | PROXY, relay |
| 22 | Weekend (SF W) | Weekend effect | live and history | opposite sign in history vs live | no pass | relay |
| 23 | Day-level (round2_daily_level) | Day-level factor | | not significant | KILL | relay |
| 24 | F1/F2/F3 | Forecast fixes | | no robust gain | KILL | relay |

## 3. Key quantitative facts

- Spring success (Apr to Jun) came from a falling market: 58 to 62% negative-spread hours, hit 0.60.
- Since 07-31 (60 MW round): forecast/realised correlation ≈0.03, direction hit ≈48%.
- Our live-Ŝ vs spread correlation: 0.081 to 0.098 (base), 0.113 to 0.126 (V1) on L4/L5 windows [README sf_uncrowded].
- Position rule: q ≈ sgn·min(60, |Ŝ|/0.039). The 60 MW cap binds at |Ŝ|≈2.4 and ~90% of hours sit at the cap, so the bot behaves as a sign trader with flat size.
- Model: v2rs trained on 2023 to 2024 history only; the live model on 2025 was never retrained. The OOS adaptive refit adds nothing.
- Leaders: P1 07-31..10-29: leaders +5.4 k€/day vs us −0.4. P2 11-01..03-15: 2.9 vs 2.1. Exact windows 12-29..03-14: us +7.1 vs 2.9.
- Base re-clear on F: +3884 €/day vs +3862 logged live (the replay engine is calibrated).
- Engine base on 550 days reproduces 7889.5k (night-off: 6294.4k; no night-off 8258.5k).
- Crowd: teams hold ≈±480 MW, K ≈ −0.029 €/MWh per MW.
- Live bot: `v2rs-kguard-nosolar-thermal-nuc-h13-nonight`, local sf-bot; the VM has been down since 2026-11-28 23:50 UTC.

## 4. Open questions, unfinished threads, contradictions

Open:
- Shadow logger (child `96324a43`) still running at 01:33: C6, F20 and E_nlrw forward-only. Not yet verified or committed when I read it.
- V1 (consensus x0.5) needs about 120 more days at 60 MW. No timeline in the game for that.
- The parent flagged a worry that its Ŝ reconstruction diverged from the live log from 04-29. Unresolved.
- Is the real driver the crowd (aggregate position, indirect evidence only) or a regime change (falling market ended)? Not separated.
- Why the live book beat the leaders in P2 while losing in P1 is unexplained.

Contradictions between children:
- **Wind-level**: parent deployed OFF; fork found no confirmed live loss from it. The reason for the change and the evidence disagree.
- **lag1**: "lag1 is the fix" vs R3b "not significant"; also `lagdis −1.80M` was mislabelled as a lag1 test.
- **History vs live**: history (2023 to 2024, no crowd) says consensus parts carry skill (OLS ov 1.61, rest 0.28, drift 0.57; V1 costs −833 €/d in 2024H2), while live 60 MW says shrink them. The tier rules cannot reconcile that.
- **Night off**: history engine says trading the night is worth +1.96M (8258.5k vs 6294.4k), while the live decision dropped it.
- **OOS refit**: the teammate claimed Δ≈+620k; my reproduction by sf_oos_adaptive gives an active baseline +55k vs their −8k, so their claim is overstated by about 60k. The verdict does not change.
- **Agent errors inside the parent** (retracted): stale data to 09-03 when the game was at 10-28; "size cost 60% of the gap"; "never refit on 2025" (found the online refit); an evening 13% hit figure that was 6 days of the real book (recomputed 38%).
- **Leaders factor sign**: leader-style factors flip sign between 550-day history and live 2025 (sf_leaders_q1).

## 5. Collector notes (methodology problems)

- The tier rules (A: history t≥2, not worse live, ex-top-5 positive; B: z≥2) all require history agreement. History has no crowd, so by construction nothing crowd-related can pass. The rules may reject exactly the right fix, and may also admit overfit ones.
- Proxy PnL (q·spread − 0.02q²) ignores limit prices, fills and self-impact; F20 results are explicitly an upper bound. Fixed-price fills (sf_oos_adaptive) do not re-clear our own impact.
- Several results hinge on a handful of days (OOS gain "from 5 days"; ex-top-5 tests). Day counts are small versus the noise (hit ≈48%, corr ≈0.03).
- Ŝ is reconstructed offline; the parent itself saw divergence from the live log from 04-29, so offline replays may not equal the live book.
- Live PnL comparisons across windows mix 20 MW (L1) and 60 MW regimes; the L1 window flips signs (t −2.82), which weakens pooled z values.
- Day-ahead decisions were made mostly under urgency ("tady jde o penzie"), and the live deploys (wind-level off, night toggles) happened before the evidence existed. Anything deployed is now a confound for later "live" tests.
- Spring success was a falling market, so "the model worked" may have been market drift rather than skill; no regime-neutral benchmark appears in the thread.
- Leaders' data is sparse in P2 (56 blocks of ~5 days, only 35 exact daily windows), so the gap estimates carry wide error.
- The thread tests many variants (8 + 7 + more); no multiple-testing adjustment is applied.
- I did not read the older child threads or most child READMEs directly; relayed numbers may be rounded or paraphrased.
