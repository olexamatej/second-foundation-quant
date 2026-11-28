# FINDINGS.md

Append-only decision log (`merge=union` in `.gitattributes`, so parallel appends never conflict). Append new entries at the end; earlier entries stay as written. The ledger already records every run.

Open hypotheses = `HYPOTHESIS` slugs with no decision entry yet: `grep -E '^### \[[0-9].* (HYPOTHESIS|KEEP|KILL|PROMOTE) ' FINDINGS.md`.

---

<!-- Templates (same <slug> links a hypothesis to its decision):
### [HH:MM] HYPOTHESIS <slug> · <owner>
- **Expected:** Δ≈... MDE in regime ... because ...

### [HH:MM] <KEEP|KILL|PROMOTE> <slug> (`<run_id>` vs `<baseline>`)
- **Got:** zone=... | Δ=... | t=... vs req=... | shrink_Δ=... (tried #N) | risk_adj_Δ=... | drop-top-5=...
- **Why / next:** ...
-->

### [20:15] KEEP v0-hour-mean @20 MW (`bot/backtest.py` 2023–24)
- **Got:** +412 EUR/den @20 MW, Sharpe ann. 3.4, hit 59 %, obchoduje 375/731 dní; druhý backtest +364/den, t≈4.0. In-sample ve volbě pravidla.
- **Why / next:** jednoduché a bezpečné na 20 MW, nasazeno jako `sf-bot`. Při 180 MW podle modelu nákladů (research/impact.md §3b) prodělává → nahradit v2 do 00:00 CET.

### [20:25] HYPOTHESIS struct-all-v2 · fanout:1
- **Expected:** struct_all po nákladech 19.4k EUR/den @180 MW (t 5.3, walk-forward 641 dní, research/discovery.md §5) s `optimal_volume` + `limit_price`; v1 sám ~5× v0, ale posledních 30 dní záporných.
- **Gate:** backtest se self-impactem (`bot/_v2_backtest.py`) musí porazit v0 i na posledních 90 dnech; teprve pak přepnout `bot/strategy.py`.

### [20:25] KILL hetzner-spread-blend-live
- **Why / next:** druhý order writer přepisoval naši knihu (revize 2). Kód není v repu, neověřený. Porovnat offline až po pushi na `hetzner/spread-blend`.

### [20:45] PROMOTE struct-all-v2 @20 MW (`bot/_v2_backtest.py` vs v0)
- **Got:** gate @20 MW: v2 bez feeds 30 d 27,1k / 90 d 449k / Sharpe 6,7 vs v0 21,9k / 113k / 3,6; v2 s feeds 54,0k / 559k / 8,4. Live od 20:33 CET: +95,6k za 9 sim. dní (2 ztrátové), rank 2/21. Detail: research/strategies.md.
- **Why / next:** gate z 20:25 splněn (beats v0 i na 90 d). Další: feeds patch run.py (c90498d0), gate 60/180 MW se žebříčkem a v3 kalendářem (fanout:1), REALISED_K ze živého testu, rollback pravidlo (research/live_monitor.md).

### [20:28] HYPOTHESIS swarm-calendar · agent 1
- **Expected:** +1 MDE on recurring winter and weekend patterns through a calendar-aware spread correction.

### [20:28] HYPOTHESIS swarm-robust · agent 2
- **Expected:** +1 MDE across volatile price days through a robust time-causal spread correction.

### [20:28] HYPOTHESIS swarm-weather · agent 3
- **Expected:** +2 MDE on high disagreement and low headroom days through nonlinear residual-load forecast interactions.

### [20:28] HYPOTHESIS swarm-joint · agent 4
- **Expected:** +2 MDE on tight hours through joint calibration of DA and settlement forecasts for limit orders.

### [20:28] HYPOTHESIS swarm-adaptive · agent 5
- **Expected:** +1 MDE after regime shifts through a partially pooled recent spread correction.

### [20:28] HYPOTHESIS swarm-scenarios · agent 6
- **Expected:** +2 MDE near clearing thresholds through training-residual scenarios that optimize executable order volume and price.

### [20:28] HYPOTHESIS swarm-two-sided · agent 7
- **Expected:** +1 MDE on uncertain DA days through conditional orders on both sides of the forecast clearing price.

### [20:28] HYPOTHESIS swarm-impact · agent 8
- **Expected:** +1 MDE at elevated MW caps through conservative execution sizing and price-impact-aware order placement.

### [20:32] KILL swarm-robust (`20261128T203129Z_dev_swarm_robust_df0a4c` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ −€1,990/day, t −1.77 vs 1.65, shrink Δ −€3,308/day (tried #2), WORSE. VM shadow `20261128T203221Z_dev_swarm_robust_e5dd9c` Δ +€96/day, t 0.32 vs 1.67, NOISE.
- **Why / next:** Weekday losses outweighed tail improvements. The positive result on the shorter overlapping live slice attenuated when expanded to the pinned VM panel. Decision applies to the tested 50/50 blend.

### [20:32] KILL swarm-calendar (`20261128T203124Z_dev_swarm_calendar_22f3e5` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ −€232/day, t −0.08 vs 1.65, shrink Δ −€4,737/day (tried #3), NOISE. VM shadow `20261128T203221Z_dev_swarm_calendar_5be1b6` Δ −€283/day, t −0.40 vs 1.67, NOISE.
- **Why / next:** The weekday and annual Fourier correction did not improve either paired panel.

### [20:32] KILL swarm-weather (`20261128T203144Z_dev_swarm_weather_896e2f` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ −€1,386/day, t −1.15 vs 1.65, shrink Δ −€3,386/day (tried #4), NOISE. VM shadow `20261128T203221Z_dev_swarm_weather_c85ae8` Δ +€60/day, t 0.19 vs 1.67, NOISE.
- **Why / next:** The nonlinear weather correction lost in both historical halves, primarily on weekdays.

### [20:33] KILL swarm-joint (`20261128T203320Z_dev_swarm_joint_ac7da5` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ +€197/day, t 0.13 vs 1.65, shrink Δ −€2,554/day (tried #5), NOISE. VM shadow `20261128T203319Z_dev_swarm_joint_2f964d` Δ +€178/day, t 0.77 vs 1.67, NOISE.
- **Why / next:** The shared merit-order price correction generated small gains with negative bootstrap lower bounds in both panels and worsened the historical downside tail.

### [20:34] KILL swarm-adaptive (`20261128T203405Z_dev_swarm_adaptive_58aedc` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ +€1,522/day, t 0.60 vs 1.65, shrink Δ −€3,260/day (tried #6), NOISE. VM shadow `20261128T203405Z_dev_swarm_adaptive_7e3188` Δ +€400/day, t 0.90 vs 1.67, NOISE.
- **Why / next:** Removing the five best VM days reverses the gain, and the second half loses money against v2. Decision applies to the tested pooled recency correction.

### [20:35] KILL swarm-scenarios (`20261128T203416Z_dev_swarm_scenarios_35cca0` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ −€2,347/day, t −1.27 vs 1.65, shrink Δ −€5,970/day (tried #7), NOISE. VM shadow `20261128T203420Z_dev_swarm_scenarios_18d2c3` Δ +€582/day, t 0.85 vs 1.67, NOISE.
- **Why / next:** The single-side optimizer lost in both historical halves. Five live days carried the positive VM mean. Check the two highest raw VM gains at matched historical 20 MW limits.

### [20:35] HYPOTHESIS swarm-matched-cap · Eval
- **Expected:** A matched 20 MW historical cap should distinguish whether the recency and scenario overlays' positive VM means travel across market periods at the same cap. Look for a consistent positive sign and at least one MDE before considering follow-up.

### [20:36] KILL swarm-impact (`20261128T203530Z_dev_swarm_impact_de14da` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** Historical Δ −€1,270/day, t −2.58 vs 1.65, shrink Δ −€2,299/day (tried #9), WORSE. VM shadow `20261128T203537Z_dev_swarm_impact_22e38f` Δ −€14/day, t −0.54 vs 1.67, NOISE.
- **Why / next:** Nonlinear, residual-load-conditioned impact sizing cut fills and lost in both historical halves.

### [20:36] KILL swarm-matched-cap (`20261128T203516Z_dev_swarm_adaptive_963419`, `20261128T203516Z_dev_swarm_scenarios_c9d2b4` vs `20261128T203038Z_dev_market_v2_235964`)
- **Got:** At historical 20 MW, adaptive gained €171/day (t 0.52 vs 1.65, NOISE) and scenarios lost €319/day (t −1.97 vs 1.65, WORSE).
- **Why / next:** Matching the live cap did not reproduce a gated advantage for either overlay.

### [20:37] KEEP swarm-two-sided (`20261128T203602Z_dev_swarm_two_sided_00144f` vs `20261128T203038Z_dev_market_v2_35b09b`)
- **Got:** The fixed-impact variant passed historical 180 MW at +€1,311/day, t 1.89 vs 1.65, shrink Δ −€170/day (tried #10), LIKELY WINNER'S CURSE. Lead rerun `20261128T203641Z_dev_swarm_two_sided_0c24f1` reproduced the result. Matched historical 20 MW `20261128T203607Z_dev_swarm_two_sided_474ae5` passed at +€331/day, t 1.88 vs 1.65, shrink Δ +€71/day (tried #3).
- **Why / next:** Retain the challenger for dev research. The overlay improved both halves at both historical caps. The five best days accounted for 93% of the 180 MW gain and 88% of the 20 MW gain. The initial screen used an impact profile fitted on overlapping years, so the decision uses the reruns with a fixed impact assumption.

### [20:37] HOLD swarm-two-sided (`20261128T203602Z_dev_swarm_two_sided_a80683` vs `20261128T203150Z_dev_market_v2_c464cc`)
- **Got:** VM shadow Δ +€163/day, t 0.46 vs 1.67, shrink Δ −€671/day (tried #17), NOISE. The replay lost €291/day relative to v2 after removing the best five periods.
- **Why / next:** V2 remains the live choice. The two-sided challenger needs an independently supported conditional fill edge across more live regimes.

The historical panel scored 183 UTC delivery days from 2024-04-01 through 2024-09-30 against archived DA curves with modelled settlement impact. The live shadow panel used 61 fully settled delivery days from 2025-01-01 through 2025-03-02, observed clearing and settlement prices, and the indexed 20 MW gate briefs. Shadow fills use the published clearing prices and infer fills from limit crossings. Gate briefs provide outlook but omit supplemental forecast and notice feeds. The VM snapshot was captured read-only and saved locally as `data/market_index/swarm-r0-2025-03-04.json` (SHA-256 `9ba89744009b3b915af8df5af819fb09e8280900c7eaef905ef21fd60c133676`). Set `SF_SWARM_LIVE` to that file to reproduce the pinned panel.

### [20:40] HYPOTHESIS v2r-rival-flow · Eval
- **Expected:** At least one live dev MDE from lowering the spread forecast in hours when Pastikari and Mixstars are estimated to buy, and raising it when they are estimated to sell. Use only complete prior-day public team PnL and the market spreads available at the gate to estimate their signed MW.
- **Protocol:** Compare against v2r on the archived 20 MW dev panel as a zero-team negative control, using fixed rival behavior proxies there. Run a separate shadow replay on settled live prices with sequential rival fits. Keep the auction-price forecast and execution rules fixed. Hourly rival fills are unavailable for a perfect-flow oracle.

### [20:41] KILL v2r-rival-flow (`20261128T203933Z_dev_v2r_rival_flow_6f1c92` and `20261128T203911Z_dev_v2r_rival_flow_bc923f`)
- **Got:** Historical 20 MW dev (`20261128T203906Z_dev_v2r_rival_flow_511bb5` control) Δ +€13.47/day, t 0.32 vs 1.65, NOISE, gate FAIL. The average fell to −€36.78/day without its best five days. Live 20 MW shadow (`20261128T203906Z_dev_v2r_rival_flow_b1f0d2` control) Δ −€101.03/day, t −1.07 vs 1.67, NOISE, gate FAIL. Both live halves lost. The live flag-off check was IDENTICAL and both flagged runs passed the causality probe.
- **Why / next:** The position proxy and fixed settlement-impact correction did not add reliable value to v2r. Historical curves are zero-team, so the archive result measures what the adjustment does when the rival-flow assumption is false. The live shadow uses observed clearing and settlement with brief outlooks only. It measures price-taking replay, and the live sample overlaps the earlier choice of rival profiles. This decision applies to the tested correction against Pastikari and Mixstars, at the replayed cap. Evaluating a direct flow signal requires independent evidence of rival exposure beyond daily PnL reconstruction.
- **Reproduce:** Use `sf_harness.strategies.v2r_rival_flow:V2RRivalFlow` with `rival_flow` toggled against defaults. The live price input was `SF_SWARM_LIVE=data/market_index/swarm-r0-2025-03-04.json` (SHA-256 `9ba89744009b3b915af8df5af819fb09e8280900c7eaef905ef21fd60c133676`). The public PnL input was the full reset from `https://hackathon.ana.secfo.dev/screen/data` projected to `game_id`, `history_revision`, `server_time`, and `pnl` in `data/market_index/v2r-rival-pnl.json` (SHA-256 `8bc0ff5a78a7abdb978baac67c7cd6eb72aa3e39216be482a6272488f904544f`). Only prior complete days entered each rival fit.

### [20:44] HYPOTHESIS v2rb-hourly-da-bias · Eval
- **Expected:** At least one dev MDE from shrinking the last week's hour-specific DA clearing errors toward v2rb's market-wide correction. A common shift can leave systematic errors at different hours of the day even after it corrects the average price level.
- **Protocol:** Keep v2rb's lag-1 overlay, spread drift, sides and sizing. Vary only the DA limit correction. Forecasts are stored at their historical gates and residuals use products ended by today's gate. Compare against v2rb independently on archived curves and the pinned live replay.

### [20:45] HYPOTHESIS v2rb-solar-seasonality · Eval
- **Expected:** At least one dev MDE from correcting the solar imbalance forecast for annual patterns that vary by daylight hour. The effect should be concentrated in daylit periods and may vary by season.
- **Protocol:** Fit one annual sine/cosine pair per UTC hour on v2's archived daylight solar residuals as of each gate. Convert the corrected solar imbalance through v2's existing price coefficients and add it to the v2rb spread. Keep its lag-1, daily drift, DA bias and order rules. Test a perfect-solar oracle on the archive, then compare the flag on historical curves and independently on settled live prices.

### [20:45] HOLD v2rb-hourly-da-bias (`20261128T204337Z_dev_v2rb_replay_a9c89a` vs `20261128T204221Z_dev_v2rb_replay_c45571`)
- **Got:** Over 61 pinned live delivery days at 20 MW, Δ +€373/day, t 1.86 vs 1.67, bootstrap p5 +€42/day, gate PASS, shrink Δ −€119/day (tried #21), LIKELY WINNER'S CURSE. Weekdays and weekends improved, and dropping the best five days leaves +€129/day. The first half gained €730/day and the second gained €4/day.
- **Historical:** At 20 MW, `20261128T204308Z_dev_v2rb_replay_fec338` vs `20261128T204221Z_dev_v2rb_replay_5a72c0` delivered −€40/day, t −0.44 vs 1.65, NOISE. At 180 MW, `20261128T204308Z_dev_v2rb_replay_a5c12c` vs `20261128T204221Z_dev_v2rb_replay_d4bf81` delivered +€47/day, t 0.07 vs 1.65, NOISE. The live flag-off run `20261128T204308Z_dev_v2rb_replay_0ac006` was IDENTICAL.
- **Upstream benchmark:** v2rb from `origin/master` at `7e06166` runs v2r’s prior-morning spread overlay, v2rd’s rolling DA limit-price correction, and a capped EWMA shift of settled spread forecast errors. Against plain v2 it scored +€407/day in the pinned live replay, +€135/day at historical 20 MW and +€1,064/day at historical 180 MW. All three comparisons were NOISE. The replay reproduced upstream order prices and sizes on checked historical and live days using the same input and forecast-state assumptions.
- **Why / next:** Retain the hourly variant as a replay flag. The live evidence is sensitive to sample period and trial count, and neither archive panel confirms the gain. The VM connection timed out, so the live evidence uses the existing snapshot through 2025-03-02 with recorded 20 MW briefs and price-taking settlement. Confirm against later settled rounds with the same fixed recipe.

### [20:46] KILL v2rb-solar-seasonality (`20261128T204535Z_dev_v2rb_solar_420977` and `20261128T204535Z_dev_v2rb_solar_dd41cd`)
- **Got:** Historical 20 MW dev vs v2rb (`20261128T204221Z_dev_v2rb_replay_5a72c0`) Δ −€7.97/day, t −0.05 vs 1.65, NOISE, gate FAIL. Live 20 MW shadow vs v2rb (`20261128T204221Z_dev_v2rb_replay_c45571`) Δ −€100.41/day, t −0.40 vs 1.67, NOISE, gate FAIL. Both panels gained in the first half and lost in the second. The flag-off run `20261128T204450Z_dev_v2rb_solar_969fce` was IDENTICAL and both candidates passed the causality probe.
- **Why / next:** The archive's perfect-daylight-solar diagnostic (`20261128T204515Z_dev_v2rb_replay_e998ab`) gained €5,449.63/day with access to realised solar. The calendar-only correction captured no reliable part of that gain. This decision applies to the per-hour annual harmonic added to v2rb. The live replay uses the pinned brief outlooks and market prices without the supplemental forecast and outage feeds.
- **Reproduce:** Evaluate `sf_harness.strategies.v2rb_solar:V2RBSolar` with `{"solar_seasonality":true}` against plain v2rb on either panel. The v2rb bot reads `SF_V2RB_SOLAR_SEASONALITY`; the default is off.

### [20:49] HYPOTHESIS v2rb-solar-geometry · Eval
- **Expected:** Better daylight solar MAE across seasons and at least one dev MDE of PnL by separating astronomical geometry from day-specific forecast information. Fits use only archived hours published by each gate.
- **Protocol:** Infer effective solar geometry and a smooth upper production envelope from pre-dev data, then calibrate the four provider forecasts and revisions relative to it. Compare the direct solar estimate with v2's solar estimate, and gate the v2rb spread substitution separately on archived curves and settled live markets. The earlier daylight-solar oracle supplies the headroom check.

### [20:57] KILL v2rb-solar-geometry (`20261128T205543Z_dev_v2rb_solar_geometry_9b55b4` and `20261128T205543Z_dev_v2rb_solar_geometry_47467a`)
- **Forecast:** Daylight MAE on all complete 2024 UTC days fell from 1,162.42 to 1,148.31 MW (`20261128T205447Z_dev_solar_forecast_2d07e2` vs `20261128T205339Z_dev_solar_forecast_ad8952`, t 1.56 vs 1.65). The comparable Apr–Sep window improved by 5.07 MW (`20261128T205423Z_dev_solar_forecast_fef5f8`). On the pinned live panel MAE fell from 1,042.28 to 1,004.62 MW (`20261128T205423Z_dev_solar_forecast_16dcfa` vs `20261128T205244Z_dev_solar_forecast_84749f`, t 1.31 vs 1.67), while live bias and RMSE worsened. All three gates failed with NOISE.
- **Trading:** Historical 20 MW dev Δ +€355.32/day (t 1.17 vs 1.65); live 20 MW shadow Δ +€188.32/day (t 0.54 vs 1.67). Both were NOISE, failed the gate and turned negative after removing their best five days. Both passed the causality probe. Live flag-off `20261128T205543Z_dev_v2rb_solar_geometry_6b87e9` was IDENTICAL to upstream v2rb.
- **Why / next:** Geometry gives a transferable daylight response. The provider forecasts already capture most of it, and the residual day-specific weather is the harder forecasting task. The external irradiance comparison found little evidence of incremental signal once we accounted for daylight and the providers. Keep the physical forecast callable for research and leave its substitution into live v2rb off. This decision applies to the tested archived calibration and 20 MW execution.
- **Reproduce:** Use `sf_harness.strategies.solar_geometry:SolarForecast` on `solar_archive_year`, `solar_archive` or `solar_live`, and `sf_harness.strategies.solar_geometry:V2RBGeometry` for trading. Both enable the flag with `{"solar_geometry":true}`. Live uses the same pinned market input as the v2r rival-flow experiment. Direct forecast scoring joins released Jan 1–Mar 2 hourly `solar_mw` in `data/market_index/solar-live-2025-03-02.json` (SHA-256 `b5d26ef00ffa974c53e48be3431852d01d345d8e37275fdc1037be27a474db06`, sourced from complete local index releases and the organiser's released hourly endpoint). Earlier development runs used centered ridge features. The final runs use uncentered RMS scaling to allow an envelope-weighted bias.

### [21:00] Operator rollout decision · v2rb-solar-geometry
- **Decision:** The user directed a live default switch as an exception to the dev-gate result above. The v2rb production path now uses solar geometry directly. Research replays keep their default-off comparison.
- **Verification:** Applied the three-file bot patch to upstream `40d509a` in a temporary copy. The unstaged service environment produced identical v2rs order books to the previous solar-enabled build at the one-order and split-ladder caps. Live activation is coordinated by the existing order-writer operator.
