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

### [21:03] HYPOTHESIS v2rs-wind-power · Eval
- **Expected:** Physically transformed wind forecasts, capacity-dependent provider disagreement and forecast ramps improve hourly wind power and clear at least one dev MDE in v2rs. The gain should be strongest where providers disagree or wind generation is ramping.
- **Protocol:** Use a bounded capacity-factor calibration of the four gate forecasts, with the cubic-response transform and available wind revisions. Fit archived outcomes preceding the gate. Compare forecast MAE across a full archive year and the settled live panel. Score the trading substitution on top of solar-enabled v2rs at the one-order 20 MW limits. Test perfect wind as an archive diagnostic first.

### [21:12] HYPOTHESIS v2rs-wind-recent-bias · Eval
- **Expected:** A recent, production-level-dependent correction improves live forecast MAE and at least one dev MDE of PnL when the game's wind provider bias drifts away from the archive fit.
- **Protocol:** Start from the original v2 wind component inside solar-enabled v2rs. Regress settled forecast errors on normalised forecast output over the trailing 14 days, with shrinkage toward zero and bounds at fleet capacity. Use the gate-recorded forecast for each past hour and only products ended by the target gate. Score independently on the historical and live dev panels.

### [21:14] KILL v2rs-wind-power (`20261128T211230Z_dev_v2rs_wind_power_f5a36c` and `20261128T211230Z_dev_v2rs_wind_power_705c10`)
- **Forecast:** Full-year hourly MAE improved by only 0.44 MW, NOISE (`20261128T211125Z_dev_wind_forecast_f80f00`). Live MAE worsened by 33.90 MW, WORSE, t −2.12 vs 1.67 (`20261128T211056Z_dev_wind_forecast_e7334f)). Live mean overforecast rose from 465.51 to 616.39 MW.
- **Trading:** Against solar-enabled v2rs at 20 MW, historical delta +€204.85/day (t 0.97 vs 1.65) and live delta −€613.40/day (t −1.50 vs 1.67). Both gates failed with NOISE. Live lost in both halves. The flag-off live replay was IDENTICAL. Perfect realised wind diagnostic `20261128T211204Z_dev_v2rb_solar_geometry_4b188e` found archive headroom of €6,162.99/day, using information unavailable at gate.
- **Why / next:** The fixed archive calibration amplifies the wrong live wind bias. The separate ERA5 weather comparison found weak incremental association and worsened later forecast RMSE. See `research/wind_external_data.md`.

### [21:14] KILL v2rs-wind-recent-bias (`20261128T211230Z_dev_v2rs_wind_recent_b3c9b8` and `20261128T211230Z_dev_v2rs_wind_recent_a142a2`)
- **Forecast:** Full-year MAE worsened by 44.79 MW, WORSE (`20261128T211213Z_dev_wind_recent_forecast_006f25`). Live MAE worsened by 12.46 MW, NOISE (`20261128T211213Z_dev_wind_recent_forecast_8c5404`), although the mean overforecast fell from 465.51 to 36.80 MW.
- **Trading:** Historical delta −€808.86/day, WORSE (t −2.56 vs 1.65); live delta −€277.99/day, NOISE (t −0.31 vs 1.67). Both gates failed, and the live PnL gain in the first half reversed in the second. Flag off `20261128T211300Z_dev_v2rs_wind_recent_f06b11` was IDENTICAL. Changing the live outcome sidecar after a gate left all earlier orders' wind corrections unchanged.
- **Why / next:** A smaller average bias did not translate into better hourly estimates or trades. Preserve the current wind forecast. Further wind research would need independent evidence on forecast revision behavior around large ramps.
- **Reproduce both:** Use `wind_archive_year` and `wind_live` with `WindForecast` or `WindRecentForecast` for direct forecast evaluation, and `market_archive_20` or `market_live` with `V2RSWind` or `V2RSWindRecent` for the one-order trading replays. The live capture used the same pinned market snapshot as the solar test and settled hourly `wind_mw` in `data/market_index/wind-live-2025-03-02.json` (SHA-256 `5df715019253d6f4a032ff64fa26525a5b9d1fd869771773e386521ec337a73f`). The captured live briefs omit supplemental revisions.

### [21:18] HYPOTHESIS v2rs-channel-wind · Eval
- **Expected:** A Channel-specific daylight and coastal boundary-layer response improves wind residuals in hours with appreciable land heating and weaker background flow.
- **Protocol:** Approximate land–water thermal contrast using gate solar outlook scaled by regional solar geometry. Apply a simplified damped, rotating wind response and learn the mapping to fleet power from earlier game data. Compare with unadjusted wind on full-year archive forecasts and the pinned settled live panel. Reuse the perfect-wind archive diagnostic.

### [21:18] HYPOTHESIS v2rs-coastal-location · Eval
- **Expected:** If a different region gives the simulator a more realistic timing, the same physics fitted at alternative coastal coordinates should improve later forecasts more than the Channel and generic UTC calendar controls.
- **Protocol:** Freeze location before scoring by selecting on blocked 2023 forecast errors only. Record the winning sites per block, then evaluate 2024 and settled 2025 separately. Treat the selected coordinates as an effective response, pending independent location evidence.
- **Location diagnostic:** Because the pre-2024 search selected Oregon in the pooled fit, compare it with a synthetic control retaining Channel latitude but using the Pacific solar clock. This additional control was proposed after seeing the training-period site choice and is excluded from site selection.
- **Timing correction:** Use a periodic initial state based on a repeat of the gate-known daily solar forcing. Resetting the coastal response at UTC midnight can break the local afternoon of a longitude-shifted site. Rerun all panels after fixing this boundary condition.
- **Corrected location diagnostic:** The periodic-boundary search selects central Chile on pooled 2023 data. Use its longitude for the post-selection clock control after the timing fix.

### HYPOTHESIS thermal-stack-da · Eval
- **Expected:** At least one dev MDE from modeling the transition from cheap thermal to higher-priced supply in the DA forecast. The gain should come from low-net-load hours, especially when strong solar pushes the expected clearing into that transition.
- **Protocol:** Replay archived curves with incremental solar and fixed demand and thermal offers as a mechanism check. Test a DA-only two-knot net-load fit against plain v2 with the same spread and execution logic. Check headroom with exact DA as an oracle.

### HYPOTHESIS thermal-stack-fuel · Explore
- **Expected:** A fuel-indexed DA supply stack improves clearing forecasts in periods of material changes in relative fuel prices. Test only when archive and live forecasts use the same as-of commodity quotes.

### HYPOTHESIS thermal-stack-returns · Explore
- **Expected:** A unit-type-aware outage-return model improves spread estimates when at-risk capacity likely sits near or below the marginal offer. Use published notices and historical stack observations. Test separately from a general net-load interaction, which has already been explored.

### [21:21] HOLD v2rs-channel-wind (`20261128T211934Z_dev_v2rs_coastal_wind_afbc3b` and `20261128T211934Z_dev_v2rs_coastal_wind_bac490`)
- **Forecast:** Channel MAE gain +1.04 MW across full-year 2024, NOISE (t 0.97, `20261128T211934Z_dev_coastal_wind_forecast_8b3d3a`), and +8.59 MW on settled live briefs, PASS (t 2.24, `20261128T211934Z_dev_coastal_wind_forecast_d3daf1`). Live UTC hour/season control worsened MAE by 2.79 MW (NOISE, `20261128T211942Z_dev_coastal_wind_forecast_5657a0`).
- **Trading:** Historical +€78.93/day, PASS (t 2.28 vs 1.65). Live +€207.54/day, PASS (t 1.90 vs 1.67), with `LIKELY WINNER'S CURSE` after trial adjustment. The gain stayed positive on both halves and after removing the best five days of each trading run. Both panels were one-order 20 MW replays. The wind-flag-off live run was IDENTICAL, `20261128T211752Z_dev_v2rs_coastal_wind_542f63`.
- **Why / next:** The specific physical proxy helps on this live sample, and archive trading gains are concentrated. Keep it as a research candidate. A fresh live sample and evidence on the predicted weak-background/thermal regime are needed before select. No historical real-world weather inputs were used. See `research/wind_coastal.md`.

- **Thermal-stack DA scope:** The unrestricted perfect-DA anchor was a BAN in the archive waterfall. Test the original low-net-load mechanism in isolation by replacing the DA anchor only through the upper edge of the cheap-thermal band. Use a matching low-net-load oracle before gating the fitted variant.

### [21:22] KILL v2rs-coastal-location (`20261128T212113Z_dev_coastal_wind_forecast_3bfb27` and `20261128T211950Z_dev_coastal_wind_forecast_7b6353`)
- **Got:** Pooled 2023 selection picked central Chile, while individual folds selected different sites. Forecast MAE worsened by 0.27 MW on full-year 2024 and 1.01 MW in live relative to the native wind forecast, both NOISE. Against the Channel, the fitted location was worse by 9.60 MW in live, WORSE (`20261128T211957Z_dev_coastal_wind_forecast_44a805`). The post-selection hybrid clock control beat Chile by 15.57 MW, PASS (`20261128T212028Z_dev_coastal_wind_forecast_a63200`).
- **Trading:** Fitted-location archive −€60.23/day (NOISE, `20261128T212030Z_dev_v2rs_coastal_wind_64505d`); live +€41.86/day (NOISE, `20261128T211947Z_dev_v2rs_coastal_wind_50a0ad`). Both dev gates failed.
- **Why / next:** The tested scalar coastal response cannot identify the wind fleet. Location choice changed across training folds and with the UTC boundary correction. The hybrid shows that phase and latitude effects can be confounded even after removing the boundary artifact. Retain the Channel as a useful modeling hypothesis. Fleet metadata or gate-time wind direction and land–sea temperature contrast would provide a stronger regional test.
- **Reproduce:** Use `sf_harness.strategies.coastal_wind:CoastalWindForecast` on the existing wind panels and `V2RSCoastalWind` on the 20 MW market panels. Set `{"coastal_wind":true,"site":"English Channel"}` or `"fitted"`. The final summaries use periodic initial conditions; earlier runs used the cold UTC-midnight reset. The full-year and live input hashes are unchanged from the wind experiment above.

### KILL thermal-stack-da (`20261128T212254Z_dev_thermal_stack_5ab05b` vs `20261128T212140Z_dev_market_v2_50216c`)
- **Auction check:** In the zero-team archive dev panel, add a 1 GW offer at €0/MWh to each hourly supply curve and hold demand and the existing offers fixed. Verify that inserting the price breakpoint alone preserves clearing. Measure expensive cleared MW as `max(0, cleared volume − cumulative supply at the cutoff)`. Clearing price and expensive cleared MW never increased. Some expensive supply was displaced at each tested cutoff of €20, €50, €80 and €100/MWh. The auction curves aggregate offers. They identify neither fuel-specific schedules nor realised thermal output.
- **As-of:** Gate outlook load, solar, wind and announced thermal capacity are available for the same delivery hour. Forecast revisions and notices are eligible by publication time. Today's clearing and curves are outcomes. Today's realised fundamentals arrive after delivery. The archive quote loader emits `gas_px`, `coal_px` and `co2_px`. V2 looks for unsuffixed names, and its live path omits quotes.
- **Oracle:** Replacing the DA anchor with exact clearing everywhere cost €231.19/day in the archive (`20261128T212151Z_dev_thermal_stack_perfect_da_309b9f`, BAN). Restricting the same substitution to forecast net load up to 9 GW cost €188.70/day in the archive (`20261128T212247Z_dev_thermal_stack_perfect_low_da_acbdcd`, BAN, both halves negative). The matched live oracle gained €77.92/day (t 0.65, `20261128T212245Z_dev_thermal_stack_perfect_low_da_2329ec`). The archive BAN stopped the fitted archive test.
- **Trading:** The gated live shadow fit on Jan 1 through Mar 2 yielded −€8.60/day, gate FAIL, t −0.24 vs 1.67, NOISE. The causality probe passed. Archive flag-off parity was IDENTICAL (`20261128T212202Z_dev_thermal_stack_8a3599`). The replay uses the local branch's plain v2 baseline and leaves the spread model fixed. The result applies to a DA bid-anchor adjustment in that execution rule.
- **Reproduce:** Use `sf_harness.strategies.thermal_stack:ThermalStack` with `{"enabled":true}` on `market_live` against `sf_harness.strategies.market_base:MarketV2` with `SF_SWARM_LIVE=data/market_index/swarm-r0-2025-03-04.json`. The physical auction effect is present. A fuel-aware stack and outage exposure remain open mechanisms.

### [21:24] HYPOTHESIS v2rs-channel-wind-fresh · Eval
- **Expected:** The fixed English Channel wind correction remains positive against solar-enabled v2rs on later live rounds, with no trial-adjusted warning.
- **Protocol:** Freeze code and parameters from `0840a2b`. Replay the early settled rounds as warm-up, then score only newly captured complete live days beginning 2025-03-03. Use their official briefs and observed cleared prices. Compare the original solar-enabled v2rs and the Channel correction at the unchanged one-order limits. This is a shadow replay, so both books face the observed auction price.

### HYPOTHESIS thermal-stack-fuel-price · Eval
- **Expected:** At least one dev MDE of day-ahead MAE improvement from conditioning exposure to gas, coal and carbon costs on forecast net load. The mechanism predicts less exposure to expensive fossil offers in high-solar, low-net-load hours.
- **Protocol:** Fit the same v2 day-ahead ridge with two added fuel-stack terms. Estimate typical gas and coal marginal generation costs from gate-eligible delivery-maturity quotes. Ramp exposure to the cheaper and then the more expensive fuel as net load rises. Score direct day-ahead MAE on both existing dev panels, with a high-solar slice fixed at 35% of installed solar capacity. Keep the prior separate execution result as the decision on changing live bids.

### [21:26] KILL v2rs-channel-wind-fresh (`20261128T212615Z_dev_v2rs_coastal_wind_5d326a` vs `20261128T212606Z_dev_v2rs_coastal_wind_f53f3c`)
- **Got:** Across 52 fresh settled rounds from 2025-03-03 through 2025-04-23, the fixed Channel correction lost €98.93/day against solar-enabled v2rs (t −1.03 vs 1.68, NOISE, gate FAIL). Total delta −€5,144.31. The second half averaged −€211.09/day and downside tail worsened. Both runs passed causality.
- **Why / next:** Keep the research implementation and do not switch the live wind forecast. The predeclared candidate's earlier live gain did not persist on later rounds.
- **Replay:** Pinned `data/market_index/coastal-fresh-r0-through-2025-04-23.json` (SHA-256 `1d5357aeda459484e7fce55c3bf39e30479b2985e3d678c34bf07ccc37f3ee41`) combines the earlier pinned market through March 2 with official opening briefs and complete released market hours through April 23. Replayed the entire input with the unchanged `V2RSCoastalWind`, then restricted the usual market scorer's daily PnL periods to March 3 onward. Brief outlooks were available throughout and supplemental forecast runs were absent.

### HYPOTHESIS thermal-stack-fuel-exposure · Eval
- **Expected:** Given the live price-forecast result, net-load-dependent fuel exposure contributes at least one dev MDE beyond the same fuel-cost regressors held constant across hours. The expected incremental improvement is strongest in high-solar hours.
- **Protocol:** Use the same costs, ridge, gates and panels in a constant-exposure control. Gate the original fuel-stack model against that control to separate the benefit of the attributed mechanism from the gain due to knowing the price of fuel.

### HYPOTHESIS thermal-stack-fuel-bids · Eval
- **Expected:** Improving the DA price across all regimes may improve live bid limits, given the forecast gain. First rerun the unrestricted exact-DA anchor on the matching pinned live panel. The earlier live ceiling covered only low-net-load hours.

### HYPOTHESIS thermal-stack-fuel-fresh · Eval
- **Expected:** The frozen fuel-cost features retain a meaningful day-ahead MAE gain versus v2 on live days from March 3 onward. Compare both the constant and net-load-aware models with the same as-of quotes. Use earlier live days only to construct v2's trailing-spread inputs.

### [21:29] HYPOTHESIS v2rs-coastal-response-search · Eval
- **Expected:** Coarse tuning of the land, water and drag response times, plus a location ensemble selected on separate training blocks, improves stability over a single hard-coded coastal configuration.
- **Protocol:** Compare fast, original and slow response triplets across an expanded coastal grid. Freeze selection on the same blocked 2023 data, before the first 2024 gate. Test a tuned Channel-only control and an equal-weight ensemble of block winners. Score on 2024 wind and the two existing settled live panels without selecting on any of them. Treat the already examined replay panels as dev, not as untouched confirmation.

### KEEP thermal-stack-fuel-price and thermal-stack-fuel-fresh · Day-ahead forecast research
- **Initial live:** From Jan 1 to Mar 2, direct day-ahead MAE fell from €24.01/MWh for v2 (`20261128T212704Z_dev_v2_da_price_b324af`) to €11.30 for constant fuel exposure (`20261128T212801Z_dev_constant_fuel_da_price_f24fe1`, GATE PASS, t 9.47 vs 1.67) and €11.18 for net-load-dependent exposure (`20261128T212728Z_dev_fuel_da_price_00918b`, GATE PASS, t 8.38). This was a forecast score.
- **Fresh live:** From Mar 3 to Apr 23, frozen constant exposure reduced MAE from €19.02 to €11.06/MWh (`20261128T212914Z_dev_constant_fuel_da_price_e9f444` vs `20261128T212901Z_dev_v2_da_price_a87203`). Gate PASS, t 7.16 vs 1.68, MDE €2.77/MWh. Gains survived dropping the strongest five days and were positive in both halves. High-solar MAE fell from €13.22 to €11.06/MWh. The baseline score was verified against v2's actual DA model. The scorer passed its independent fixture and the evaluated models passed causality.
- **Archive:** The constant fuel variant worsened MAE from €14.87 to €15.42/MWh (`20261128T212811Z_dev_constant_fuel_da_price_71cfc3`, NOISE). The conditional fuel stack scored €14.77/MWh (`20261128T212728Z_dev_fuel_da_price_4c9636`, NOISE vs v2). Flag-off parity was IDENTICAL (`20261128T212704Z_dev_fuel_da_price_393c01`). Perfect DA forecasts have zero MAE (`20261128T212728Z_dev_oracle_d61aca`).
- **Inputs:** The exchange supplies `commodity`, `delivery_date`, `trade_date` and `price` via `GET /api/game/commodity-quotes`. Captured published quotes in three-maturity-day windows, retained each maturity's latest row per commodity with `trade_date <= simulated_gate_at`, and verified the Dec 31 quote run against the archive. The feed stayed on one game ID. `SF_FUEL_LIVE_QUOTES` optionally points to a JSON object with those rows under `rows`. Local quote files `fuel-live-2025-03-03.json` (`c7561c056ecd457483e552a1e8de616208448eb6efaebb96894b70c44032567d`) and `fuel-live-2025-04-23.json` (`1bed7d68ee774b2a58b1920f25370cfa55c4721814f5a213f50fc2434bf2d2c9`) pair with the earlier swarm and fresh coastal market snapshots.
- **Reproduce:** Score `sf_harness.strategies.fuel_day_ahead:ConstantFuelDayAhead` or `FuelDayAhead` with `{"fuel_stack":true}` against `V2DayAhead` on `da_price_archive`, `da_price_live` or `da_price_live_fresh`. Set `SF_SWARM_LIVE` to the corresponding pinned market replay for either live panel.

### KILL thermal-stack-fuel-exposure · Live day-ahead forecast research
- **Got:** Changing fuel exposure with net load improved initial live MAE by €0.11/MWh vs constant exposure (t 0.30, NOISE, `20261128T212831Z_dev_fuel_da_price_6a2bcf`). It worsened fresh live MAE by €1.64/MWh (t −3.91 vs 1.68, WORSE, `20261128T212927Z_dev_fuel_da_price_68323e`). It also worsened high-solar MAE on both live panels. The archive interaction improved €0.64/MWh against the weaker constant-fuel control (`20261128T212831Z_dev_fuel_da_price_4d4ab3`) and failed against v2.
- **Why:** Gate-time fuel prices explain the live forecast gain. This particular interaction contributes no reliable live forecast gain and does not establish a gas-dispatch estimate.

### KILL thermal-stack-fuel-bids · Exact DA limit anchor
- **Got:** In the initial settled live replay, exact day-ahead prices as the limit anchor changed v2 PnL by +€50.31/day, t 0.05 (NOISE, `20261128T212822Z_dev_thermal_stack_perfect_da_61ddfc`). The archive oracle was already negative. Retain constant fuel exposure for forecast research. Live order placement still uses the existing policy.

### [21:31] KILL v2rs-coastal-response-search (`20261128T212933Z_dev_v2rs_coastal_search_252b32` and `20261128T212947Z_dev_v2rs_coastal_search_05295f`)
- **Selection:** Expanded to 16 coastal sites and three sets of land, water and drag response times. Channel-only training selected the slower 6/72/10-hour settings with and without supplemental feeds. The expanded search picked Cook Strait, the Channel or New England, and central Chile in different 2023 blocks. The ensemble averaged those block winners.
- **Forecast:** Tuned Channel improved hourly MAE by 1.62 MW on full-year 2024 (NOISE, `20261128T212922Z_dev_coastal_search_forecast_13f494`) and 10.04 MW on the January–March live panel (PASS, `20261128T212922Z_dev_coastal_search_forecast_e6c52d`). The location ensemble improved MAE by 1.11 MW on the archive (NOISE, `20261128T213012Z_dev_coastal_search_forecast_0d39dd`) and 5.52 MW live (PASS with LIKELY WINNER'S CURSE, `20261128T212930Z_dev_coastal_search_forecast_e30511`).
- **Trading:** On the same 52 recently examined rounds as the fixed-Channel replay, tuned Channel lost €72.29/day against v2rs (t −0.70 vs 1.68) and the ensemble lost €131.99/day (t −1.64 vs 1.68). Both failed the dev gate with NOISE. Flag off `20261128T212922Z_dev_v2rs_coastal_search_0e0172` was IDENTICAL. All flagged panels passed causality.
- **Why / next:** The tuned Channel forecast reduces average MW error slightly, but that is insufficient for a trading switch. The site winners are inconsistent and do not establish the fleet location. Keep the existing wind forecast. The repeated March–April panel is a development comparison. Reproduction uses the same pinned panels as the fixed Channel tests, `CoastalSearchForecast` or `V2RSCoastalSearch`, and `{"coastal_search":true,"recipe":"channel"}` or `"ensemble"`.

### HYPOTHESIS thermal-stack-fuel-bid-measure · Eval
- **Expected:** Using the constant-fuel DA forecast as the bid anchor may change shadow PnL across live price regimes. Prior exact-DA anchoring was inconclusive, so a gain under one MDE is plausible.
- **Protocol:** Measure the requested realised PnL effect on the two pinned live dev windows and the pooled panel. Hold v2's spread, order sides, sizing and execution rule fixed. Reuse the prior exact-DA ceiling and the frozen constant-fuel forecast.

### [21:33] HYPOTHESIS v2rs-inland-wind · Eval
- **Expected:** A land-only boundary-layer proxy improves wind residuals if the fleet's timing reflects daytime mixing and after-sunset inertial response rather than a marine thermal contrast.
- **Protocol:** Choose locations on blocked 2023 wind residuals using a fixed continental grid. Freeze the choice before scoring the complete 2024 wind panel, the early settled live wind panel and the already examined March–April trading panel. Use astronomical geometry and gate-time game outlooks. Reuse the earlier perfect-wind diagnostic as the headroom check.

### KILL thermal-stack-fuel-bid-measure · Pooled v2 live shadow
- **Got:** Across 113 settled UTC days, mean PnL increased from €3,860.97 to €4,811.58/day, a gain of €950.61/day and €107,419.16 total. The pooled gate failed (t 1.24 vs 1.66, NOISE, bootstrap p5 −€317.89/day). The gain drops to €340.41/day without its five best days. Control `20261128T213319Z_dev_market_v2_534c96`, candidate `20261128T213337Z_dev_fuel_bid_v2_f697df`.
- **Early:** Jan 1–Mar 2 (61 days) lost €477.88/day (t −0.57 vs 1.67, NOISE). Control `20261128T213319Z_dev_market_v2_76536e`, candidate `20261128T213337Z_dev_fuel_bid_v2_fbca92`.
- **Later:** Mar 3–Apr 23 (52 days) gained €2,626.34/day (t 2.42 vs 1.68, PASS). Both halves gained, and excluding the best five days leaves +€1,426.10/day. Control `20261128T213319Z_dev_market_v2_88b341`, candidate `20261128T213337Z_dev_fuel_bid_v2_12ff9f`.
- **Why:** The later gain is broad within its window and reverses the early-window result. The combined test does not justify enabling the policy. Fuel prices affect only submitted limit prices. Order sides and submitted MW match the base. Fill differences reflect crossing the observed clearing price. Shadow scoring does not estimate own price impact. Flag-off was IDENTICAL (`20261128T213329Z_dev_fuel_bid_v2_3cc50e`), and the candidate passed causality on each panel.
- **Reproduce:** Use `sf_harness.strategies.fuel_bids:FuelBidV2` with `{"fuel_bid_anchor":true}` against `MarketV2` on `fuel_market_live` for the early and pooled panels and `fuel_market_live_fresh` for the later panel. Set `SF_SWARM_LIVE` to the matching pinned market input. For the pooled panel, use the fresh market input and set `SF_FUEL_LIVE_QUOTES=data/market_index/fuel-live-2025-04-23.json`.

### [21:35] KILL v2rs-inland-wind (`20261128T213400Z_dev_v2rs_inland_wind_718859`)
- **Got:** The blocked 2023 search chose the Kansas Great Plains on pooled errors, with the South African Highveld, Kansas and Argentine Pampas winning in different blocks. Full-year 2024 wind MAE improved by 0.49 MW (NOISE, `20261128T213400Z_dev_inland_wind_forecast_53013f`). Early live MAE improved by 3.16 MW (PASS, `20261128T213400Z_dev_inland_wind_forecast_d5ca5d`). The March–April trading replay lost €5.60/day, t −0.05 vs 1.68, NOISE, gate FAIL. Flag off was IDENTICAL and all flagged panels passed causality.
- **Why / next:** Inland physics is plausible and marginally improves early live wind errors, but this fitted proxy shows no trade gain or stable geographic identification. Preserve the live baseline. The earlier coastal comparison and this inland comparison both use scalar gate forecasts without independent terrain or directional observations. See `research/wind_coastal.md`.
- **Reproduce:** Use `InlandWindForecast` on the existing wind panels or `V2RSInlandWind` on the same March–April market replay and score only its defined later dates. Enable `{"inland_wind":true}`.

### HYPOTHESIS thermal-stack-fuel-fill-attribution · Eval
- **Expected:** The difference in PnL across the two live windows comes from which additional fills the new limits let through and which base fills they drop. Attribute PnL by buy/sell and added/removed fill. As a separate retrospective split, report hours with forecast solar at least 35% of installed capacity, and hours without forecast solar.
- **Protocol:** Replay the original fixed sides, sized volumes and both sets of limit prices against the same shadow clearing and settlement. Require the fill attribution to reconcile to the scorer's exact paired daily PnL.

### HOLD thermal-stack-fuel-fill-attribution · Explanation of the two replay windows
- **Measurement:** Paired score reconciled every delivery day's PnL change to the changed fills, using identical submitted sides and MW and the original shadow execution. Both runs passed causality. Jan 1–Mar 2 `20261128T213650Z_dev_fuel_bid_attribution_58b0bd`, Mar 3–Apr 23 `20261128T213650Z_dev_fuel_bid_attribution_2a2476`.
- **Early:** The lower limits added 86.31 MWh/day of sells at a weighted realised edge of +€0.18/MWh, only +€15.64/day. Dropped buys cost €481.94/day net, and dropped sells cost €11.58/day. The total was −€477.88/day.
- **Later:** The lower limits added 112.91 MWh/day of sells at a weighted realised edge of +€20.27/MWh, contributing €2,288.51/day. Dropped buys added €337.82/day by avoiding more losses than winners. The total was +€2,626.34/day.
- **Why:** All intended sells, priced as if filled, carried +€3.92/MWh in the early window and +€16.78/MWh later. The marginal sells admitted by the fuel-aware limit were less profitable than the broader set early and more profitable later. The main difference was realised spread on added sells, along with the reversal in the value of dropped buys. The later gain included €603.38/day at forecast solar ≥35% of installed capacity and €1,408.73/day with effectively zero forecast solar. These are retrospective execution effects, with no observed gas dispatch or established gate-time rule for identifying the favourable window.
- **Reproduce:** Evaluate `sf_harness.strategies.fuel_bids:FuelBidAttribution` with `fuel_attribution_live` or `fuel_attribution_live_fresh` and the matching prior `SF_SWARM_LIVE` snapshots.

### [21:39] HYPOTHESIS v2rs-wind-front-revisions · Eval
- **Expected:** Provider-specific revision momentum and an estimate of whether wind ramps move earlier or later recover at least one dev MDE when providers are consistently moving a feature across hours.
- **Protocol:** Hold the solar-enabled v2rs forecast and execution fixed. Fit a residual on two genuine wind revisions per provider and a local projection of the revisions onto the curve's time derivative, which separates time shifts from broad level changes. Archive fits use settled pre-gate wind only. Reconstruct a live feed-enriched panel, filter by each historical gate, and compare against the same feed-enriched v2rs baseline. Use the prior perfect-wind diagnostic for headroom.

### [21:40] HYPOTHESIS wind-headroom-level-vs-shape · Eval
- **Expected:** Most perfect-wind headroom is in within-day shape if flow shifts and ramps dominate. Test the daily mean residual and the zero-mean hourly residual separately through the same execution.
- **Protocol:** Run archive-only aspect oracles for those two wind components on the same solar-enabled v2rs baseline. Realised target information is used only by the explicitly marked oracle.

### HYPOTHESIS thermal-stack-fuel-trailing-edge · Eval
- **Expected:** Gate-time tracking of the fuel anchor's recent incremental fill PnL by side can protect against the early live loss while retaining some of the later sell gain. A full walk-forward archive tests whether the original fuel anchor or this correction adds net PnL across more market regimes.
- **Protocol:** Enable the fuel-aware limit for a side only if its incremental shadow PnL over the preceding 28 UTC days is positive, using at least seven days and only complete days settled by the gate. Do not tune the window on these panels. Use the full existing historical engine's July 2023 start and exclude incomplete delivery days. Replay one-order 20 MW limits on historical auction curves with modelled impact and on the pinned live shadow panels. Compare the unchanged v2, the frozen unconditional anchor, and this correction.

### [21:43] HYPOTHESIS v2rs-wind-gate-state · Eval
- **Expected:** The most recent completed wind hours inform the following day's mean wind error when the provider outlook shows a persistent wind regime. This can recover part of the daily-level oracle headroom.
- **Protocol:** Use only the prior day's 06–11 UTC generation and gate forecasts. Fit their mean error and trend, conditioned on similarity to the next day's wind outlook, to the native wind component's daily residual. Train on complete archive days available before each gate. Compare with feed-enriched v2rs on the later live panel. This is distinct from the older trailing two-week bias correction.

### HOLD thermal-stack-fuel-trailing-edge · Live shadow and full historical walk-forward
- **Rule:** Apply the fuel-aware anchor separately for buys and sells when its incremental shadow PnL was positive over the preceding 28 calendar days. Require seven complete days settled by the gate. Build both books with the original forecasts and order sizes. A fixture checked the day-count requirement and excluded the partially settled previous day. Flag-off was IDENTICAL (`20261128T214128Z_dev_fuel_trailing_edge_d42f09`). The daily side oracle offered €2,864.53/day of live headroom with advance knowledge of settlement (`20261128T214202Z_dev_fuel_side_oracle_b89fa9`).
- **Early live:** The correction gained €376.57/day vs v2 (t 1.03, NOISE, `20261128T214430Z_dev_fuel_trailing_edge_cc1a71`), compared with −€477.88/day for the unconditional anchor.
- **Later live:** The correction gained €2,290.27/day vs v2 (t 2.18 vs 1.68, PASS, `20261128T214244Z_dev_fuel_trailing_edge_58c168`), compared with +€2,626.34/day for the unconditional anchor.
- **Pooled live:** The correction gained €1,257.21/day vs v2 (t 2.16 vs 1.66, PASS, `20261128T214321Z_dev_fuel_trailing_edge_fd8505`). Removing its five strongest days leaves +€676.01/day. Its gain vs the unconditional anchor was only €306.60/day (t 0.74, NOISE), and its pooled downside CVaR worsened.
- **Full history:** Walk-forward dev from 2023-07-01 through 2024-12-30 over 549 complete UTC days, with the first half of 2023 as initial training and a one-order 20 MW cap. The scorer re-clears archived auction curves and includes modelled settlement impact. V2 scored €4,720.90/day (`20261128T214046Z_dev_market_v2_91c363`). The unconditional fuel anchor scored €4,524.05/day, or −€196.85/day (t −1.04, NOISE, `20261128T214203Z_dev_fuel_bid_v2_e6dfa3`). The correction scored €4,652.48/day, or −€68.42/day (t −0.65, NOISE, `20261128T214214Z_dev_fuel_trailing_edge_1cda58`). The correction gained €128.43/day relative to the unconditional anchor (t 1.02, NOISE). All full-history runs passed causality.
- **Decision:** Hold as a live research candidate. The rule improved on the plain v2 live replay but showed no reliable advantage over the unconditional fuel rule and neither cleared the archive gate. Keep the order writer on its existing settings. Reproduce using `sf_harness.strategies.fuel_trailing_edge:FuelTrailingEdge` with `{"trailing_edge":true}`, the prior pinned live panels, and `fuel_market_archive_full`.

### HYPOTHESIS calendar-seven-day · Eval
- **Expected:** The seven UTC days have distinct spread profiles within six-hour blocks. A final-spread ridge with within-weekday and within-weekend contrasts could recover one dev MDE of replay PnL.
- **Protocol:** Compare a solar-enabled v2rs replay with the calendar flag off and on. Hold the day-ahead anchor, drift state, one-order 20 MW limits and scoring fixed. Fit the added features to archive rows before each gate. Score 2024 and the settled 2025 live panel separately.

### HYPOTHESIS calendar-country-holidays · Data
- **Expected:** If market prices reflect a particular national calendar, scheduled public holidays should show consistent signed effects on clearing prices or spreads after controlling for weekday and year-month in both panels. An association confined to one panel is insufficient.
- **Protocol:** Join every available country/territory public calendar on the UTC delivery date. Report all effects and sample sizes, group identical date patterns, and adjust for multiple comparisons. Keep this retrospective screen separate from feature selection.

### HYPOTHESIS calendar-world-holiday-load · Eval
- **Expected:** Aggregate public-holiday prevalence across countries could explain a spread component beyond the existing weekend flag and outlook inputs. A one-MDE PnL gain is the practical criterion.
- **Protocol:** Test an unweighted public-holiday prevalence feature, with a separate coefficient per six-hour UTC block in the same final-spread ridge. Freeze the country set before evaluation and ablate against the same v2rs replay.

### [21:45] HOLD wind-headroom-level-vs-shape (`20261128T214130Z_dev_v2rb_solar_geometry_eed179` and `20261128T214142Z_dev_v2rb_solar_geometry_336b1d`)
- **Got:** The perfect daily wind level added €3,563.08/day (t 5.42) and perfect hourly deviations around the mean added €3,644.54/day (t 8.02) against the same solar-enabled archive control at 20 MW. These are separate counterfactuals, and their PnL deltas cannot be added because trades and fills change.
- **Why / next:** The theory that most headroom comes from shape alone is unsupported. Prioritizing one mechanism needs a gate-known predictor capable of reproducing that component.

### [21:45] KILL v2rs-wind-front-revisions (`20261128T214022Z_dev_v2rs_wind_revision_e62977` and `20261128T214415Z_dev_v2rs_wind_revision_0842aa`)
- **Forecast:** Archive hourly MAE worsened by 3.27 MW. The feed-enriched March–April forecast improved by 0.91 MW (t 0.11). Both dev gates failed with NOISE.
- **Trading:** Archive −€213.64/day and feed-matched live replay −€178.51/day (t −0.65 vs 1.68). Both dev gates failed with NOISE. With incomplete wind runs the flag returned the exact original orders. All gated candidate runs passed causality.
- **As-of:** The independent audit checked the nominal 17/9/1-hour lead cadence and quarter-hour pooling. Capture required genuine, distinct wind cells for every provider and lead, compared the latest runs with opening briefs, clamped forecasts and outage notice revisions at the historical gate, and preserved existing v2 feed-derived features in both books. Neighbors stay within the same gate-known delivery day.

### [21:45] KILL v2rs-wind-gate-state (`20261128T214415Z_dev_v2rs_wind_gate_state_76f463`)
- **Forecast:** The regime-conditioned morning state reduced archive hourly MAE by 18.84 MW (PASS with LIKELY WINNER'S CURSE) and increased live MAE by 6.54 MW (NOISE). It lost €401.94/day (t −1.07 vs 1.68) on the matched trading replay, NOISE and gate FAIL. Flag off was IDENTICAL. Mutation of labels after noon did not change features that should already be visible.
- **Why / next:** The forecast gain from the settled-wind calibration did not transfer from archive to the later live sample. Preserve the current live forecast.
- **Replay inputs:** `data/market_index/wind-revision-r0-through-2025-04-23.json` (SHA-256 `552b2dfe8eef079230de11d3ed94fa8c2423adba0f3f0b71effeb49df4db4589`) and `wind-revision-truth-through-2025-04-23.json` (SHA-256 `e71b8f55a94a826cf4a07e34dfd8e2abff48c940e95c5658bdfd47f16ae70159`). These reproduce the previously examined 52 settled March–April dates with proper feed coverage. February dates after the 16th also have feeds and warm the trading replay. Score direct wind and trading from March 3.

### HYPOTHESIS v2rs-solar-geometry-live-pool · Eval
- **Expected:** Replacing the original solar component with the geometry model improves live shadow PnL, with a practical target of one dev MDE. The mechanism acts during daylight through the forecast spread and resulting orders.
- **Protocol:** Score complete settled live rounds from the pinned `data/market_index/calendar-live-2025-05-14.json` (SHA-256 `5d7732ea9b2a39238dc650c4fa1c5c558bbba2d9c062e7ff08b4086430d8110e`). Use `V2RBGeometry` with only `solar_geometry` toggled. Keep the original model fit, drift, DA bias, and gate constraints common. The recorded one-order cap makes the v2rs ladder identical to v2rb. The earlier perfect-daylight-solar oracle supplies the headroom check.

### HYPOTHESIS v2rs-wind-daily-shape · Explore
- **Expected:** Four full gate-time provider trajectories predict some of the native wind forecast's smooth intra-day error. The correction leaves daily mean wind unchanged. Expect one dev MDE of trading improvement if the provider curves capture misplaced ramps.
- **Protocol:** Freeze the first six nonconstant DCT modes and one regularized cross-mode fit before scoring. Train on complete archive days using native predictions from expanding calendar-month blocks. First score an oracle restricted to the same modes. Then measure hourly wind MAE and one-order 20 MW PnL on the 2024 archive and the previously examined March–April 2025 matched-feed dev replay. No optional forecast-run fields enter the new model.

### KILL v2rs-solar-geometry-live-pool (`20261128T214955Z_dev_v2rb_solar_geometry_70f249`)
- **Got:** Across 134 complete live days (2025-01-01 through 2025-05-14), geometry earned €612,700.95 (€4,572.40/day) vs €619,478.04 (€4,622.97/day) for the original solar forecast (`20261128T214940Z_dev_v2rb_solar_geometry_b3e018`). Paired Δ −€6,777.08 total and −€50.58/day. The dev gate failed with NOISE, t −0.16 vs 1.66, MDE €763.60/day. Both passed causality and matched data fingerprints.
- **Why:** The first half gained €236.69/day and the second lost €337.84/day. The geometry book gained on weekends and lost on weekdays in both quarters. The scope is the pooled brief-only replay under one-order 20 MW limits and observed-market shadow fills.

### HYPOTHESIS v2rs-wind-uncertainty-sizing · Explore
- **Expected:** Wind forecast uncertainty explains some order losses even when the forecast misses the error's sign. At the same offered MW, putting less volume on the most uncertain products could improve trading by one dev MDE.
- **Protocol:** Keep order sides and limits fixed. Allocate half of each day's original offered MW in ascending order of predicted absolute wind error and compare with uniformly halving each product. Use a perfect absolute-error oracle on archive first. If it shows headroom, fit absolute errors from walk-forward native predictions with the four gate-time provider curves' hourly disagreement, level and ramps, then replay both periods. Compare with the original book as well to measure the cost of reducing exposure.

### HYPOTHESIS v2rs-solar-day-context · Eval
- **Expected:** Neighboring hours and the daily provider envelope help identify persistent cloud cover and provider biases, improving solar MAE by at least one live dev MDE and translating into a daylight PnL gain.
- **Protocol:** Add daily attenuation and provider disagreement, plus centered three-hour local attenuation and disagreement, to the existing physical solar ridge. All inputs are in each gate's delivery-day outlook. Fit to the pre-gate archive with the existing ridge penalty. Gate direct MAE on the complete early-live truth and PnL on the pooled live briefs against unchanged geometry. Use the existing perfect-daylight-solar run for headroom.

### KILL v2rs-wind-daily-shape (`20261128T215137Z_dev_v2rs_wind_shape_a6fc61`, `20261128T215137Z_dev_v2rs_wind_shape_1b9568`)
- **Oracle:** Perfect knowledge of the six smooth modes added €2,613.35/day on archive (t 6.26, `20261128T215110Z_dev_v2rb_solar_geometry_5cf048`), about 72% of the previously measured full hourly-shape oracle gain on the same baseline. The six modes have trading headroom.
- **Forecast:** Hourly MAE worsened by 5.35 MW in full-year 2024 (WORSE, `20261128T215036Z_dev_wind_shape_forecast_319108`) and 1.43 MW in the matched March–April 2025 replay (NOISE, `20261128T215036Z_dev_wind_shape_forecast_58490b`). Both preserved mean bias. The largest archive accuracy losses were at UTC hours 21–23.
- **Trading:** Archive lost €314.12/day (WORSE, t −2.36 vs 1.65). The 52 later live dates gained €74.64/day in shadow (NOISE, t 0.47 vs 1.68). Removing the five best days turned the shadow result into a €217.17/day loss. All candidate runs passed causality and the flag-off later replay was IDENTICAL (`20261128T215036Z_dev_v2rs_wind_shape_8dcd6c`).
- **Decision:** End this fixed cross-mode ridge. Smooth errors matter with perfect information, but this mapping from available forecasts worsens archive errors and does not transfer reliably.

### HYPOTHESIS v2rs-wind-daily-level-analogs · Explore
- **Expected:** Similar daily wind regimes share a bias in the native daily mean. Matching on capacity factor, intra-day range and provider disagreement can reduce daily level error without learning the timing of individual hours.
- **Protocol:** Keep UTC daily shape fixed in the spread calculation. Use only complete, already-settled archive days with month-block out-of-sample residuals. Match on the four providers' daily consensus capacity factor, consensus range and disagreement in daily means. Freeze 30 nearest days with shrinkage equivalent to 30 zero-error days before scoring the same direct wind and trading panels. Reuse the perfect daily-level oracle for headroom.

### KILL v2rs-solar-day-context (`20261128T215258Z_dev_v2rs_solar_day_context_aab4e3`)
- **Got:** Pooled live shadow PnL moved by −€0.42/day (−€56.72 total) against geometry. The dev gate failed with NOISE (t −0.00 vs 1.66). The early live daylight MAE fell from 1,004.62 to 994.78 MW, a 9.85 MW gain (t 1.20 vs 1.67, NOISE, `20261128T215252Z_dev_solar_day_context_forecast_b1454a`). Both passed causality. The trading flag-off comparison was IDENTICAL.
- **Why / next:** The daily and neighboring-hour features improved forecast error slightly at this ridge penalty without a corresponding PnL gain. Test whether the translation of solar imbalance into spread is the limiting step.

### HYPOTHESIS v2rs-solar-tightness · Eval
- **Expected:** A geometry-predicted solar imbalance has a larger price effect under tight thermal headroom. Letting the solar price slope vary with headroom should improve live shadow PnL by one dev MDE, primarily in daylight hours with low thermal headroom.
- **Protocol:** Use v1's gate-known thermal-margin tightness, and estimate a partial solar slope with a tightness interaction for every realised imbalance channel on pre-gate archive rows. Apply only the incremental solar slope to the geometry-predicted imbalance, holding the other channels, fitted geometry, and execution fixed. Gate on the same 134 settled live rounds. Use the existing perfect-daylight-solar headroom result.

### KILL v2rs-wind-uncertainty-sizing (`20261128T215226Z_dev_v2rs_solar_f97a36`, `20261128T215308Z_dev_v2rs_solar_037a5a`)
- **Oracle:** Allocating half the book to the lowest absolute wind-error hours lost €553.86/day in archive (t −1.70, BAN) and gained €827.09/day in the March–April shadow replay (t 2.08, PASS) against the equal-offered-volume uniform haircut. The corresponding controls were `20261128T215128Z_dev_v2rs_wind_uniform_budget_125b6b` and `20261128T215249Z_dev_v2rs_wind_uniform_budget_e772dd`.
- **Decision:** The perfect ranking reversed sign across panels and the live oracle earned €3,088.03/day versus €4,521.88/day for the full original book on the same panel. End this half-budget allocation rule before fitting an uncertainty estimator. Absolute wind error measures the size of the miss and does not distinguish whether the miss helped the particular order side.
- **Reproduce:** Run the waterfall with `UniformWindRiskBudget` and the `PerfectWindRiskBudget` aspect in `sf_harness.strategies.wind_uncertainty`. For live, join the pinned settled wind labels by UTC hour as oracle outcomes only. Retain the warm-up briefs and filter scores to March 3–April 23.

### KILL v2rs-solar-tightness (`20261128T215341Z_dev_v2rs_solar_tightness_844975`)
- **Got:** Pooled live shadow PnL moved by +€0.40/day (+€53.87 total). Gate FAIL, t 0.57 vs 1.66, NOISE. The trimmed delta was zero. Both runs passed causality and flag off was IDENTICAL.
- **Why / next:** The headroom interaction barely changed the replay book. Stop adjusting the archive-only price translation. Test whether the early live generation bias transfers into later rounds.

### HYPOTHESIS v2rs-solar-live-scale · Explore
- **Expected:** The positive geometry forecast bias measured on early live days persists. A one-parameter live calibration of generation scale can improve PnL by one dev MDE in later daylight hours by correcting a systematic error in forecast level.
- **Protocol:** Fit one least-squares multiplier through the origin to geometry's forecast capacity factors on settled Jan 1–Mar 1 live generation. Freeze it before the Mar 3 delivery day's gate, apply it only from Mar 3 onward and keep the early orders identical. Score all 134 days on the same live market panel. The preexisting perfect-daylight-solar result supplies oracle headroom. A missing calibration panel leaves the original geometry unchanged.

### Validation v2rs-wind-daily-level-analogs · Later untouched dates
- Freeze the candidate after the Mar 3–Apr 23 replay and compare it with flag off on Apr 24–May 14. Join the prior gate feeds only through Apr 23 to preserve warm-up state. Both books use opening briefs without optional feeds during the newly scored dates. Verify the snapshots agree on the overlap before combining.

### KILL v2rs-solar-live-scale (`20261128T215446Z_dev_v2rs_solar_live_scale_4d352b`)
- **Got:** The frozen scale lost €120,482.10 in pooled live shadow PnL (−€899.12/day). Gate FAIL and NOISE (t −1.50 vs 1.66). Both runs passed causality and flag off was IDENTICAL.
- **Why:** Losses concentrated on weekdays, especially in Q2, while Q2 weekends gained. A winter fit applied uniformly to later delivery days did not improve trading. The calibration uses the first 60 dates of the prior pinned `solar-live-2025-03-02.json` release file and the matching early briefs from the pooled snapshot. The source contains no March 3 onward solar truth for a forward MW-error comparison.

### Validation v2rs-wind-daily-level-analogs · Pooled live and full archive
- Keep the recipe fixed. Pool the March 3–May 14 shadow scores against flag off and expand archive trading to the full available walk-forward one-order 20 MW panel. Use these dev runs to check whether the separate live gains survive pooling and whether the original archive window missed a benefit elsewhere.

### KILL calendar-seven-day · v2rs final spread ridge
- **Archive:** 365 days from 2024-01-01 through 2024-12-30. The flag lost €177.89/day, t −1.22 vs 1.65, boot p5 −€435.08/day, MDE €363.47/day, NOISE and gate FAIL. Baseline `20261128T214921Z_dev_v2rs_calendar_56d196`, variant `20261128T214950Z_dev_v2rs_calendar_524b0a`.
- **Live:** 134 days from 2025-01-01 through 2025-05-14. The flag added €30.55/day, t 0.21 vs 1.66, boot p5 −€207.31/day, MDE €354.97/day, NOISE and gate FAIL. Dropping its best five days changed the delta to −€203.94/day. Baseline `20261128T214721Z_dev_v2rs_solar_5b26da`, variant `20261128T214814Z_dev_v2rs_calendar_35ab92`.
- **Why:** The archive lost in the second half and in six weekday buckets. Saturday lost the most per day. The live delta was small and concentrated in a handful of days. The result applies to a six-hour-block calendar overlay in the solar-enabled one-order v2rs spread ridge. The flag-off archive run `20261128T214835Z_dev_v2rs_calendar_85b65c` and live run `20261128T214733Z_dev_v2rs_calendar_703792` were IDENTICAL.

### KILL calendar-country-holidays · Country selection from retrospective associations
- **Got:** Across 250 canonical calendars, 246 had usable date variation in each panel. There were 235 eligible unique calendars in the archive and 68 live. Comparing day-ahead price and settlement spread with weekday and year-month controls, zero archive associations passed Bonferroni adjustment. The live screen flagged Taiwan's spread (−€51.66/MWh, partial r −0.333, nine dates) and The Gambia's day-ahead price (−€11.47/MWh, partial r −0.159, eight dates). The corresponding archive estimates were −€14.63/MWh and −€3.80/MWh, with adjusted p-values of 1.00. Shared holiday dates and short live coverage limit geographic interpretation.
- **Evidence:** Archive `20261128T214837Z_dev_v2rs_solar_e7335c` and live `20261128T214837Z_dev_v2rs_solar_f22468`. Daily and hourly weekday profiles and all code-level estimates are in [research/calendar](research/calendar/README.md). Simulated delivery dates use UTC. The calendar release is retrospective and has no historical publication timestamps.

### KILL calendar-world-holiday-load · v2rs final spread ridge
- **Archive:** The global prevalence feature lost €59.77/day, t −1.05 vs 1.65, boot p5 −€120.51/day, MDE €141.25/day, NOISE and gate FAIL. Baseline `20261128T214921Z_dev_v2rs_calendar_56d196`, variant `20261128T215200Z_dev_v2rs_calendar_ea8d7d`.
- **Live:** It lost €19.17/day, t −0.27 vs 1.66, boot p5 −€95.09/day, MDE €176.04/day, NOISE and gate FAIL. Baseline `20261128T214721Z_dev_v2rs_solar_5b26da`, variant `20261128T214823Z_dev_v2rs_calendar_4b9164`.
- **Why:** The archive lost in both halves and the live effect changed sign. The tested exposure is an equal-weight public-holiday share across 250 calendars. First runs for both flags passed the harness causality perturbations on both panels. Calendar publication timestamps were unavailable. See [reproduction steps](research/calendar/README.md).

### Validation calendar-combined · Both flags
- **Archive:** Both flags together lost €211.11/day, t −1.39 vs 1.65, boot p5 −€442.71/day, NOISE and gate FAIL. Run `20261128T215402Z_dev_v2rs_calendar_3a189a`.
- **Live:** Both flags together lost €8.59/day, t −0.06 vs 1.66, boot p5 −€256.46/day, NOISE and gate FAIL. Run `20261128T214753Z_dev_v2rs_calendar_0ac474`.

### Validation v2rs-wind-daily-level-analogs · Unconditional calibration control
- Compare the frozen analog rule with a constant daily correction estimated from the mean of all eligible past daily residuals. Apply the same half-shrinkage and unchanged v2rs execution on the same 73-date pooled live panel. This tests whether matching a forecast regime adds trading value beyond a systematic level shift.

### Validation v2rs-wind-daily-level-analogs · All settled live dates
- Score the same frozen rule and matched-feed control on the entire Jan 1–May 14 live snapshot, including the early dates used only to warm the other replays. This checks sensitivity to the March starting date.

### Validation v2rs-wind-daily-level-analogs · Live replay results
- The four wind result bullets in the preceding concurrent solar section belong to this wind experiment.
- **Separate later windows:** March 3–April 23 gained €540.01/day (PASS, t 1.78 with LIKELY WINNER'S CURSE, `20261128T215351Z_dev_v2rs_wind_daily_level_9183f6`). April 24–May 14 gained €2,008.38/day (PASS, t 2.07, `20261128T215557Z_dev_v2rs_wind_daily_level_5ae090`). The later gain fell to €180.14/day after removing its five best days.
- **Combined March–May:** 73 days, +€962.41/day (+€70,256.29 total), PASS, t 2.65 vs 1.67. Both halves gained. Dropping the five best days leaves +€215.68/day. Control `20261128T215706Z_dev_v2rs_wind_daily_level_5fbd1b`, candidate `20261128T215714Z_dev_v2rs_wind_daily_level_701d34`.
- **All live:** 134 days, +€577.31/day (+€77,359.09 total), PASS, t 1.95 vs 1.66 with LIKELY WINNER'S CURSE. Dropping the five best days leaves +€79.06/day. Control `20261128T215938Z_dev_v2rs_wind_daily_level_c36483`, candidate `20261128T215954Z_dev_v2rs_wind_daily_level_9a2d75`. Both passed causality.
- **Unconditional control:** +€438.22/day against the original book, PASS, t 2.87 (`20261128T215825Z_dev_v2rs_wind_daily_mean_452553`). The analog incremental gain of €524.19/day fell to −€40.22/day after its best five dates were removed. The result provides weak evidence that matching similar days, specifically, drove the gain. Flag off was IDENTICAL (`20261128T215832Z_dev_v2rs_wind_daily_mean_32f4c4`).

### HOLD v2rs-wind-daily-level-analogs (`20261128T215940Z_dev_v2rs_wind_daily_level_f056d7`, `20261128T215954Z_dev_v2rs_wind_daily_level_9a2d75`)
- **Forecast:** The analog rule increased daily-mean MAE by 7.46 MW in 2024 and 26.81 MW on March–April live wind truth, both NOISE (`20261128T215530Z_dev_wind_daily_level_forecast_de8496`, `20261128T215441Z_dev_wind_daily_level_forecast_0bce25`). Hourly MAE increased 13.12 MW on archive (WORSE) and 13.09 MW on live (NOISE, `20261128T215351Z_dev_wind_daily_level_forecast_7a5083`, `20261128T215351Z_dev_wind_daily_level_forecast_91e8f6`).
- **Historical trading:** April–September 2024 +€35.08/day (NOISE, `20261128T215351Z_dev_v2rs_wind_daily_level_b85b0b`). The full 549-day walk-forward archive from July 2023 through December 2024 lost €136.51/day (FAIL, t −1.00 vs 1.65, NOISE). Control `20261128T215706Z_dev_v2rs_wind_daily_level_5f380d`. Both full archive evaluations passed causality.
- **Decision:** Retain for research as a live spread calibration candidate only. Cross-panel accuracy worsened and archival PnL failed. The live gain survives pooling, but the extra gain over constant daily bias depends on a few dates. Original live replay flag-off was IDENTICAL (`20261128T215351Z_dev_v2rs_wind_daily_level_64c880`).
- **Reproduce:** Use `sf_harness.strategies.wind_shape:V2RSWindDailyLevel` with `{"wind_daily_level":true}`, or `WindDailyLevelForecast` for direct wind scoring. For the extended live replay use `calendar-live-2025-05-14.json` with `gate_features` from `wind-revision-r0-through-2025-04-23.json` joined by UTC product. Keep all 134 days in the replay and slice daily scores for later-window comparisons. The merged snapshots `wind-level-r0-through-2025-05-14.json` and `wind-level-r0-pooled-through-2025-05-14.json` have SHA-256 digests `fcb1fbad1bd3ba8a747a528a7ad95b5b17153683a6761ec5f595449042257684` and `cd5611484843708b9032b98ccb3931f56c463f9a592fc19f72be2327128cb802`, respectively. Wind truth was available through April 23 for direct scoring.

### HYPOTHESIS v2rs-live-solar-headroom · Explore
- **Expected:** On live rounds, perfect solar generation contributes at least one dev MDE over geometry. Separate perfect daily MWh from perfect hourly allocation to identify which part is worth predicting. Both signals act during the delivery-day solar window.
- **Protocol:** Run dev-only aspect oracles on the observed-price 20 MW shadow replay. Replace the current geometry forecast's error with its full value, the daily energy error allocated in proportion to the geometry forecast, or the residual hourly shape. The level and shape vectors sum to the full error; their PnL effects are separate counterfactuals. Freeze the archive-derived EUR/GW coefficient, the remaining forecast, and order rules. Use the Jan 1–Mar 2 settled live solar file first and extend only if later settled generation can be reconciled to matching live prices.

### KEEP v2rs-live-solar-headroom (dev-only oracle diagnosis)
- **Early live:** January 1–March 2, geometry €6,326.92/day; exact solar +€1,611.74/day (t 2.55, `20261128T215758Z_dev_perfect_live_solar_a7b6c1`), daily energy +€958.70/day (t 1.45, `20261128T215759Z_dev_perfect_live_solar_level_3f500e`), hourly shape +€792.86/day (t 2.88, `20261128T215800Z_dev_perfect_live_solar_shape_364db3`). Control `20261128T215751Z_dev_v2rs_solar_216bf7`.
- **Pooled live:** January 1–May 14, geometry €4,572.40/day; exact solar +€4,201.80/day (t 4.29, `20261128T215916Z_dev_perfect_live_solar_7bd4fa`), daily energy +€3,330.24/day (t 3.50, `20261128T215919Z_dev_perfect_live_solar_level_885204`), hourly shape +€1,463.06/day (t 4.18, `20261128T215921Z_dev_perfect_live_solar_shape_3c2932`). Control `20261128T215906Z_dev_v2rs_solar_15b17d`. These are research diagnostics that deliberately read settled generation.
- **Inputs:** The later `/api/game/data` releases match the pinned opening-brief panel on UTC product bounds, complete settled status, source round, observed DA and settlement prices. March 2 also matches the existing settled solar file. Use `SF_SOLAR_LIVE_FUNDAMENTALS=data/market_index/solar-live-2025-05-14.json` (SHA-256 `994b68351caa6b165ae41af36ac2e64a3c5c900ac425c18ce197ca464ae5d9ae`) with the same pooled briefs.

### HYPOTHESIS v2rs-solar-provider-shape · Explore
- **Expected:** Provider profiles contain within-day timing information beyond the geometry forecast. A convex mixture of profiles at the same daily MWh should reduce daylight forecast error and improve PnL by one dev MDE without changing daily energy.
- **Protocol:** Normalize provider profiles to current geometry daily energy. Learn a bounded mix from prior archive days using month-block forward geometry predictions and actual profiles normalized to the same energy. Freeze the recipe and check direct daylight MAE and the 20 MW live shadow gate. The live shape-only oracle supplies headroom.

### KILL v2rs-solar-provider-shape (`20261128T215958Z_dev_v2rs_solar_provider_shape_6a5f8c`)
- **Got:** Daylight MAE improved by 9.02 MW, from 1,370.93 to 1,361.91 MW (PASS, t 2.57 vs 1.66, `20261128T215958Z_dev_solar_provider_shape_forecast_00cc47`). Most of the gain came at 05:00–07:00 UTC and in spring. Trading lost €32.33/day (NOISE, t −0.25 vs 1.66). Causality passed and flag-off trading was IDENTICAL.
- **Why:** The profile mixture reallocates MWh and leaves daily totals unchanged. Its small physical forecast gain did not translate into a trading gain at the original price slope and bid rules.

### HYPOTHESIS v2rs-solar-adaptive-energy · Explore
- **Expected:** The recent settled daily MWh predict a multiplicative error in geometry that changes over the season. Updating on complete past live days can recover at least one dev MDE of PnL from the large daily-energy oracle headroom.
- **Protocol:** Refit one daily-energy scale at each gate using the prior 14 days of completed releases, shrinking in proportion to sample size toward scale one with a 14-day prior. Use raw geometry forecasts at their original gates. Carry the update through the existing solar price slope and preserve profile except at capacity bounds. Freeze the recipe before testing full-panel daylight MAE and paired shadow PnL. Compare the established early forecast bias with the extended panel and audit future solar labels explicitly.
- **Observed:** March 3–April 23 gained €540.01/day (PASS, t 1.78 with LIKELY WINNER'S CURSE, `20261128T215351Z_dev_v2rs_wind_daily_level_9183f6`), and April 24–May 14 gained €2,008.38/day (PASS, t 2.07, `20261128T215557Z_dev_v2rs_wind_daily_level_5ae090`). The later gain fell to €180.14/day after removing its five best days.
- **Combined March–May:** 73 days, +€962.41/day (+€70,256.29 total), PASS, t 2.65 vs 1.67. Both halves gained. Dropping the five best days leaves +€215.68/day. Control `20261128T215706Z_dev_v2rs_wind_daily_level_5fbd1b`, candidate `20261128T215714Z_dev_v2rs_wind_daily_level_701d34`.
- **All live:** 134 days, +€577.31/day (+€77,359.09 total), PASS, t 1.95 vs 1.66 with LIKELY WINNER'S CURSE. Dropping the five best days leaves +€79.06/day. Control `20261128T215938Z_dev_v2rs_wind_daily_level_c36483`, candidate `20261128T215954Z_dev_v2rs_wind_daily_level_9a2d75`. Both passed causality.
- **Unconditional control:** +€438.22/day against the original book, PASS, t 2.87 (`20261128T215825Z_dev_v2rs_wind_daily_mean_452553`). The analog incremental gain of €524.19/day fell to −€40.22/day after its best five dates were removed. The result provides weak evidence that matching similar days, specifically, drove the gain. Flag off was IDENTICAL (`20261128T215832Z_dev_v2rs_wind_daily_mean_32f4c4`).

### Validation v2rs-solar-adaptive-energy · Fresh live rounds
- Freeze the existing candidate (strategy blob `a8f925bf607dc82b2cd79ce9c64ccc9e74a381f9`). Warm both replays on all prior pinned briefs, prices and solar labels. Score only complete settled dates after May 14, through the May 31 cutoff confirmed by the organizer. Keep the fixed 14-day calibration and published one-order constraints.

### KILL v2rs-solar-adaptive-energy (`20261128T220029Z_dev_v2rs_solar_adaptive_energy_317fb9`, `20261128T220308Z_dev_v2rs_solar_adaptive_energy_202893`)
- **Bias drift:** Geometry averaged +377.13 MW of daylight bias in January 1–March 2 (`20261128T215241Z_dev_solar_forecast_dd7249`) and −679.12 MW in March 3–May 14 (`20261128T220036Z_dev_solar_forecast_3fae2e`). The sign change explains why a single winter calibration is a poor fit for both periods.
- **Development:** The rolling correction added €514.58/day, gate PASS, t 1.79 vs 1.66, with LIKELY WINNER'S CURSE after trial adjustment. Five days accounted for 93% of net gain (remaining +€37.36/day). It cut daylight MAE by 27.12 MW (NOISE, `20261128T220029Z_dev_solar_adaptive_energy_forecast_307c0a`).
- **Fresh:** May 15–31 lost €997.94/day and €16,964.96 in total (gate FAIL, NOISE, t −0.78 vs 1.75). Control `20261128T220251Z_dev_v2rs_solar_adaptive_energy_9bb5d1`. Both passed causality, development flag off was IDENTICAL, and mutating later solar labels did not affect earlier scale estimates.
- **Reproduce fresh:** Use `solar-fresh-market-2025-05-31.json` (SHA-256 `4e5272c8c5a868519dff73806aedd7127a271bcad890b1e260fcc37c75f4923f`) and `solar-live-2025-05-31.json` (SHA-256 `679e70bc24844932f0d553c3312cb7222df6ec974e485d0ba74fd28a0ef4d7ff`). Replay through May 31 with the ordinary market adapter. In scoring, subset the test rows and predicted books to May 15 onward before applying the market scorer. Warm-up releases remain visible to the fit at the original gates.

### HYPOTHESIS v2rs-live-solar-headroom-fresh · Explore
- **Expected:** Exact daily energy still has positive PnL headroom on May 15–31 despite the rolling calibration's loss. The fresh outcome separates a failed predictor from a change in whether daily energy helps the existing order rules.
- **Protocol:** Replay the frozen full-solar and daily-energy oracles on the same 17 scored days and warm-up as the rolling candidate. Use the same baseline and observe settled solar only in the explicitly marked oracle strategies.

### KEEP v2rs-live-solar-headroom-fresh (dev-only oracle diagnosis)
- **Got:** In the same May 15–31 replay where rolling calibration failed, exact solar added €8,683.37/day (PASS, t 3.59, `20261128T220336Z_dev_perfect_live_solar_30e92f`). Exact daily energy alone added €8,270.69/day (PASS, t 3.22, `20261128T220336Z_dev_perfect_live_solar_level_006a3b`). Both used the same €5,681.30/day geometry control.
- **Why:** Daily energy still mattered in those later rounds. The rolling estimate failed to capture that headroom. These shadow results use settled fundamentals deliberately and represent separate counterfactuals.

### HYPOTHESIS v2rs-solar-weather-energy · Explore
- **Expected:** Provider consensus, disagreement and attenuation relative to the daily solar envelope explain part of the geometry model's daily MWh error. A daily model can use those signals without relearning hourly shape. Aim for one dev MDE in daily generation error and PnL.
- **Protocol:** Train on complete settled archive dates using month-block forward predictions from the geometry model. Fit daily residual as a fraction of clear-sky potential, with provider-by-attenuation and daylight-season interactions. Select ridge penalty from 0.3, 3, 30 and 300 via expanding archive-only folds, then evaluate the frozen rule on live dates through May 31. Use the earlier live daily-energy oracle as the headroom check.

### KILL v2rs-solar-weather-energy (`20261128T220739Z_dev_v2rs_solar_weather_energy_844087`)
- **Got:** On 151 live dates, the archive-tuned rule increased daily-energy MAE from 17,492.10 to 17,558.51 MWh (NOISE, `20261128T220739Z_dev_solar_weather_energy_forecast_d6f2ab`). Trading gained €233.32/day (t 0.89 vs 1.66, NOISE, gate FAIL). Both passed causality.
- **Why / next:** The fixed archive mapping increased the pooled negative energy bias. Evaluate a live calibration conditioned on regime with adaptation speed selected without using live scores.

### Validation v2rs-solar-weather-energy and v2rs-solar-conditional-live-energy · June rounds
- Freeze both recipes and replay with January–May warm-up. Score June 1–6, the complete rounds available when the organizer endpoint was checked. Use the same recorded one-order 20 MW constraints. Treat six days as a transfer check.

### HYPOTHESIS v2rs-solar-conditional-live-energy · Explore
- **Expected:** Daily energy errors vary with clearness, provider disagreement and daylight potential. Fitting a shrunken correction on earlier live days in these regimes should improve daily MWh error and trading by one dev MDE. It can update when bias changes sign.
- **Protocol:** Standardize the three regime variables on the archive. Select the exponential half-life from 7, 21 and 63 days by forward archive residual MAE, with a fixed 30-day zero-correction ridge prior. Freeze the selected recipe and regress only on complete prior live days at each gate. Score daily MWh and shadow PnL through May 31 using the live daily-energy oracle as headroom.

### HYPOTHESIS v2rs-solar-conditional-vs-rolling · Eval
- **Expected:** Conditioning explains part of the June gain beyond an unconditional rolling scale. Freeze both previously measured recipes and compare them on the same six June dates. Also score the conditional forecast's daily MWh on June only.

### HOLD v2rs-solar-conditional-live-energy (`20261128T220859Z_dev_v2rs_solar_conditional_energy_b4e6a1`, `20261128T220931Z_dev_v2rs_solar_conditional_energy_34a029`)
- **Tuning:** Archive-only forward validation selected the 63-day half-life. The live forecast uses only prior completed days. Harness causality passed, external truth mutation after two test gates left earlier forecasts identical, and flag off was IDENTICAL (`20261128T220859Z_dev_v2rs_solar_conditional_energy_950161`).
- **January–May:** On 151 dates, trading gained €630.93/day vs geometry (FAIL, t 0.86 vs 1.66, NOISE). Removing five best days changed it to −€293.24/day. The second half gained and the first lost. Daily MWh MAE fell from 17,492.10 to 17,129.01 (NOISE, `20261128T220859Z_dev_solar_conditional_energy_forecast_91bd17`).
- **June 1–6:** The frozen conditional method gained €7,099.32/day over geometry (PASS, t 3.63 vs 2.02), and daily MWh MAE fell from 38,377.27 to 21,114.43 (PASS, `20261128T221039Z_dev_solar_conditional_energy_forecast_816d24`). Five dates gained and June 4 and 6 carried most of the upside. The archive-fit model lost €484.48/day on the same dates (FAIL, `20261128T220931Z_dev_v2rs_solar_weather_energy_c858af`). Hold the conditional rule for longer independent confirmation.
- **Reproduce:** Run `python -m research.scripts.solar_energy_eval` for `solar_daily_energy_live` or `market_live_solar_june`. For June set `SF_SOLAR_SCORE_FROM=2025-06-01` and replay the full warm-up with `SF_SWARM_LIVE=data/market_index/solar-fresh-market-2025-06-06.json` (SHA-256 `f219de81c017d69646ad8d44de81dba6a77df145b46a35b3202c2d11ab005373`) and `SF_SOLAR_LIVE_FUNDAMENTALS=data/market_index/solar-live-2025-06-06.json` (SHA-256 `2acd38789404bda6a661b2a5eb834111de0ca8db726dfb642461fb8eaac9358f`). The endpoint matched the May 31 overlap in prices, settled solar and source round.

### HOLD v2rs-solar-conditional-vs-rolling (`20261128T221058Z_dev_v2rs_solar_conditional_energy_fd8d03`)
- **Got:** The original unconditional rolling scale added €344.29/day in January–May (FAIL, `20261128T221059Z_dev_v2rs_solar_adaptive_energy_55401b`) and €5,498.97/day in the six June dates (PASS, `20261128T221021Z_dev_v2rs_solar_adaptive_energy_47926b`). The conditional recipe improved on it by €1,600.35/day in June, gate PASS, t 2.48 vs 2.02.
- **Why:** Both online recipes helped in a six-day stretch of underforecast generation. The incremental June gain from the conditional method merits a longer frozen replay before promotion.

### HYPOTHESIS v2rs-solar-provider-range · Explore
- **Expected:** Selecting an energy total inside the four opening providers' range explains a material share of daily-energy error. The provider-range oracle tests how much better weighting could recover; remaining error measures days when the providers collectively miss.
- **Protocol:** For each settled day, clip exact daily MWh to the minimum and maximum opening-provider totals. Rescale geometry to that energy with installed-capacity bounds, preserve relative hourly shape and score absolute daily MWh error on the 151 live development dates. Report how often the observed total was above or below all four providers. This is an explicitly marked oracle diagnostic.

### KEEP v2rs-solar-provider-range (dev-only oracle diagnostic)
- **Got:** On the 151-day development panel, exact selection within the provider range reduced daily MWh MAE from 17,492.10 to 9,256.87 (PASS, t 8.98, `20261128T220950Z_dev_solar_provider_range_oracle_bab677`). Actual energy was above all four totals on 48 days and below all four on 46 days. The diagnostic uses settled solar and keeps the hourly profile with capacity clipping.
- **Why:** The provider range contains useful information, and shared misses remain material. On five of six June dates actual energy exceeded every opening provider. An adaptive level correction can change the forecast outside the provider range on such days.

### HYPOTHESIS v2rs-solar-conditional-archive · Eval
- **Expected:** Conditioning daily solar bias on the forecast regime transfers to historical auction PnL and improves daily-energy error by one dev MDE. Gain should come from spring and summer days with a large daylight energy forecast.
- **Protocol:** Use the standard 20 MW historical replay from April 1 through September 30, 2024. Freeze scaling and half-life using only geometry residuals settled before its first gate. Update on complete historical release days as the scored period unfolds, matching the live calibration's cold start. Use matched geometry, the archive's gate-known revision feeds, re-cleared auction curves and modelled impact. Score daily-energy MAE independently with the same dates and report the pre-gate selected half-life.

### KILL v2rs-solar-conditional-archive (`20261128T221433Z_dev_v2rs_solar_conditional_energy_b5e871`)
- **Trading:** On 183 historical UTC days from 2024-04-01 through 2024-09-30, geometry earned €6,144.87/day and conditional calibration €5,954.18/day (−€190.68/day, −€34,895.21 total). Gate FAIL and NOISE, t −0.53 vs 1.65. The candidate lost in both halves. Positive Q2 weekdays were outweighed by Q2 weekends and losses in Q3. Historical geometry previously gained €355.32/day over the original solar forecast, also NOISE (`20261128T205543Z_dev_v2rb_solar_geometry_9b55b4`).
- **Forecast:** Daily-energy MAE rose from 18,237.48 to 19,013.64 MWh (FAIL, t −1.37 vs 1.65, `20261128T221441Z_dev_solar_conditional_energy_forecast_f3a995`). The archive-only tuning available before the first gate selected the same 63-day half-life. The result does not validate the June live gain.
- **Verification:** Both archive variants passed causality, flag off was IDENTICAL, and the revised candidate replayed the prior Jan–May live results identically (`20261128T221423Z_dev_v2rs_solar_conditional_energy_fc656a`).
- **Reproduce:** Evaluate `V2RSSolarConditionalEnergy` with `{"solar_conditional_energy":true}` on `market_archive_20`; `SolarConditionalEnergyForecast` on `solar_daily_energy_archive` via `python -m research.scripts.solar_energy_eval` measures direct MWh error.

### HYPOTHESIS v2rs-wind-daily-level-production-shadow · Eval
- **Expected:** The frozen similar-day wind correction still improves PnL after adding it to the running fuel-aware v2rs strategy on fresh settled rounds.
- **Protocol:** Evaluate the running VM's strategy code in an isolated checkout against itself plus one wind-level flag. Use captured opening briefs, market releases as of each gate, and fresh reconstructions of the three production feeds as of that gate. Keep the order ladder, drift, fuel rule and scoring code common. Warm both fuel ledgers independently with prior days. The VM writer continues serving orders while the replay runs.

### Validation v2rs-wind-daily-level-production-shadow · Updated production
- The order writer switched to the no-solar fuel-aware variant during the first replay. Repeat the same frozen comparison with that code and the wind offset applied separately from solar, after drift is recorded and before both fuel and base books are built.

### HOLD v2rs-wind-daily-level-production-shadow · Earlier production configuration
- The 23 settled May 15–June 6 dates passed against `v2rs-fuel-trailing`: +€1,029.21/day, t 1.79 vs 1.72, paired bootstrap p5 +€118.34/day. Removing its five best dates leaves +€50.73/day. Control `20261128T221100Z_dev_production_wind_shadow_6a1eee`, candidate `20261128T221250Z_dev_production_wind_shadow_0c6c7f`. Both passed causality.
- The isolated replay uses the VM's decision modules and separate in-memory fuel ledgers. It reads the frozen market index and feeds reconstructed at each simulated gate. Previous-morning partial releases are eligible if indexed within two seconds of the opening brief and their products ended by the gate. The two-second allowance restored current-round input missed by the index's write ordering.
- The VM operator subsequently switched to `v2rs-fuel-trailing-kguard-nosolar`. Continue gating against that configuration.

### KEEP v2rs-wind-daily-level-production-shadow · Current live configuration
- Same 23 fresh settled dates against `v2rs-fuel-trailing-kguard-nosolar`: +€899.09/day (+€20,678.96 total), GATE[dev] PASS, t 2.77 vs 1.72, bootstrap p5 +€392.90/day. The gain drops to +€53.99/day without the five best dates. Both halves gained. Control `20261128T221501Z_dev_production_nosolar_wind_shadow_bf189c`, candidate `20261128T221622Z_dev_production_nosolar_wind_shadow_49c1e0`. The underlying wind rule was unchanged.

### Deployment v2rs-wind-daily-level-production-shadow · Live verification
- Released the wind correction as the source default in master `0360066` and updated the service inventory in `b569496`. Restarted the existing single writer after the June 24 base book was accepted. The wind-level writer returned accepted order revisions on June 24 through June 28 with no error or fallback. The VM service was active after the fifth receipt.

### HYPOTHESIS nuclear-outage-returns · Explore
- **Expected:** The pooled thermal model misprices hours with a nuclear unit scheduled back from an outage. A nuclear-specific adjustment to the thermal shortfall forecast could improve realised-minus-day-ahead spread error and add one dev MDE of PnL, concentrated in those hours.
- **Protocol:** Classify the archive's NUC-prefixed unit IDs as nuclear. Choose each event's latest published revision at the original gate, then sum the MW of nuclear outages scheduled to end by each delivery hour, matching the pooled feature's timing. Use the standard 20 MW archive dev dates and v2rb orders. First test the headroom from knowing the aggregate thermal imbalance exactly during nuclear-return hours. If the ceiling warrants it, fit one nuclear-MW coefficient to the pre-gate pooled thermal residual and gate it against the identical replay with the feature off. Score spread MAE on affected hours separately. The archive provides aggregate realised thermal availability.

### KILL nuclear-outage-returns (`20261128T222606Z_dev_nuclear_returns_8a17ca`)
- **Trading:** On the April–September 2024 archive replay with 20 MW orders, the nuclear return coefficient gained €5.52/day against v2rb (GATE[dev] FAIL, NOISE, t 0.14 vs 1.65, bootstrap p5 −€58.88/day). Removing its five best days changed the result to −€44.10/day. All changes were on days with nuclear return exposure.
- **Forecast:** On 379 exposed hours across 22 delivery days, daily equally weighted spread MAE went from €42.85 to €42.58/MWh (FAIL, NOISE, t 1.30 vs 1.72). Mean hourly signed error (forecast minus actual) increased from €1.44 to €3.24/MWh. Control `20261128T222606Z_dev_nuclear_returns_spread_ab05de`, candidate `20261128T222701Z_dev_nuclear_returns_spread_fbc611`.
- **Headroom:** Replacing the thermal forecast with exact aggregate realised thermal availability in nuclear-return hours gained €87.53/day (FAIL, t 0.81). Removing the five best days changed the result to −€137.13/day. Control `20261128T222504Z_dev_nuclear_returns_0f584f`, oracle `20261128T222546Z_dev_perfect_thermal_on_nuclear_returns_b01ebd`. The realised data cannot identify a particular unit's return.
- **Verification and scope:** Both fitted runs passed harness causality. Flag-off parity with v2rb was IDENTICAL (`20261128T222606Z_dev_v2rb_replay_87f0aa`). Gates matched the source timestamps, and changing later notice revisions preserved the feature at an earlier gate. The NUC mapping is inferred from the unit IDs. Leave the feature off. This decision covers the archive v2rb return correction.
- **Reproduce:** Use `python -m research.scripts.nuclear_returns_eval` with `market_archive_nuclear_returns` and `NuclearReturns`, or `spread_archive_nuclear_returns` and `NuclearReturnsSpread`. The strategies are in `sf_harness.strategies.nuclear_returns`. Enable the correction with `{"nuclear_returns":true}`.

### HYPOTHESIS v2rs-wind-post-rollout-compare · Eval
- Compare the deployed wind rule with the previous no-wind fuel-aware book from the rollout date forward. Use the same settled dates, as-of feeds and pre-rollout drift, day-ahead and fuel state. Replay counterfactual order fills at observed clearing prices and attach official settled PnL as a separate metric.

### HOLD v2rs-wind-post-rollout-compare (`20261128T223155Z_dev_post_rollout_wind_shadow_f6ab1f`)
- Six settled dates, June 24–29. Official wind-level PnL was €71,016.04. The paired no-wind shadow earned €70,482.69 (`20261128T223136Z_dev_post_rollout_wind_shadow_7f8a97`) and the wind shadow earned €71,782.37. The paired difference was +€1,299.68 total or +€216.61/day, all on June 25. The other five dates tied. GATE[dev] FAIL, t 1.25 vs 2.02. Both passed causality.
- The replay seeds drift and day-ahead history from the writer's pre-switch records and rebuilds the early expiring fuel records from the captured gate-time feeds. Both versions then update fuel state independently. The counterfactual fills use the observed clearing price. Report official settlement separately from the matched shadow difference.

### HYPOTHESIS residual-load-clock · Explore
- **Expected:** Errors in predicted demand minus available solar and wind recur around the midday solar peak and evening ramp. Exact fundamentals in those blocks should pay through the existing spread and order model. A recent, hour-specific forecast correction is worth testing if the archive shows persistent mean bias and the oracle clears the headroom check.
- **Protocol:** Compare the raw gate blend and v2's reconstructed residual-load forecast to realised demand minus available renewables on the established April–September 2024 dev panel. Report clock-hour bias and MAE, and check the April–June and July–September halves separately. In the v2rb 20 MW replay, replace only solar, wind and load with exact realised values in the structural spread component. Check 10–15 UTC, 16–21 UTC and the full day using separate oracle runs. Gates, thermal forecasts, day-ahead anchors and execution are common.

### HYPOTHESIS nuclear-offer-block · Explore
- **Expected:** A stable cheap supply block minus gate-announced nuclear outages should track low positive-price offered MW better than a constant block. The metric checks whether the nuclear proxy is physically informative across the same archive dev dates.
- **Protocol:** Use the difference between cumulative supply at €20/MWh and €0/MWh as a proxy for cheap thermal offers. Estimate the constant block on settled training dates only, with and without the gate-known unavailable MW from NUC-prefixed notices. Select the latest published revision per event and prorate hourly overlap. Compare daily MAE and report how often forecast residual load approaches the inferred cheap block. This tests auction offers, because the kit provides aggregate curves and no fuel-level realised dispatch.

### KEEP nuclear-offer-block (`20261128T223613Z_dev_nuclear_offer_forecast_1adf68`) · Offer forecast
- **Got:** A 9,190 MW block inferred before the first dev gate, minus then-published NUC outages, tracked cumulative offers between €0 and €20/MWh. Over April–September 2024, daily MAE fell from 714.28 to 1.18 MW (PASS, t 5.68 vs 1.65, bootstrap p5 +485.11 MW of improvement). In hours with an announced nuclear outage, MAE fell from 1,765.41 to 2.91 MW. Both halves gained. Control `20261128T223558Z_dev_nuclear_offer_forecast_291c3d`; flag off IDENTICAL `20261128T223613Z_dev_nuclear_offer_forecast_0fb3c6`; fitted run passed causality.
- **Interpretation:** This is a separate gate-known cheap supply block backed by the observed auction curves. The offer band is an empirical proxy for nuclear, and the curve measures offered capacity. Forecast residual load came within 1 GW of the inferred block in 16.35% of hours. Trading benefit has yet to be tested for an explicit merit-order feature.
- **Reproduce:** Evaluate `research.scripts.thermal_dispatch_eval:NuclearOfferForecast` through `python -m research.scripts.thermal_dispatch_eval` on `nuclear_offer_archive` with `{"nuclear_outages":true}`.

### HYPOTHESIS residual-load-hourly-bias · Explore
- **Expected:** The existing v2 forecast still overstates residual load in both archive halves at midday and in the evening. Recent, per-hour forecast biases in solar, wind and demand should carry enough information to reduce residual-load MAE and generate at least one dev MDE of v2rb PnL in those windows.
- **Protocol:** At each gate, use the latest 28 complete UTC days of training rows available to the v2 fit. Calculate the mean residual separately by UTC delivery hour and underlying component against that gate's fitted imbalance model. Apply the correction only from 10:00 through 21:59 UTC. Convert it to a price spread using v2's existing component weights. Gate residual-load MAE and PnL separately, and keep the base bid anchor and execution fixed.

### KEEP residual-load-clock · Existing forecast and dev-only headroom
- **Forecast:** The gate blend averaged 1,971.62 MW daily MAE and +705.88 MW signed error (forecast minus actual). The existing v2 forecast reduced these to 1,893.83 MW and +219.48 MW, with GATE[dev] PASS (t 1.90 vs 1.65). The remaining overestimate persisted at midday (+307.55 and +248.46 MW in April–June and July–September) and in the evening (+367.85 and +234.51 MW). Midday was the larger absolute-error window at 2,761.34 MW versus 1,744.68 MW for evening. Raw control `20261128T223558Z_dev_residual_load_forecast_6b8655`, v2 `20261128T223632Z_dev_residual_load_forecast_de10f6`. Both passed causality.
- **Headroom:** Against v2rb control `20261128T223558Z_dev_v2rb_replay_bae5bd`, exact demand, solar and wind added €11,939.47/day at t 15.64 on the full day (`20261128T223637Z_dev_perfect_residual_load_4a422c`), €4,843.10/day at t 9.51 during 10–15 UTC (`20261128T223651Z_dev_perfect_midday_residual_load_da6949`), and €2,726.07/day at t 13.19 during 16–21 UTC (`20261128T223703Z_dev_perfect_evening_residual_load_3a1628`). Each oracle used settled fundamentals as a counterfactual and held the day-ahead price anchor and execution fixed.
- **Reproduce:** Evaluate `research.scripts.thermal_dispatch_eval:ResidualLoadForecast` through `python -m research.scripts.thermal_dispatch_eval` on `residual_load_archive` with `{"v2_correction":true}`. The three oracle classes use `market_archive_20` and the same runner.

### KILL residual-load-hourly-bias (`20261128T223733Z_dev_hourly_residual_bias_c0c15b`)
- **Trading:** The trailing hourly correction lost €411.56/day against v2rb (GATE[dev] FAIL, NOISE, t −1.05 vs 1.65, boot p5 −€1,048.92/day). Both halves lost. Removing the five best periods brought the result to −€870.13/day. Flag off was IDENTICAL (`20261128T223733Z_dev_hourly_residual_bias_7cb0f3`). Both passed causality.
- **Forecast:** Mean overestimation fell from +219.48 to +62.60 MW, but daily MAE rose from 1,893.83 to 1,932.91 MW (FAIL, WORSE, t −1.75 vs 1.65). Midday MAE rose by 70.40 MW and evening MAE rose by 85.94 MW. At midday the correction overshot in April–June and increased the average overestimate in July–September. Forecast run `20261128T223733Z_dev_residual_load_forecast_281e81` passed causality.
- **Why:** The average hour-of-day bias was a weak predictor of the next day's error in the affected hours. Leave the trailing-mean flag off. The oracle result leaves open corrections based on delivery-day conditions.
- **Reproduce:** Evaluate `research.scripts.thermal_dispatch_eval:HourlyResidualBias` on `market_archive_20` with `{"hourly_bias":true}`, or `ResidualLoadForecast` on `residual_load_archive` with `{"v2_correction":true,"hourly_bias":true}`.

### HYPOTHESIS v2rs-wind-post-rollout-refresh · Eval
- Extend the June 24 paired rollout replay through the latest verified wind-level settlements, reusing the same pre-switch state and fill convention. Compare the new dates separately with the first six so concentration on June 25 stays visible.

### HOLD v2rs-wind-post-rollout-refresh (`20261128T223832Z_dev_post_rollout_wind_shadow_8e66c5`)
- June 24–July 6, 13 settled dates. Official live PnL €86,477.67. Matched wind shadow €86,435.77 vs no-wind €86,554.82, a difference of −€119.05 total (−€9.16/day). Dev gate FAIL, t −0.01 vs 1.78. Control `20261128T223820Z_dev_post_rollout_wind_shadow_cdcec5`. The original six scores are identical in both books, and the refresh reuses verified causality for the same code and parameters.
- The seven newly settled dates lost €1,418.72 in the paired replay. June 30 lost €6,396.86 and July 6 gained €5,845.99. First-half and second-half gains changed sign. The comparison uses forecasts, outage notices and fuel quotes reconstructed at each gate and observed clearing for shadow fills.

### HYPOTHESIS calm-hours-execution · Eval
- **Expected:** In the captured production wind-level replay, missed fills explain more unused calm-hour capacity than sizing. Separately test a 50% increase on sub-cap orders at fixed limits and a €10/MWh more aggressive limit at fixed size. Either would need to add one dev MDE in daily PnL to warrant a follow-up.
- **Protocol:** Use May 15–June 6 captured gates with production wind-level, fuel and drift. Define calm ex post as the lowest quartile of absolute settled spread, for attribution only. Score offered capacity, missed fills and PnL in that quartile. The shadow scorer holds observed DA and settlement prices fixed, so results apply to the captured limits and do not estimate higher-cap impact.
- **Live cross-check:** Reconcile the actual no-solar strategy's accepted limit orders with organizer fills and PnL through June 28. Run the same changes on this book at recorded prices and split outcomes by settled spread. The older captured production replay keeps the exact current code across its full window.

### KILL calm-hours-execution · Blanket volume and limit changes on accepted books
- **Where:** Across 16 settled no-solar rounds through June 28, the bottom quartile of absolute settled spread (at most €17.09/MWh) had 1,920 MWh of capacity, 43.924 MWh unoffered, 421.188 MWh offered but unfilled and 1,454.888 MWh filled. The five wind-level rounds showed the same pattern, with 7.357 MWh unoffered and 140 MWh unfilled out of 600 MWh of capacity in their calm quartile.
- **Larger size:** Increasing existing sub-cap orders by 50% up to the original cap at the same prices added 7.443 MWh of calm fills and lost €73.65 in calm PnL. Full-book delta −€19.27/day, t −0.62 vs 1.75, NOISE and gate FAIL. Run `20261128T222955Z_dev_actual_calm_execution_692f08`.
- **More aggressive limits:** A €10/MWh move toward clearing at fixed size added 301.188 MWh of calm fills and lost €609.49 in calm PnL. Full-book delta +€63.40/day, t 0.09 vs 1.75, NOISE and gate FAIL. The worst-decile daily PnL declined by €3,998.50. On the five wind-level rounds, the same change added 100 MWh of calm fills and lost €479.62 of calm PnL. Runs `20261128T222955Z_dev_actual_calm_execution_5ee7e8` and `20261128T223025Z_dev_actual_calm_execution_ca5bc7`.
- **Controls:** `20261128T222955Z_dev_actual_calm_execution_31f66f` and `20261128T223024Z_dev_actual_calm_execution_612183`. The fixed-price scorer matched each original order's actual fills and PnL. The counterfactuals hold market prices fixed. Use spread and DA forecasts available at gate close to estimate edge on incremental fills, then test conditional limit changes at the same size.

### HYPOTHESIS calm-hours-selective-limits · Eval
- **Expected:** The next €10/MWh of limit aggressiveness has positive expected markout for some hours. Selecting those hours from gate-known order and forecast features should add one dev MDE of net PnL and add profitable volume in the ex-post calm quartile.
- **Protocol:** First run a fixed-size oracle that widens the limit only when it would pick up a profitable fill. Freeze a ridge regression on earlier marginal fills. Use hour, side, the base limit, and the signed spread/DA forecasts if available at gate close. Widen by €10/MWh when the fitted conditional markout exceeds €1/MWh. On the pinned opening-brief fallback, train through April 30 and score May 3 through June 6. Use recorded one-order 20 MW limits and hold market prices fixed. Use settled spread for attribution only.

### HOLD calm-hours-selective-limits (`20261128T223605Z_dev_calm_selective_limits_062453`)
- The global markout rule passed on 35 pinned May 3–June 6 rounds, adding €736.76/day (t 2.63 vs 1.69, bootstrap p5 +€321.67/day) and 1,906.405 MWh overall. Both halves gained. Worst-decile daily PnL moved by −€907.59. Flag off was IDENTICAL and causality passed.
- The 600 MWh of extra calm fills lost €1,258.25. Gains came from the other hours. The exact marginal-fill oracle added €1,607.22/day overall and added 311.610 calm MWh for +€3,027.26 of calm PnL (`20261128T223547Z_dev_calm_selective_limits_fc4c29`, baseline `20261128T223536Z_dev_calm_selective_limits_87c101`). There is calm edge in the band when it can be identified.

### HYPOTHESIS calm-hours-targeted-markout · Eval
- **Expected:** Require positive expected calm PnL contribution as well as positive global markout before moving a limit. This should keep profitable marginal volume in the calm quartile and clear the full-book dev gate.
- **Protocol:** The second ridge model fits signed markout multiplied by an indicator for the training-only lowest quartile of settled absolute spreads, using the same marginal-fill observations and opening features. Require the original global estimate above €1/MWh and the calm contribution estimate above zero. Freeze the training window, width and regularization. Use the same pinned dates and existing oracle; this is a follow-up on an already inspected dev panel.

### HOLD calm-hours-targeted-markout (`20261128T223701Z_dev_calm_targeted_markout_ee013c`)
- **Overall:** GATE[dev] PASS, +€773.90/day, t 2.65 vs 1.69, bootstrap p5 +€326.88/day. Both halves gained. Removing the five strongest days leaves +€199.42/day. Worst-decile daily PnL moved by −€907.59. Flag off was IDENTICAL and causality passed.
- **Calm fills:** The additional 560 MWh lost €1,384.22, compared with 600 MWh and −€1,258.25 for the global markout rule. Reject the calm-specific intervention. Retain the all-hours result for independent research only. A future candidate needs gate-known predictors that distinguish profitable and unprofitable marginal fills in low-spread hours, and a paired calm-PnL check.
- **Scope and reproduction:** Both interventions used the same 35-day pinned opening-brief shadow replay of the no-solar v2rb ladder. Prices were held fixed. The production VM timed out on the independent accepted-book export, so neither result validates the production fuel-aware wind-level book. Set `SF_SWARM_LIVE=data/market_index/solar-fresh-market-2025-06-06.json` and run `python -m research.scripts.calm_limit_eval eval --problem market_live --strategy research.scripts.calm_limit_eval:CalmTargetedExecution --params '{"calm_targeted_markout":true}' --baseline 20261128T223536Z_dev_calm_selective_limits_87c101`. Use `SelectiveExecution` and `{"selective_limits":true}` for the all-hours rule.

### HYPOTHESIS calm-hours-marginal-direction · Eval
- **Expected:** Fit the side's probability of winning on near-limit calm fills instead of regressing their markout. A break-even probability calculated from past win and loss sizes can select extra fills that add calm PnL on later rounds while passing the full-book dev gate.
- **Protocol:** Freeze a logistic model on the pinned opening-brief replay through June 6. Use only nonzero outcomes in the €10/MWh incremental fill band and the lowest quartile of training absolute spreads. Use the prior hour, side, base-limit, day-ahead-anchor and spread-forecast features, ridge penalty 20, and a five-percentage-point buffer above the volume-weighted training break-even probability with a minimum threshold of 0.5. Keep order side and size fixed. Lock dates before scoring June 24–July 6, the separate captured production wind-level shadow. Use the same book and prices for the base, a fresh perfect marginal-fill oracle, and the causal flag. Require positive calm PnL as well as a full-book dev PASS; settled spread defines the calm quartile for attribution only.

### KILL calm-hours-marginal-direction (`20261128T224030Z_dev_calm_marginal_direction_1193dc`)
- **Decision:** GATE[dev] FAIL, NOISE, t 1.04 vs 1.78 and bootstrap p5 −€35.60/day. Average PnL rose €137.12/day, with opposite signs in the two halves. The rule opened 40 MWh of extra calm fills and lost €131.34 on them. Leave this classifier off.
- **Headroom:** The fixed-size oracle selected 96.991 calm MWh for +€796.51, and earned +€1,052.37/day overall (`20261128T224014Z_dev_calm_selective_limits_0dbb93`). The original 13-round production shadow was reproduced at €86,435.77 total (`20261128T224004Z_dev_calm_marginal_direction_af9308`). Forecast causality passed and flag off was IDENTICAL (`20261128T224020Z_dev_calm_marginal_direction_645805`).
- **Scope:** Train on pinned opening-brief replay through June 6 and evaluate the frozen rule on June 24–July 6 using the wind-level, fuel-aware production shadow and observed prices. The baseline book and order side and size are fixed. This models execution at the original clearing price.
- **Reproduce:** Set `SF_SWARM_LIVE=data/market_index/solar-fresh-market-2025-06-06.json` and `SF_CALM_FRESH_BOOK=data/market_index/calm-direction-fresh-2025-07-06.parquet` (SHA-256 `579056eafdb0f65667c3a87165affa22d958dcc3df00d1da01bc30c0aad50f42`). Run `python -m research.scripts.calm_limit_eval eval --problem market_live --strategy research.scripts.calm_limit_eval:MarginalDirectionExecution --params '{"marginal_direction":true}' --baseline 20261128T224004Z_dev_calm_marginal_direction_af9308`.

### HYPOTHESIS residual-bias-interaction · Diagnosis
- **Question:** The trailing hourly adjustment lowered mean residual-load bias but lost PnL. Does it improve the v2 spread before the previous-morning and drift adjustments, then degrade it after them? Did the losses come mostly from reversed sides or changed limits and sizes?
- **Protocol:** On the same archived dev panel, replay the existing hourly-bias experiment and its control. Capture v2 spread forecasts before the previous-morning overlay, after that overlay, and after the drift correction. Evaluate the same candidate offset at each stage on 10–21 UTC against realised spread. Reconcile both order books to the original scorer, then attribute PnL delta to opposite-side, same-side, and one-sided order changes. Keep the original policies and auction scorer.

### KILL residual-bias-interaction (`20261128T224041Z_dev_residual_bias_attribution_70a7da`) · Explanation of the rejected hourly overlay
- **Forecast:** The same offset raised spread MAE even before the existing previous-morning and drift adjustments (from €45.90 to €48.05/MWh). After both adjustments, spread MAE rose from €45.64 to €48.76/MWh, while signed overprediction of €0.31/MWh became underprediction of €6.48/MWh. The existing adjustments and the new offset were positively correlated (+0.54). The offset was almost uncorrelated with the spread error it needed to correct (−0.02). The replay stores the pre-candidate forecast for its future drift update.
- **Execution:** The attribution reproduced the original €411.56/day loss. Orders that reversed side lost €328.43/day over 407 delivery hours. Orders whose side stayed the same lost the remaining €83.12/day. The affected period was 10–21 UTC and the replay passed causality.
- **Why:** The candidate added a recent average correction that did not track the next spread error. Existing spread adjustments already removed most of the average price bias and compounded the new offset, but the offset also made the base forecast worse on its own.
- **Reproduce:** Run `python -m research.scripts.residual_bias_diagnose eval --problem residual_bias_attribution --strategy research.scripts.residual_bias_diagnose:ResidualBiasAttribution`.

### HYPOTHESIS calm-hours-residual-load-direction · Eval
- **Expected:** Opening residual-load forecasts distinguish which side benefits when a limit just misses. Relative to the original marginal-direction classifier, conditioning on opening net-load level, revisions implicit in the provider blend, intraday ramp and provider disagreement should add positive calm PnL and pass the overall dev gate.
- **Protocol:** Keep the original calm-band logistic target, training window through June 6, ridge penalty, probability buffer, order side, size and €10/MWh limit move. Add four opening features: side-signed mean residual load minus the day-ahead blend, residual load minus announced thermal MW, and hourly residual-load ramp, plus the unsigned standard deviation across providers. Freeze before evaluating the newly exported June 7–July 11 dates. Primary scoring excludes June 24–July 6, the already inspected production-shadow dates. Use the same opening-brief v2rb replay for training and test with recorded fixed prices, and compare the original frozen classifier on the same uninspected dates.
- June 6 is excluded from both classifier fits on the new panel because it is still delivering at the June 7 gate. The training sample uses only complete UTC days by that first gate.

### KILL calm-hours-residual-load-direction (`20261128T224424Z_dev_calm_residual_load_direction_ea8bdc`)
- GATE[dev] FAIL, NOISE, −€48.12/day (t −0.12 vs 1.72). The four opening residual-load features added 120 calm MWh for −€191.53. The prior classifier added 38.955 calm MWh for −€192.58 and lost €124.87/day (`20261128T224412Z_dev_calm_marginal_direction_80a221`). More fills at nearly the same total calm loss did not meet the profit condition.
- The oracle captured 140 calm MWh for +€708.92 (`20261128T224350Z_dev_calm_selective_limits_731363`). Base `20261128T224340Z_dev_calm_residual_load_direction_c44db3`. Flag off was IDENTICAL and both classifiers passed causality.

### HYPOTHESIS calm-hours-fair-limit · Explore
- **Expected:** Estimating a continuous fair price near clearing can recover profitable early increments of the €10/MWh band without paying for the whole band. Require positive signed calm PnL and a full-book dev PASS.
- **Protocol:** Use the same gate features and training cut as residual-load direction. Fit weighted ridge to signed realised price minus the existing limit, clipping the realised-minus-DA component at the training calm quartile to limit tail effects. Weight training rows by exp(−abs(DA − base limit)/10), so nearby clears contribute most, including clears on the original fill side. Move the quote toward estimated fair price minus a €1/MWh buffer, clipped at the original limit and a maximum €10/MWh move. Leave side and size fixed and attribute fills at each actual new limit. The 22-round opening-panel retest has already been inspected and serves as dev only.

### KILL calm-hours-fair-limit (`20261128T224538Z_dev_calm_fair_limit_178cbc`)
- GATE[dev] FAIL, NOISE, t −1.05 vs 1.72 and bootstrap p5 −€5.91/day. The continuous rule moved 59 quotes and picked up one fill, worth 20 calm MWh and −€43.32. Overall delta −€1.97/day. Both flags remain off. The old classifier and the two new rules have now failed to capture profitable calm fills on the uninspected panel.
- Causality passed and flag off was IDENTICAL (`20261128T224526Z_dev_calm_fair_limit_a2b6a0`). The outcome used the actual adjusted quote price, so a partial move counted only when that limit cleared. Prices were held fixed. The target uses realised outcomes only on complete training days.
- Reproduce both new experiments with `SF_CALM_LATER_OPENING=1` and `SF_SWARM_LIVE=data/market_index/calm-opening-through-2025-07-11.json` (SHA-256 `ff95fc94b8e760fb34ccc56934a77a416d2c33c709261267328476167824bcfd`). Use `python -m research.scripts.calm_limit_eval eval --problem market_live --strategy research.scripts.calm_limit_eval:FairLimitExecution --params '{"fair_limit":true}' --baseline 20261128T224340Z_dev_calm_residual_load_direction_c44db3` for the continuous rule and `ResidualLoadDirection` with `{"residual_load_direction":true}` for the opening-forecast classifier. The latter was frozen before scoring these 22 opening-brief rounds. The continuous rule reuses that panel for dev.

### HYPOTHESIS calm-hours-forecast-mask · Explore
- **Expected:** Limit changes confined to hours forecast calm at gate closure should improve the prior residual-load direction policy on realised calm PnL. Require a dedicated paired calm-PnL dev pass and measure full-book PnL separately.
- **Protocol:** Fit weighted-independent ridge on log(1+absolute settled spread) using all complete training hours and the existing opening features. At each test gate rank the day's 24 forecasts and admit the lowest six. Apply the frozen residual-load direction classifier only to those six, keeping the same quote width, side and size. Use the existing oracle headroom and the same 22 opening-brief dev rounds through July 11 for this follow-up. Judge realised calm PnL in the lowest quartile of absolute settled spreads, separately from the gate-known admission rule. Report overlap and the remaining exact-fill headroom inside the predicted calm window.
- The calm-ranking fit uses equal-weight ridge, with no optimisation on the test panel.

### KILL calm-hours-forecast-mask (`20261128T224901Z_dev_calm_forecast_mask_293e8f`, `20261128T224857Z_dev_calm_forecast_mask_a68750`)
- An ex-ante six-hours-per-day mask selected 47 of 132 hours that settled in the calm quartile. With the prior residual-load direction filter it moved 10 quotes, adding 60 calm MWh for +€116.25. The dedicated calm gate failed at +€5.28/day, t 1.05 vs 1.72, NOISE. Both causality checks passed and flag off was IDENTICAL.
- One extra fill outside the realised calm quartile lost €1,210.75 on June 18. Full-book PnL fell €49.75/day, t −0.97, GATE[dev] FAIL. The positive calm contribution therefore does not justify enabling the mask.
- Perfect selection of fills inside the forecast mask captured 80 calm MWh for +€469.02, versus 140 MWh for +€708.92 without that mask, both at recorded fixed prices. Masked oracle `20261128T224837Z_dev_calm_forecast_mask_oracle_478035`, unmasked oracle `20261128T224837Z_dev_calm_selective_limits_b55eea`, and calm baseline `20261128T224825Z_dev_calm_forecast_mask_06c361`. This isolates the remaining headroom and the cost of incorrect calm calls.
- Reproduce on the same 22-day opening replay with `SF_SWARM_LIVE=data/market_index/calm-opening-through-2025-07-11.json`, `SF_CALM_PNL=1` and `ForecastCalmDirection` using `{"forecast_calm_mask":true}`. For full-book attribution replace `SF_CALM_PNL=1` with `SF_CALM_LATER_OPENING=1`.

### HYPOTHESIS nuclear-merit-order-bids · Explore
- **Expected:** Moving the cheap-to-fossil transition with gate-announced nuclear availability improves the day-ahead forecast and v2rb bid PnL. The mechanism should be strongest when nuclear units are out and forecast residual load is near or above the remaining cheap block.
- **Protocol:** Preserve the existing v2 day-ahead ridge design and add one feature, incremental forecast residual load above the available nuclear block relative to a fixed full block. Fit it jointly with all existing variables using the same gate and ridge penalty. In the historical 20 MW v2rb book, feed the refit raw forecast into the usual day-ahead bias calibration and keep spread, sizing and scoring common. Use the frozen pre-dev nuclear block estimate. First run an oracle using the exact cheap offer quantity for the new regressor and then compare the gate-known version with v2rb. Measure direct raw day-ahead MAE separately and compare the replay on nuclear-exposed versus other days.

### HYPOTHESIS nuclear-merit-order-local-bids · Explore
- **Expected:** The refit changes existing ridge coefficients and the shared price-bias estimate, so its orders change even where the nuclear feature is zero. The exact-offer replay gained on nuclear-exposed days and lost elsewhere. Restricting the refitted price anchor to hours with incremental fossil demand may retain that mechanism while preserving the original book throughout other hours.
- **Protocol:** Build both v2rb limit books independently, with their own trailing day-ahead bias state. Select the nuclear-aware orders only where the gate-known outage and residual-load feature is positive. The control book supplies all other hours. First test the otherwise-identical exact-offer counterfactual with the same gate-known selection mask.

### KILL nuclear-merit-order-bids (`20261128T224720Z_dev_nuclear_merit_replay_bb1125`) · Keep for day-ahead forecast research
- **Forecast:** The jointly refit ridge reduced raw day-ahead MAE from €14.8675 to €14.7527/MWh on the 183 archive dev dates (PASS, t 2.01 vs 1.65, bootstrap p5 +€0.0316/MWh). In the 1,510 exposed hours MAE went from €14.5316 to €14.2841/MWh. Both halves improved. Control `20261128T224703Z_dev_nuclear_merit_forecast_d27850`, candidate `20261128T224805Z_dev_nuclear_merit_forecast_16819e`.
- **Trading:** Recalibrating the day-ahead limit-price anchor with the new forecasts lost €59.75/day (FAIL, NOISE, t −1.17 vs 1.65, bootstrap p5 −€148.39/day) compared with v2rb `20261128T224602Z_dev_v2rb_replay_1796fb`. Exact low-priced offered MW gave IDENTICAL PnL in every period (`20261128T224650Z_dev_perfect_nuclear_merit_05f67c`). Nuclear-exposed days gained €10.97/day, while the rest lost €114.69/day. The refit can change the anchor via other coefficients and the trailing price calibration even off exposure. Both causal comparisons passed the causality probe; flag off was IDENTICAL (`20261128T224720Z_dev_nuclear_merit_replay_c9a666`).
- **Reproduce:** Evaluate `research.scripts.nuclear_merit_eval:NuclearMeritReplay` on `market_archive_nuclear_merit`, or `NuclearMeritForecast` on `da_archive_nuclear_merit`, with `{"nuclear_merit_order":true}` via `python -m research.scripts.nuclear_merit_eval`.

### KILL nuclear-merit-order-local-bids (`20261128T224835Z_dev_local_nuclear_merit_8a2b91`)
- **Got:** Selecting the nuclear-aware orders only in exposed hours gained €9.47/day against v2rb (FAIL, NOISE, t 0.38 vs 1.65, bootstrap p5 −€24.18/day). The first half lost €12.70/day. Removing the five best days changed the result to −€41.32/day. Exact-offer oracle `20261128T224754Z_dev_perfect_local_nuclear_merit_e7c6ee` returned IDENTICAL PnL in every period. The gate-known run passed causality; all flags off matched v2rb (`20261128T224835Z_dev_local_nuclear_merit_ebe913`).
- **Why:** Limiting the refit to relevant hours removed the off-exposure losses. That left too little reliable PnL to justify changing order limits. The nuclear block remains useful for forecasting cheap supply and marginal price. Leave both execution variants off.
- **Reproduce:** Evaluate `research.scripts.nuclear_merit_eval:LocalNuclearMerit` on `market_archive_nuclear_merit` with `{"nuclear_merit_order":true}`. The forecast comparison uses the corrected lower-is-better control `20261128T224703Z_dev_nuclear_merit_forecast_d27850`. Discard the first pilot control `20261128T224602Z_dev_nuclear_merit_forecast_0bd6ab`, which inherited a higher-is-better score flag.

### Upstream result · thermal-merit-nuc (`d8beb44` on `origin/master`)
- **Mechanism:** Padi142's `bot/thermal_merit.py` fits a nuclear outage-return coefficient directly to the realised price-spread residual. The training target subtracts realised solar, wind and load surprises and the pooled thermal forecast contribution. At the gate it uses only announced returning nuclear MW. The overlay changes spread after drift and before both the base and fuel-aware books, so it can change sides and sizes. Hours without a scheduled nuclear return receive a zero overlay.
- **Relation to our tests:** `nuclear-outage-returns` fitted a nuclear coefficient to aggregate thermal availability error and then translated that into a spread correction. `nuclear-merit-order-bids` and its local variant changed only the day-ahead limit-price anchor. Their dev decisions apply to those implementations. The upstream fit estimates price impact directly and its comparator includes v2rs and the daily wind-level correction.
- **Evidence status:** The author reports positive full-archive walk-forward results across the tested caps, a positive but inconclusive later-quarter result, and no gain from the shifted-date placebo. The commit supplies the figures and protocol, but includes no matching `sf-harness` run IDs or summaries. Treat the claims as upstream evidence pending a matched harness replay. The commit does not supply a settled live comparison. [Upstream implementation and reported results](https://github.com/olexamatej/second-foundation-quant/commit/d8beb44919a0be16d28f7c4953ea9ece4387cfde)
- **Selector status:** The same commit sets `THERMAL_MERIT = True` in the `master` selector and appends `-thermal-nuc` when active. That code supersedes the commit's research note describing the module as unwired. The running bot version was not checked for this integration note.

### HYPOTHESIS calm-hours-absolute-quiet-cutoff · Eval
- **Expected:** Rule out days and hours where the calmest available forecast is still too volatile. An absolute training-derived cutoff alongside the previous six-hour ceiling should preserve positive calm PnL while reducing losses in hours incorrectly ranked calm.
- **Protocol:** Keep the existing residual-load direction model, price move, volume and six-hour daily ceiling. Require the forecast log absolute spread to be below the 15th percentile of its fitted training distribution. This threshold is fixed before scoring, so a day can admit no hours. Check the prior 22-date dev panel and, if available, score the frozen rule separately on newly settled dates after July 11 using the same earlier training data. Gate daily calm PnL and full-book PnL separately at fixed recorded prices. The exact-fill oracle is constrained to the same ex-ante mask.

### KILL calm-hours-absolute-quiet-cutoff (`20261128T225823Z_dev_calm_absolute_quiet_f3779d`, `20261128T225827Z_dev_calm_absolute_quiet_14278e`)
- On the 22-round panel, the absolute cutoff moved 7 quotes instead of 10 and still selected the same four extra fills. Calm PnL gained €116.25 and whole-book PnL lost €1,094.50. Dev gates failed at t 1.05 (calm) and −0.97 (whole book), each vs 1.72. Whole-book run `20261128T225823Z_dev_calm_absolute_quiet_8a0680`. Flag off was IDENTICAL (`20261128T225812Z_dev_calm_absolute_quiet_2dbca9`).
- On 15 new rounds July 12–26, it moved three quotes and added one 20 MWh fill. That calm trade lost €297.69. Both dev gates failed at t −1.09 vs 1.76, NOISE. Whole-book run `20261128T225827Z_dev_calm_absolute_quiet_ec9739`. The fixed-price oracle inside the cutoff found zero profitable calm fills (`20261128T225827Z_dev_calm_absolute_quiet_oracle_9ff204`). Causality passed. Leave the rule off.
- Reproduce with `ConservativeCalmDirection`, `{"absolute_quiet":true}` and `SF_CALM_PNL=1` for the calm gate or `SF_CALM_LATER_OPENING=1` for the whole-book gate. The transfer audit sets `SF_CALM_QUIET_FRESH=1` and `SF_SWARM_LIVE=data/market_index/calm-opening-through-2025-07-26.json` (SHA-256 `27feb4b888608deaee7b167a14308a57bd40d4de141f3e557e696a5a57ec9d6f`). The earlier panel uses the snapshot through July 11.
- The unrestricted fresh oracle found 193.12 profitable calm MWh worth €1,738.43 (`20261128T225845Z_dev_calm_selective_limits_e952a5`). The original six-hours-only forecast mask retained just 20 MWh worth €20.64, about 1% of that PnL (`20261128T225845Z_dev_calm_forecast_mask_oracle_ae5c40`). The absolute cutoff eliminated that last winning fill. The binding constraint on this window was the calm forecast's overlap with profitable marginal fills.

### HYPOTHESIS nuclear-versions-matched · Explore
- **Expected:** The upstream directly fitted spread overlay adds PnL on nuclear-return days against a common v2rs + daily wind-level base. Our exposure-limited day-ahead anchor may help in different hours. Combining them should beat the spread overlay alone if the change in bid limits complements its spread signal.
- **Protocol:** Pin the upstream modules to `d8beb44`. Use the full July 2023–December 2024 historical dev panel, 20 MW and one order per side, with the harness auction re-clear and realised self-impact. All versions use v2rs with the upstream wind-level rule and solar geometry off. Keep the same archived-price bias calibration and omit the live fuel-anchor selector in all arms. Ablate our frozen gate-known nuclear anchor and their original returning-nuclear spread slope against the same base. In the combined arm the spread overlay runs before order construction in both anchor books. The refitted anchor is selected only in gate-known nuclear merit-order exposure hours. Confirm the combined arm against the upstream spread overlay in a direct paired eval, and verify all flags off against the base.

### KEEP nuclear-versions-matched · Upstream spread overlay
- **Got:** At 20 MW and one order per side on 549 archived dev dates, the shared base averaged €5,196.15/day and the upstream spread version €5,416.94/day. The paired confirmation passed (Δ +€220.79/day, t 2.99 vs 1.65, bootstrap p5 +€102.89/day). Excluding the five best days still gave +€129.53/day. Profit was identical on days without a scheduled nuclear return. Gains were larger in the first half, and the second half estimate was positive with weak evidence (t 0.68).
- **Evidence:** Base `20261128T225923Z_dev_nuclear_comparison_ef30e8`, all flags off IDENTICAL `20261128T230102Z_dev_nuclear_comparison_base_4c0d8b`, upstream ablation `20261128T230139Z_dev_nuclear_comparison_15110a`, upstream confirmation `20261128T230136Z_dev_nuclear_comparison_e556bf`. The confirmation passed causality. Sampled archive wind and nuclear adjustments matched the pinned upstream functions. This is the matched archive dev replication of the upstream result; it does not verify settled live performance.

### KILL nuclear-versions-matched · Day-ahead anchor and combined bid
- **Our anchor:** €5,175.87/day, Δ −€20.29/day versus base (FAIL, NOISE, t −1.01 vs 1.65, bootstrap p5 −€51.62/day). It lost in both halves. Run `20261128T230021Z_dev_nuclear_comparison_7351e9`.
- **Combined:** €5,405.85/day, Δ +€209.70/day versus base (t 2.83, bootstrap p5 +€95.02/day, `20261128T230216Z_dev_nuclear_comparison_cd9b73`). Against the upstream overlay alone it lost €11.09/day (FAIL, NOISE, t −0.57 vs 1.65, bootstrap p5 −€40.84/day). It gained €10.38/day in the first half and lost €32.63/day in the second. Direct paired run `20261128T230238Z_dev_nuclear_comparison_bea812` passed causality and reproduced the ablation PnL.
- **Decision:** Keep the upstream spread overlay as the archive dev winner. Leave our day-ahead anchor off in the bid policy. The reported comparison uses archived fills and common 20 MW constraints, with a shared wind-level base and the live fuel-anchor selector omitted.
- **Reproduce:** Use `python -m research.scripts.nuclear_comparison ablate --problem market_archive_nuclear_comparison_20 --strategy research.scripts.nuclear_comparison:NuclearComparison --flags our_anchor,their_spread`. For the combined comparison use both flags and the upstream-only run as `--baseline`.

### HYPOTHESIS calm-hours-two-sided-quotes · Explore
- **Expected:** In near-neutral hours, letting day-ahead clearing choose the side can recover profitable volume that a fixed-side book misses. Require positive calm PnL and a full-book dev pass.
- **Protocol:** Admit hours with absolute gate spread forecast no greater than the training 25th percentile. Replace the incumbent quote with one buy and one sell at the gate day-ahead forecast plus the spread forecast, minus and plus €2/MWh, respectively. Keep each leg at the incumbent volume within that side's recorded cap, and require noncrossing prices. Compare fixed-price fills on the later 15 dates, July 12–26, with earlier training through June 5. Run two dev-only oracles first. One selects between the exact forecast quotes and the original order, and one gives the quote center exact settlement while retaining the gate-known eligibility and volume. The two-sided mechanism is new and this window is already inspected for the earlier one-sided policies.

### KILL calm-hours-two-sided-quotes (`20261128T230530Z_dev_calm_two_sided_quotes_876e63`)
- The gate-known two-sided rule added 240 calm MWh and lost €1,045.04 on calm hours. Full-book delta +€274.91/day, GATE[dev] FAIL, t 0.37 vs 1.76, NOISE. Flag off was IDENTICAL (`20261128T230516Z_dev_calm_two_sided_quotes_47b1d8`) and causality passed. Keep it off.
- With the same gate-known quote prices, perfect hindsight selection between the new and incumbent books added 40 calm MWh for €571.29 (`20261128T230508Z_dev_calm_two_sided_choice_oracle_f70e17`). Keeping the same hindsight selection and using exact settlement as quote center added 260 calm MWh for €3,720.68 (`20261128T230508Z_dev_calm_two_sided_center_oracle_0455d7`). Both use recorded clearing prices. The comparison isolates quote-center headroom conditional on hindsight selection. Neither oracle is deployable.
- Reproduce with `SF_CALM_QUIET_FRESH=1`, `SF_SWARM_LIVE=data/market_index/calm-opening-through-2025-07-26.json` and `python -m research.scripts.calm_two_sided_eval eval --problem market_live --strategy research.scripts.calm_two_sided_eval:TwoSidedQuotes --params '{"two_sided":true}' --baseline 20261128T230456Z_dev_calm_two_sided_quotes_0d5f66`. Release prices remain fixed and incremental auction impact is outside this test.

### HYPOTHESIS v2rs-wind-post-rollout-july-refresh · Eval
- Refresh the frozen same-date wind versus no-wind rollout replay beyond July 6. Reuse the pre-rollout state, gate-time input rules and settlement convention. Report the new dates separately from the pooled comparison.

### Validation v2rs-wind-post-rollout-july-refresh · Thermal/nuclear book
- The live bot added thermal/nuclear at the July 23 delivery round. Replay the deployed thermal policy with and without wind only from that date. Both replays start from the same pre-wind seed, replay the actual wind-only policy through July 22 to warm fuel and price state, and then keep the thermal rule common.

### HOLD v2rs-wind-post-rollout-july-refresh · Two matched books
- Original fuel-aware book, June 24–July 22 (29 days). Wind shadow €71,287.24 vs €66,089.83 without wind, +€5,197.41 total or +€179.22/day. The new dates since July 6 added €5,316.45. Official live PnL €72,930.49. FAIL, t 0.43 vs 1.70, and removing the five best dates flips the sign. Control `20261128T230539Z_dev_post_rollout_wind_shadow_812b7d`, wind `20261128T230558Z_dev_post_rollout_wind_shadow_cfaf2d`. The initial 13 period scores reproduce exactly.
- Current thermal/nuclear book, July 23–August 8 (17 matched days). Wind shadow €206,210.60 vs €201,012.77 without wind, +€5,197.83 total or +€305.75/day. Official live PnL €197,795.26. FAIL, t 0.29 vs 1.75. First half +€1,776.95/day, second half −€1,349.34/day. July 25 added €8,499.78 and August 8 lost €11,645.26. Control `20261128T230625Z_dev_thermal_rollout_wind_shadow_e50004`, wind `20261128T230736Z_dev_thermal_rollout_wind_shadow_009beb`. Both passed causality.
- The thermal replays use the current VM modules and the same simulated initial state at the July 23 switch. Treat the two results as separate comparisons. Shadow fills use observed clearing prices, so the actual live total is a separate measurement.

### HYPOTHESIS calm-hours-direct-settlement · Eval
- **Expected:** Fitting the quote center directly to realised settlement on past near-neutral hours should reduce settlement-price error and increase calm PnL versus the original two-sided quote center. Require positive calm PnL and a dev pass versus the incumbent fixed-side book before considering the mechanism further.
- **Protocol:** Keep the same near-neutral eligibility, two-sided width, sizing and June 5 training cutoff. Fit a ridge-regularised Huber correction to realised settlement minus the original day-ahead-plus-spread forecast, using the existing opening residual-load features and the two forecast levels. Set the Huber transition from the training median absolute deviation. Evaluate after July 26 if new opening briefs are available, otherwise use the previously inspected July 12–26 dev panel. Compare the old and new centers directly and against the one-sided incumbent. The prior perfect-settlement oracle supplies headroom. Scoring uses recorded fixed clearing prices.

### KILL calm-hours-direct-settlement (`20261128T231028Z_dev_calm_direct_settlement_5da3aa`)
- **21 later rounds, July 27–August 16:** Calibrated two-sided quotes added 256.711 calm MWh and €4,047.55 of calm PnL vs the incumbent single-sided book. The result was +€160.60 at 20 MW and +€3,886.95 at 60 MW. The old two-sided center lost €1,629.42 in calm hours. The new center's observed MAE rose from €60.09 to €61.29/MWh across the same 114 quoted hours. Full-book delta versus the incumbent was −€696.19/day, GATE[dev] FAIL, t −0.29 vs 1.72, NOISE. Versus the prior two-sided center it improved by €2,619.19/day with gate FAIL (t 0.99 vs 1.72, `20261128T231028Z_dev_calm_direct_settlement_ae7680`).
- **Earlier 15-round audit, July 12–26:** The calibrated center raised MAE from €47.85 to €49.39/MWh and worsened calm PnL versus the incumbent from −€1,045.04 to −€2,082.38. Whole-book improvement versus the incumbent was €12.81/day, GATE[dev] FAIL (`20261128T231031Z_dev_calm_direct_settlement_b435a2`). Flags-off comparisons were IDENTICAL and both fits passed causality.
- **Scope:** Fixed clearing prices. The later 60 MW shadow uses one order per side in both books although that game regime permits ten. The PnL signs flipped across the later sample halves and gains in settled calm hours did not compensate for losses elsewhere. Leave the rule off.
- **Reproduce:** Set `SF_CALM_SETTLEMENT_FRESH=1` and `SF_SWARM_LIVE=data/market_index/calm-opening-through-2025-08-16.json` (SHA-256 `76e8be53cb4c4378876be3f5f1e7faf24765889035d6a573ae1cedba03361757`). Run `python -m research.scripts.calm_two_sided_eval eval --problem market_live --strategy research.scripts.calm_two_sided_eval:CalibratedQuoteCenter --params '{"direct_settlement":true}' --baseline 20261128T231013Z_dev_calm_two_sided_quotes_9c7e6b`. For the earlier audit set `SF_CALM_QUIET_FRESH=1` instead and load the snapshot through July 26.

### HYPOTHESIS nuclear-fill-aware-limits · Explore
- **Expected:** The nuclear day-ahead forecast improves the choice between nearby bid limits on exposed hours while the upstream nuclear spread overlay keeps side and size fixed. It should improve PnL relative to both unchanged orders and the same fill rule with the original day-ahead forecast.
- **Protocol:** Use the matched 20 MW archive dev replay and the upstream spread overlay as the parent. On hours with gate-known nuclear merit-order exposure, compare the original limit with limits €5/MWh tighter and looser. Replay joint day-ahead and spread errors from submitted same-side exposed hours in the prior 90 calendar days, using only deliveries settled by the gate. Use 24 prior hours and 10 distinct settled days as the minimum and require positive estimated gain after one day-clustered standard error. Estimate day-ahead impact with the archived taker-order price move scaled to current volume and charge modelled realised self-impact. First establish exact ex-post headroom at the same three limits. Ablate the fill rule and the nuclear forecast. Decompose observed PnL by extra fills, avoided fills and clearing-price changes with unchanged fill.

### KILL nuclear-fill-aware-limits (`20261128T231123Z_dev_nuclear_fill_execution_e2b227`)
- **Headroom:** On the 549-day 20 MW dev archive, ex-post choice among the same three limits added €337.75/day (t 6.40, bootstrap p5 +€246.76/day). Extra profitable fills contributed €186.09/day and avoided losses contributed €151.66/day. Upstream-only base `20261128T230837Z_dev_nuclear_fill_execution_44aee6`; oracle `20261128T230937Z_dev_perfect_nuclear_fill_choice_a7d6dc`.
- **Causal results:** The existing forecast with the fill rule gained €12.24/day vs unchanged upstream bids (FAIL, NOISE, t 0.71, `20261128T231030Z_dev_nuclear_fill_execution_c2399d`). The nuclear forecast with the same rule gained €27.34/day vs unchanged bids (FAIL, NOISE, t 1.28, `20261128T231101Z_dev_nuclear_fill_execution_d5fdfa`). The direct comparison added €15.10/day over the existing-forecast rule (FAIL, NOISE, t 1.26 vs 1.65, bootstrap p5 −€3.88/day). It passed causality and matched its ablation PnL. Both flags off were IDENTICAL to the waterfall base (`20261128T230954Z_dev_nuclear_fill_execution_efc8c7`), and swapping the forecast with the rule off was IDENTICAL (`20261128T231059Z_dev_nuclear_fill_execution_20df60`).
- **Fill attribution:** Relative to unchanged bids, the nuclear rule added €44.02/day in profitable extra fills and avoided €51.95/day of losses. It also added €32.81/day in losing fills and missed €35.82/day of profits. Relative to the rule using the existing forecast, the largest incremental component was €8.74/day in additional avoided losses. Removing the five best days erased the gains against both controls. The nuclear rule lost €5.13/day against unchanged bids in the second half.
- **Decision:** Keep upstream spread-overlay orders and leave this limit adjustment off. The result applies to the fixed nearby limits and empirical clearing-and-spread-error rule. The scorer re-clears the original auction curves; the gate-time rule uses a scaled taker-impact approximation. No live rollout.
- **Reproduce:** Run `python -m research.scripts.nuclear_comparison ablate --problem market_archive_nuclear_fill_20 --strategy research.scripts.nuclear_fill_eval:NuclearFillExecution --flags fill_rule,nuclear_fill_forecast`. Direct confirmation uses both flags and the existing-forecast fill rule as the baseline.

### HYPOTHESIS nuclear-day-ahead-forecast-integration · Verification
- **Expected:** Extracting the accepted day-ahead price model into a forecast-only entry point preserves its prior archive dev results. Captured inputs should use the latest eligible nuclear notice, and forecasts should ignore market outcomes released after the gate.
- **Protocol:** Reuse the fitted model in both the existing research replay and the read-only forecast command. Keep the block calibration frozen at the original forecast evaluation boundary. Compare the enabled and disabled replay paths against their original saved runs. Verify the command on an archived day and on a gate brief with and without valid outage inputs.

### KEEP nuclear-day-ahead-forecast-integration · Forecast-only entry point
- **Got:** The extracted model preserved the accepted archive forecast exactly at harness scoring precision. Enabled run `20261128T231650Z_dev_nuclear_merit_forecast_2ad36a` was IDENTICAL to the accepted `20261128T224805Z_dev_nuclear_merit_forecast_16819e`. Disabled run `20261128T231650Z_dev_nuclear_merit_forecast_29772d` was IDENTICAL to `20261128T224703Z_dev_nuclear_merit_forecast_d27850`. Both passed causality. The original forecast gate remains the acceptance evidence.
- **Verification:** The public command returned complete hourly CSV for an archived date. The public API matched both replay forecasts on the first dev gate to floating-point precision. A captured-brief fixture ignored a later notice revision and an unsettled spread and reported a missing outage feed.
- **Scope:** The reusable model and command are in `bot/nuclear_day_ahead.py`. The command accepts an archived delivery date or a captured gate brief with prior settled spreads. The bid policy and live service were outside this integration.
