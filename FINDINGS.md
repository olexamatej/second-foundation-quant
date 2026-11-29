# FINDINGS.md — 180 MW Endgame Log

Append-only decision log for the 180 MW phase and clean-slate `v3` workstreams.
- Current live snapshot & dead-end summary: [STATE.md](STATE.md)
- Full 20 MW & 60 MW archive (2026-11-28 .. 2026-11-29 02:00 UTC): [docs/FINDINGS_ARCHIVE.md](docs/FINDINGS_ARCHIVE.md)

---

### HYPOTHESIS solar-generation-provider-shape-replay · provider 4 timing beyond the native solar head
- Freeze the 74 full-feed dev delivery dates 2026-02-10 through 2026-04-24. Preserve the native projected solar daily MWh and opening daylight support. Use one convex move from native timing toward provider 4's normalized hourly shape. Fit its single coefficient by physical least squares on settled 2025-08-01 through 2026-02-07 live days whose complete releases predate the first scored open capture. Map the zero-sum MW change through the native fitted solar-to-spread coefficient at the book. No PnL-based tuning.
- Compare the exact realised timing oracle with native first. Require at least 5% of native-to-perfect-actions headroom. Causal continuation requires flag-off parity, positive physical shape improvement on the scored period and a paired dev PASS. Expected gain is one paired MDE, concentrated in daylight hours when provider 4 departs from the native timing. FAIL or NOISE kills this mapping. A PASS still needs curve and capacity validation.

### KILL solar-generation-provider-shape-replay · small physical gain, fragile trading
- Matched 74 full-feed 60 MW days, 2026-02-10..04-24, fingerprint `53d88d64d2a7768b`. Native `20261129T022506Z_dev_bot_active_313e06`, off `20261129T022638Z_dev_solar_provider4_shape_c9554f` [IDENTICAL], on `20261129T022637Z_dev_solar_provider4_shape_1f351a` +€599.14/day, t 1.39 vs 1.67, GATE[dev] FAIL / NOISE, MDE €1,070.91/day. Three positive months, but ex-top-5 −€77.75/day. Daylight drove all Δ, with €37,194 of the €44,337 total in retrospective wind-shortfall hours.
- The weight fitted on 163 prior released days reduced normalized shape RMSE from 983.72 to 968.08 MW. Perfect timing `20261129T022508Z_dev_solar_provider4_shape_oracle_337c57` gained +€7,978.08/day, captured 13.2% of headroom and retained +€5,503.38/day ex-top-5. Leave this flag off. With two failed solar overlay gates, move to Explore and compare a distinct model of current-day solar residuals. [Protocol and evidence](research/_archive/solar_generation_forensics/provider_timing_replay.md).

### HYPOTHESIS · round2-saturday-weak-buy-no-extra

Remove only v2rs's aggressive tranche offset when the product is Saturday UTC and the spread forecast is strictly between zero and WEAK_S. Expect about one paired MDE of PnL from avoiding adverse Saturday buy fills. Run the fixed rule against the pinned current-source H13 proxy, with earlier Round 2 outcomes for attribution and a subsequent chronological window for the paired dev gate. Preregistered in `research/round2_saturday/README.md`.

### KILL · round2-saturday-weak-buy-no-extra

The frozen H13 proxy comparison `20261129T022406Z_dev_round2_saturday_weak_buy_f733af` versus `20261129T022222Z_dev_round2_transfer_incumbent_903387` returned `GATE[dev]: FAIL` / `NOISE` on 17 fresh days, including two Saturdays. The change cost €28.25 total, or €1.66 per day, with t −1.08 versus 1.75 required. The parity, target-only limit change, and prefix checks passed. Kill the flag for this H13 parent.

### HYPOTHESIS · round2-saturday-weak-buy-no-extra-hb14

Transfer the identical frozen flag to the newly published HB14 selector in `1b2ef60`. The per-UTC-hour DA bias changes the limits at which the same weak buying signal can fill, so the effect could differ from the H13 result. Run once against unpatched HB14 on the same pinned capture, with exact flag-off parity and the same target-only checks. Expect about one paired MDE if the original hypothesis transfers. Treat the viewed panel as a portability check. The preregistered outcome is KILL on FAIL or NOISE, or HOLD for untouched evidence on a PASS with Saturday-only gain.

### KILL · round2-saturday-weak-buy-no-extra-hb14

On the same 17-day portability panel, `20261129T022700Z_dev_round2_saturday_weak_buy_afae4b` versus the unpatched HB14 `20261129T022546Z_dev_round2_transfer_incumbent_b2a477` returned `GATE[dev]: FAIL` / `NOISE`. Δ was −€1.66/day and −€28.25 total, with t −1.08 versus 1.75 required. Flag-off books and scores were identical. The as-of capture did not contain a Saturday weak-buy order jointly exposed to HB14's hourly correction. Kill the fixed transfer on the available evidence, with the interacting regime still unmeasured.

### HYPOTHESIS · r2-official-coverage
Rerun the three frozen clean-room designs from the first Round 2 opening across the entire pinned 60 MW window. Use the original gate briefs, the official product-end release rule and settlement receipts or verified team books. The previous captured subset disproportionately sampled September and October. The wider panel can change the paired estimate in either direction; the original dev gate and t ≥ 2.5 advancement requirement stand.

### KILL · r2-official-coverage
Against the actual team on all 393 consecutive official 60 MW days, fundamentals gained −€222/day (t −0.11, 20261129T022854Z_dev_r2_new_fundamentals_d96b3b), online regime matching −€1,587/day (t −0.72, 20261129T022921Z_dev_r2_new_online_d49484), and the empirical distribution −€2,078/day (t −0.98, 20261129T022858Z_dev_r2_new_distribution_175f4b). All three returned GATE[dev] FAIL / NOISE vs receipt and final-book reference 20261129T022850Z_dev_r2_team_receipts_5466d5. The fundamentals gain on the earlier 78 dates is outweighed by −€1,019/day on the other 315. See research/round2_official/README.md for coverage, validation and replay instructions.
### HYPOTHESIS solar-delivery-energy-ridge · current-day provider runs directly predict the daily solar miss
- Explore a train-only daily-energy head against the pinned full-feed 60 MW selector. Use the native solar daily MWh, installed capacity, the four opening provider totals, and each provider's change from its 9-hour vintage to opening. Fit the relative daily native miss with weighted ridge on the verified 2025-08-01..2026-02-07 live labels, choosing regularization only by chronological training folds. Preserve the native hourly shape. Apply one day-level correction using the native solar price sensitivity at book creation. Same 74 dev dates 2026-02-10..04-24 for mechanism comparability, no select or holdout. Aim for one paired MDE in daylight.
- Require at least 5% native-to-perfect-actions headroom for perfect daily energy, lower daily MWh RMSE than both native and a train-only constant relative bias, flag-off parity, and green dev gate before considering the model. FAIL or NOISE kills this specification. A PASS still needs independent data and the live re-clearing rules.

### KILL solar-delivery-energy-ridge · physical improvement, fragile trading
- Same 74 full-feed observed-price 60 MW days, 2026-02-10..04-24, now on the pinned HB14 selector. Native `20261129T023105Z_dev_bot_active_89dd30`, off `20261129T023252Z_dev_solar_daily_energy_ridge_18c3cc` [IDENTICAL], on `20261129T023255Z_dev_solar_daily_energy_ridge_b31671` +€1,507.96/day, t 1.50 vs 1.67, GATE[dev] FAIL / NOISE. Two positive months, one negative. Top five days contributed 131% of net gain; ex-top-5 −€502.40/day.
- Train-only ridge on 163 matched days reduced daily energy RMSE to 20,026 MWh vs 20,507 native and 20,467 constant bias. Perfect daily energy `20261129T023109Z_dev_solar_daily_energy_oracle_6796ed` +€9,457.64/day, 16.4% of headroom, ex-top-5 +€4,013.14/day. All four match fingerprint `810285c218975423`. Leave the flag off. Further assessment needs a frozen model on independent delivery dates before more changes to this panel. [Protocol and evidence](research/_archive/solar_generation_forensics/delivery_energy_replay.md).
### KILL r2-mirror-latest · no tested overlay improved the latest complete R2 block (dev)
- **Scope:** user-selected latest 62 complete live days, 2026-05-23..2026-07-23, 60 MW; no other test window. Fresh current `bot.strategy` control `20261129T021016Z_dev_bot_active_cbc6fc`: total 462,879.19 EUR, 7,465.79 EUR/day. Explicit flags-off parity `20261129T021428Z_dev_r2_mirror_69184d`: `[IDENTICAL]`. New adapter `sf_harness/strategies/r2_mirror.py`; production bot unchanged.
- **Load/solar anomaly:** c=3 `20261129T021334Z_dev_r2_mirror_d9df0e`, GATE[dev] FAIL, raw Δ **−33.37 EUR/day**, t=−0.53 vs 1.67, NOISE; c=6 `20261129T021336Z_dev_r2_mirror_64481c`, GATE FAIL, Δ **+10.72 EUR/day**, t=0.20, NOISE. Neither is a win. Each changed only 2/62 days and neither flipped an hour's side; they do not test the mirror mechanism as intended. Excluding each arm's best five paired deltas makes both negative (−58.45 and −32.86 EUR/day).
- **Inactive, not evidence against the signals:** weak cap 15 MW `20261129T021341Z_dev_r2_mirror_a66210`, conflict cap 15 MW `20261129T021447Z_dev_r2_mirror_8a9396`, conflict shift 3 EUR/MWh `20261129T021449Z_dev_r2_mirror_62b107`: all `[IDENTICAL]`. With K_REAL=0.0195 and 60 MW cap, size reduction requires |Ŝ|<1.17 EUR/MWh (weak cap's additional threshold <0.585), almost never met. The trailing runs showed no exposure; without readable worker-side activity diagnostics this is an inert test, not a rejection of trailing direction.
- **Technical retries only:** first trailing jobs failed with `KeyError: gate_utc`; fixed to the actual brief field `simulated_gate_at` and rerun. No score was reported for failed jobs. A soft3 diagnostic with a worker-local log was also `[IDENTICAL]` (`20261129T021919Z_dev_r2_mirror_1f2cc9`), but its `/tmp` log is not hub-readable; temporary debug code removed.
- **Why / next:** no KEEP, no production or select action. The later `research/dayside_SYNTHESIS.md` independently reports 91% of live hours at the 60 MW cap and prior day-direction/load-solar/trailing families dead. Do not retune these parameters on this now-inspected block. Any fundamentally different disagreement-sizing rule needs a new hypothesis and an untouched evaluation window.

### HYPOTHESIS r2-full-ex-ante-variants · six independent 60 MW overlays
- **Scope:** user requested several new variants evaluated on R2 via MetaCentrum. Dev only: `market_full`, 2025-07-31 through 2026-07-28 inclusive (`--stop 2026-07-29`). This is the current bot replayed on gate captures, not a replay of historical deployed production PnL or rival orders. Baseline `20261129T022024Z_dev_bot_active_4658a3`: 335 complete 60 MW days, no archive days; the 28-day 20 MW November phase is absent. Public rival regimes are used only for post-hoc attribution, never as features.
- **Common control:** `sf_harness/strategies/r2_variants.py`, every flag independent and all defaults delegate directly to `live_bots:active`. Only gate-known outlooks and settled products ended by gate may change `s_hat` or DA limits. Current night/cap/price constraints remain. All-off must be IDENTICAL to the baseline. Each arm has exactly one non-default parameter.
- **Frozen arms:** (1) `buy_shrink=0.5`: halve positive `s_hat`, reducing buy side and size without changing sells. Motivation: current replay/public R2 buy-side weakness. (2) `conflict_cap=15`: cap each book at 15 MW only when mean corrected `s_hat` and mean settled spread of complete D-2..D-4 have opposite signs. Motivation: downside protection on forecast/recent-market conflict. (3) `risk_shrink=0.5`: scale all `s_hat` by `1/(1+0.5*MAE14/20)`, MAE14 an exponential-weighted mean of daily absolute `spread - stored v2r s_hat` residuals over complete days up to D-2. Motivation: shrink under recent forecast uncertainty. (4) `hourly_da=1`: replace the scalar 7d DA-Dhat limit shift with trailing 14d per-UTC-hour DA-Dhat means, minimum 7 observed days/hour, fallback to incumbent scalar bias. Motivation: execution/profile rather than direction. (5) `anom_c=3`: add 3*clip(load anomaly/1500 - solar anomaly/500,-2,2) from same-weekday D-7,D-14 gate outlooks to all `s_hat`. Motivation: gate-known fundamentals. (6) `size_k=0.04`: sizing-only slope q=min(cap,|s_hat|/(2*0.04)), unchanged rung spacing and limit aggression. Motivation: less exposure at weak/moderate forecast edge. Fixed-price eval sizing is diagnostic, not live-impact proof.
- **Decision rule:** run all-off and all six exactly once against the identical baseline. Read actual summary GATE[dev]/VERDICT. Clean PASS with no WORSE/NOISE and ex-top-5 positive is KEEP as a research candidate only; NOISE/WORSE = KILL; other binding failure = HOLD/diagnose. No grid search on this selection window, no select/holdout, no production deployment. Multiple arms make the full R2 panel exploratory even when individual t passes. Report daily mean delta, ex-top-5, positive/negative months, and post-hoc buy/sell/mixed attribution from downloaded artifacts. Sizing also requires the separately prescribed live curve re-clear before any live decision.

### HYPOTHESIS r2-sign-guard-k1 · bounded structural-disagreement exposure (dev)
- **Scope:** original 60 MW R2 only, `--dataset full --start 2025-07-31 --stop 2025-10-01` (62 delivery days), against a fresh `live_bots:active` = `bot/strategy.py` control on MetaCentrum. No production edit, select, holdout, or later-window selection. Five initial submissions failed before evaluation with `ModuleNotFoundError`; they produced no runs or performance evidence and are infrastructure retries, not experiment results.
- **Mechanism:** independently of the killed online refits, shrink only hours where v2's structural imbalance contribution opposes the final corrected Ŝ, and only when the pooled sign-aligned settled spread on those same disagreeing hours over complete D-2..D-29 is below 1.8 EUR/MWh. The 28-day window, 30-observation minimum and 60 MW half-size break-even are fixed from `research/sf_conf_size`; no parameters are fitted on R2. Only complete days with at least 20 settled and gate-recorded hours enter; D-1 partial morning is excluded. Actual active night-off hours are excluded from trailing calibration.
- **Frozen arms:** one independent default-off boolean per arm in `sf_harness/strategies/r2_sign_guard.py`. `k1_1` scales exposed original orders to 50%; `k1_2` to 0%; `k1_3` to 75%; `k1_4` removes the original side and opens 25% on the opposite side, with prices mirrored around the actual D̂-plus-bias anchor. No arm increases gross volume, changes unexposed orders, or relaxes game caps. No disagreement/uncertainty feature sweep and no online refit.
- **Expected:** at least +1 paired MDE for a shrink arm if structural disagreement plus a realized below-break-even regime identifies avoidable wrong-side exposure; k1.4 is a deliberately weaker-prior risk probe, not a deployment candidate. An inert result without worker diagnostics is not evidence against the mechanism.
- **Protocol and decision rule:** first verify flags-off `[IDENTICAL]`, then evaluate each enabled arm once against the exact-window active baseline with causality enabled. Read the actual `GATE[dev]` and `VERDICT:` lines. Clean PASS without WORSE/NOISE = KEEP as a research candidate only; NOISE/WORSE = KILL for that arm and trigger; binding failure without a verdict = HOLD/diagnose. Report altered hours, wrong-side hours and wrong-side loss from downloaded artifacts, paired daily Δ, t, ex-top-5, positive/negative months and worst-day/tail change. Observed-price replay is not self-impact evidence: no KEEP authorizes deployment or select; any candidate would still need fresh curve re-clearing at K=0.0087/0.02/0.028 and a nonnegative history sign check.

### HYPOTHESIS wind-augmented-r2 · current native wind ridge + four gate-known shape features (dev)
- **Scope:** user requested a non-deployed wind upgrade over the latest pulled current `bot.strategy`, compared only on the latest complete 62 live days 2026-05-23..2026-07-23 (`market_full --stop 2026-07-24`) against a fresh active baseline. Production selector untouched.
- **Mechanic:** `sf_harness/strategies/wind_augmented.py` refits only the wind imbalance ridge, adding provider range, range × DA capacity factor, centered hourly DA ramp, and ramp × capacity factor. Inputs are historical gate-frame or current opening outlook; no research prediction vector, settlement, or live realised wind labels enter prediction. Other imbalance heads, c, final ridge, DA ridge, drift and execution are current. Default off = exact active.
- **Why this instead of published research heads:** the timing research's stored native/prediction inputs were subsequently found panel-fitted; the raw forecast-realised join also has a left-shifted quarter-hour issue. Those MW claims are not used as validation. Quarter-ramp fit was WORSE in its full report. This test uses only the actual bot's causal archive fit and price settlement scorer.
- **Decision:** flags-off `[IDENTICAL]` required. Candidate needs GATE[dev] PASS without WORSE/NOISE; otherwise KILL/HOLD per gate. Report raw paired Δ, t/req, altered days/side flips and ex-top5. No deploy or select from this one inspected block.
### HOLD r2-full-ex-ante-variants · measurement correction before risk re-run
- The six summaries are final for the frozen first batch; no candidate passed. The risk arm was `[IDENTICAL]` because the replay patches `_v2rb_core._seed` to empty and this overlay's store was never populated; it is not evidence of no effect.
- Correct the risk arm to record raw v2r forecasts at their own gates, then join their settled residuals on later gates. Print activation-day/store counts. Re-run only this mechanism under the original frozen `risk_shrink=0.5`, same baseline and scope; still one predeclared arm, not a new tuning grid.
### HOLD r2-full-ex-ante-variants · risk activation diagnostic failure
- Fixed-risk job d087b015e4ab4aa0b24b513054619db7 failed before producing a summary: `UnboundLocalError: cannot access local variable 'risk_days'`. Declare the activation counter nonlocal and make its print conditional on an actually active arm; rerun the same frozen arm, no parameter changes.

### KILL r2-sign-guard-k1 · exact R2 structural-disagreement arms (dev)
- **Control:** `20261129T022455Z_dev_bot_active_1245b7`, `bot_active`, 62 days (2025-07-31..2025-09-30), 60 MW, mean **1458.720440 EUR/day**, total **90440.667292 EUR**, data fingerprint `07403c8705a09620`, causality checked. All downloaded candidate summaries have the same periods/fingerprint and `causality_checked=true`.
- **Parity:** `20261129T022757Z_dev_r2_sign_guard_708806`, all four flags false, mean 1458.720440. `GATE[dev]: n/a [IDENTICAL] | raw_Δ=+0.0000 | trimmed_Δ=+0.0000 | boot_p5=+0.0000 | risk_adj_Δ=+0.0000`; `VERDICT: t=0.00 vs req=1.67 | shrink_Δ=+0.0000 (tried #1) | MDE=0.0000`. Base path is clean.
- **k1.1 / 50%:** `20261129T022812Z_dev_r2_sign_guard_d3e18b`, mean **1019.264043**, Δ **−439.456397 EUR/day**, total Δ −27246.2966. `GATE[dev]: FAIL | trimmed_Δ=−35.6852 | boot_p5=−992.6047 | risk_adj_Δ=−262.8263`; `VERDICT: t=−1.54 vs req=1.67 | shrink_Δ=−439.4564 | MDE=711.6251 <- NOISE`. Diagnose: ex-top-5 −633.7728, first/second half −133.8502/−745.0626, 6 positive/10 negative changed days; July/August/September Δ +3300.34/−7037.90/−23508.73 (1 positive, 2 negative months). Worst day and CVaR10 unchanged at −84710.31/−45742.01.
- **k1.2 / flat:** `20261129T022759Z_dev_r2_sign_guard_a32bc0`, mean **579.799748**, Δ **−878.920692**, total Δ −54493.0829. `GATE[dev]: FAIL | trimmed_Δ=−71.3649 | boot_p5=−1985.2233 | risk_adj_Δ=−611.8212`; `VERDICT: t=−1.54 vs req=1.67 | shrink_Δ=−878.9207 | MDE=1423.2377 <- NOISE`. Ex-top-5 −1267.5394; 6/10 changed days positive/negative; months 1 positive/2 negative; tail unchanged.
- **k1.3 / 75%:** `20261129T022814Z_dev_r2_sign_guard_172c25`, mean **1238.991299**, Δ **−219.729141**, total Δ −13623.2067. `GATE[dev]: FAIL | trimmed_Δ=−17.8479 | boot_p5=−496.3154 | risk_adj_Δ=−120.8337`; `VERDICT: t=−1.54 vs req=1.67 | shrink_Δ=−219.7291 | MDE=355.8163 <- NOISE`. Ex-top-5 −316.8904; 6/10 changed days positive/negative; months 1 positive/2 negative; tail unchanged.
- **k1.4 / opposite 25%:** `20261129T022812Z_dev_r2_sign_guard_f3c0a3`, mean **386.890779**, Δ **−1071.829661**, total Δ −66453.4390. `GATE[dev]: FAIL | trimmed_Δ=−164.6819 | boot_p5=−2233.2226 | risk_adj_Δ=−790.6051`; `VERDICT: t=−1.78 vs req=1.67 | shrink_Δ=−1071.8297 | MDE=1495.1248 <- WORSE`. Ex-top-5 −1467.0495; 4/14 changed days positive/negative; months 1 positive/2 negative; tail unchanged.
- **Why:** the guard really fired: each shrink arm changed the same 47 hours on 16 scored days. It reduced baseline wrong-side PnL only by 2680.03 EUR for k1.1 (5360.67 for flat), while sacrificing far more PnL on aligned hours. The failure is concentrated in September and on large winning days (2025-09-03/05/08 and 2025-08-27), not a scorer/fingerprint/causality error. Baseline artifacts contain 393 realized wrong-side hours out of 687 exposed, wrong-side PnL −385202.41 EUR, so structural disagreement did not isolate the expensive wrong-side subset. Tail/CVaR10 stayed unchanged because the guard did not touch the worst days. These are observed-price outcomes, not self-impact clearance.
- **Decision / next:** KILL k1.1–k1.3 under this exact trigger and 28-day calibration; KILL k1.4 decisively. Do not deploy, select, or tune factors/thresholds on this R2 window. The negative monotone dose response rejects the premise that this disagreement regime predicts net negative edge on R2. Any next hypothesis must change the regime/signal structurally, not try intermediate shrink values.
### KILL r2-full-ex-ante-variants · six structural overlays fail on the 335-day R2 60 MW replay
- **Measurement:** all candidates share baseline fingerprint `7a67d0450169fb89`, causal-ok, 335 days, baseline mean 2529.008703 EUR/day and total 847217.915661 EUR. Flags-off `20261129T022357Z_dev_r2_variants_46129a` `[IDENTICAL]`. First invalid risk run `20261129T022624Z_dev_r2_variants_87266e` also `[IDENTICAL]` but inactive store; corrected run records raw v2r at each gate, activates 724 replay days, trailing store 17952 hours. Job d087b015e4ab4aa0b24b513054619db7 failed only on activation counter, fixed without score. No candidate has a clean gate; all VERDICT lines are NOISE, t required 1.649429. Figures below from each run's own summary; posthoc public regime joins use downloaded artifacts, never strategy features.
- **Buy shrink 0.5:** `20261129T022622Z_dev_r2_variants_c1ca03`, mean 2514.767595, Δ −14.241109 EUR/day, t −0.244736, total Δ −4770.77; ex-top5 −70.23; 2 positive/5 negative changed months; 8/335 changed days. Posthoc buy/sell/mixed Δ/day −302.0/+265.7/−8.6. KILL: blanket buy shrink forfeits buy PnL and only helps a few sell days.
- **Conflict cap 15 MW:** `20261129T022630Z_dev_r2_variants_2007a6`, mean 2586.984922, Δ +57.976218, t 0.374532, bootstrap p5 −132.962301, total Δ +19422.03; ex-top5 −138.5904; 3 positive/2 negative changed months; 6/335 days. Posthoc buy/sell/mixed +612.7/−322.7/−7.7; risk_adj +166.90, paired_tail +1062.88. `diagnose` exact: `FRAGILE: gain lives in 5 days`, top5 335% of net gain; `UNSTABLE: sign flips over time`, first/second half −132.5622/+249.6556. KILL: positive mean is not robust and damages sell days.
- **Hourly DA 14d:** `20261129T022630Z_dev_r2_variants_e9085d`, mean 2451.168715, Δ −77.839989, t −0.729564, total Δ −26076.40; ex-top5 −173.13; 3 positive/5 negative months; 12 days; buy/sell/mixed −82.3/−437.4/+47.8; risk_adj −86.31, tail −127.08. KILL: replacing incumbent scalar limit bias with trailing hourly DA error hurts, primarily sell.
- **Load/solar anomaly c=3:** `20261129T022628Z_dev_r2_variants_276b65`, mean 2558.768489, Δ +29.759785, t 0.457055, bootstrap p5 −73.049442, total Δ +9969.53; ex-top5 −65.4208; 4/4 months; 12 days; buy/sell/mixed +323.7/−29.1/−54.4; risk_adj −17.95, tail −242.25. `diagnose`: FRAGILE, top5 317%; UNSTABLE halves −24.3478/+84.1913. KILL: positive raw mean not robust and worsens risk.
- **Size K 0.04:** `20261129T022629Z_dev_r2_variants_16131b`, mean 2512.624777, Δ −16.383927, t −0.618299, total Δ −5489; ex-top5 −38.10; 4/2 months; 8 days; buy/sell/mixed −31.6/−75.2/+9.3; risk_adj +8.17, tail +22.13. KILL: smaller slope reduces both mean and sell performance. Observed-price sizing only; no live self-impact conclusion beyond this replay.
- **Residual MAE risk shrink 0.5 (valid corrected arm):** `20261129T023450Z_dev_r2_variants_0d8c2f`, mean 2445.280353, Δ −83.728350, t −0.832964, bootstrap p5 −211.3579, total Δ −28048.997; ex-top5 −178.1768; 2/6 months; 12 days; buy/sell/mixed −4.2/−441.3/+11.4; risk_adj −110.55, tail −218.76. Halves −45.7327/−121.9515. KILL: shrinking after larger past forecast errors loses in both halves, primarily sell. Premise rejected for this exact risk proxy; do not retry parameter grids on this inspected window.
- **Next:** no KEEP, select, holdout or deployment. This batch shows naive day-level guards and residual shrink are not the buy-side solution; do not tune thresholds on R2. A structurally different hypothesis needs a fresh, pre-registered signal and independent evidence.

### HYPOTHESIS · round2-saturday-hb14-full-window

Run the frozen HB14 Saturday weak-buy flag across the full eligible captured Round 2 panel under the same gate-time release rules. The original hypothesis expects about one paired MDE from skipping adverse Saturday buy fills. Count the affected fills and effective HB14 overlap. Audit the larger official and logged curve sources and re-clear matched inputs where available. The expanded and reconstructed panels are diagnostics and leave the earlier prospective result intact.

### HOLD · round2-saturday-hb14-full-window

The 193-day strict capture run `20261129T023401Z_dev_round2_saturday_weak_buy_9eaa87` lost €5.62/day. The 424-day organizer-clock run `20261129T023700Z_dev_round2_saturday_weak_buy_e72261` gained €45.21/day. Both read `FAIL / NOISE`. The wider panel had 61 Saturdays and 265 eligible weak buys with effective HB14 correction. Exact flag-off parity and the target-only and prefix audits passed.

Paired re-clear `20261129T024103Z_dev_round2_saturday_weak_buy_7640a9` against `20261129T024044Z_dev_round2_saturday_weak_buy_9cbf64` gained €407.80 per scored Saturday at 0.02 EUR/MWh per MW. `GATE[dev]: PASS`, t 1.75 versus 1.67 required, bootstrap p5 €46.36. The gain was positive at all three impact coefficients. The 59 Saturdays contain 848 validated hours. The top five supplied 94% of net gain and dropping them leaves €27.72 per scored Saturday. HOLD the observed-window mechanism for untouched confirmation. The 17-day result and its decision scope are unchanged.
### HYPOTHESIS wind-ramp6-r2-full · causal six-hour wind trajectory in the native ridge (dev)
- **Scope:** finish the audit's strongest unused gate-known feature as a separate experiment, without changing `bot/` or the concurrent `wind_augmented` writer. Fresh `live_bots:active` control and all candidate runs use `market_full`, delivery dates 2025-07-31 through 2026-09-21 (`--stop 2026-09-22`), dev only, 60 MW. This covers the available settled R2 interval; incomplete 2026-09-22 is excluded. The signal was found in an exploratory full-R2 correlation screen, so this remains selection-window evidence and never authorizes deployment/select by itself.
- **Mechanism:** `sf_harness/strategies/wind_ramp6.py` refits only the native wind imbalance ridge with two additional columns: current DA-blend wind minus its value six hours earlier, and that ramp times DA wind capacity factor. The six lagged hourly values are in the same opening outlook; first six UTC hours use zero and are already excluded by the production night rule. All other structural heads, final ridge, drift, DA forecast and execution stay identical. One boolean `wind_ramp6`, default false, must reproduce active exactly. This is distinct from the concurrent provider-range/one-hour-ramp experiment and from the previously killed 1h ramp overlay.
- **Expected:** at least +1 paired MDE if six-hour wind trajectory adds directional information beyond same-hour provider deviations; expected benefit primarily on high-ramp hours, without a blanket wind-side flip or abstention.
- **Protocol / decision:** run fresh baseline, flags-off parity and exactly one enabled arm on the same window and bundle. Require `[IDENTICAL]` for off, then read actual `GATE[dev]` / `VERDICT` and `diagnose`. Clean PASS without WORSE/NOISE, ex-top-5 positive, with gains in high-ramp hours = KEEP as a research candidate only. WORSE or NOISE = KILL this exact specification; other gate failure = HOLD. Report raw Δ, t/req, ex-top-5, month signs and changed-day/tail attribution. No parameter sweep, no production edit, no select/holdout. Any later live auction decision still requires independent fresh paired data and the prescribed curve re-clear at K=0.0087/0.02/0.028.

### KILL: wind-augmented-r2 — 2026-11-29 (Eval/Explore)

Pinned code comparison: all current model code from `c196b8a` (the β=0.10 current
when this pair was submitted) plus only this new experiment. The first pre-pin pair
against the older QMAX current is superseded and is not evidence about this current.

- **Off parity:** `20261129T024328Z_dev_wind_augmented_55cc7d` = **IDENTICAL** to fresh
  current `20261129T024014Z_dev_bot_active_5e7256`, total **+354,693.01 €**, mean
  **+5,720.86 €/day**, n=62, `[causal-ok]`.
- **Wind-on:** `20261129T024327Z_dev_wind_augmented_e9e279`, total **+382,327.92 €**, mean
  **+6,166.58 €/day**, raw Δ **+445.72 €/day**. **`GATE[dev]: FAIL`**, `t=0.20`,
  `req=1.67`, **NOISE**; boot_p5 −3,753.43, risk-adjusted Δ −4,729.59, tail Δ
  −14,451.91. Same 62-day window/fingerprint and `[causal-ok]`.
- **Diagnostics:** changed 849 hours/62 days, flipped 39 hours/20 days. Flipped days
  contributed +82,132 €; non-flipped days −54,497 €. Ex-top-5-days Δ **−126,588 €**
  (**−2,220.84 €/day**). May −57,128 €, June +37,597 €, July +47,166 €.
  Mean absolute hourly energy rose from 17.38 to 27.95 MWh, so raw gain came with much
  more exposure; it is not evidence of a better wind forecast.

**Decision: KILL; no deploy and no select.** The preregistered dev gate failed, the
mean gain is noise, and tail/risk and leave-top-five diagnostics are adverse. This is
one combined four-feature test, not attribution to any individual feature. Keep the
isolated adapter with its flag off for reproduction only. Do not reuse the leaked
research wind panels/vectors as a candidate. Production `bot/strategy.py` unchanged.

### HYPOTHESIS solar-delivery-energy-frozen-later · variance and independent delivery-date replay
- Freeze the daily solar ridge's original fit and HB14 book. Compare physical forecast standard deviation, error standard deviation, RMSE and absolute-error p90. Compare paired daily PnL variance, downside RMS, worst-decile mean, monthly signs and ex-top-five. Do not infer equal risk from lower RMSE, or from an inconclusive variance ratio.
- Later dev window 2026-04-25..06-24, no select or holdout. Require captured current opening briefs, released settlements, archived provider vintages whose latest run matches the captured opening, at least 14 complete matched days, and the original fit fingerprint. Preserve full forecast/outage feed handling. Use the same 5% oracle headroom, improved physical score against both controls, flag-off parity and marginal dev gate. The 74 earlier dates are a frozen-fit and calibration check, not new evidence. No change to live orders.

### KILL solar-delivery-energy-frozen-later · forecast benefit replicated, trading did not
- Same exact 163-day fit `39f7f7cf11d8`; 61 later verified full-feed days 2026-04-25..06-24 at recorded prices and actual 60 MW. Native `20261129T024616Z_dev_bot_active_9a6dc5`; off `20261129T024747Z_dev_solar_daily_energy_ridge_abe69f` [IDENTICAL]; on `20261129T024758Z_dev_solar_daily_energy_ridge_3c7e14` −€1,200.65/day, t −0.53, GATE[dev] FAIL / NOISE; ex-top-five −€4,189.97/day; two positive months, one negative. Exact solar energy oracle `20261129T024616Z_dev_solar_daily_energy_oracle_5c532a` +€22,929.99/day. Later fingerprint `572bb5ebc29403c0`.
- Later forecast RMSE 31,930 → 31,409 MWh, forecast SD 25,688 → 30,808, error SD 32,176 → 31,653, p90 absolute error 55,465 → 49,858. PnL SD €35,439 → €37,973, sample variance ratio 1.148 (paired block 95% interval 0.938–1.496), worst-decile mean −€43,964 → −€51,061. Original 74-day risk rerun `20261129T024611Z_dev_bot_active_79a305` reproduced baseline and the forecast benefit. Preserve as a shadow forecast candidate and keep the trading flag off. [Variance and replication report](research/_archive/solar_generation_forensics/delivery_energy_variance.md).

### HOLD hb14-single-writer — fresh 60 MW exact-book control
The full-feed control on Aug 10–Sep 8 reproduced sides on 522/540 active hours, but no complete hourly ladder matched to the cent. The actual books re-cleared to the reported fills on all 720 hours. Zero dates passed the 20-day minimum. Verified control 20261129T024822Z_dev_bot_active_0c95d1 and scoring-only add-back 20261129T025200Z_dev_bot_active_385f78. See research/_archive/hb14_single_writer/README.md.

### HYPOTHESIS hb14-receipt-price-shift — conditional estimate on the same fresh 60 MW window
Apply only the gate-reconstructed hourly-minus-global DA correction to accepted order prices, keeping actual exposure fixed, and re-clear. Expect improved midday buy and evening sell execution. Estimate the magnitude even on NOISE and retain the exact-policy HOLD. K_RT, treatment and decision are fixed in research/_archive/hb14_single_writer/README.md before this run.

HYPOTHESIS grid-model-r2: Independent gate-time load, renewable potential, nuclear offer, remaining thermal availability and dispatch forecasts can improve daily price and settlement errors, then improve counterfactual trading PnL. Pre-register the first 262 of 393 Round 2 dev days for family-adjusted isolated screening, freeze all components before production comparison, and reserve the final 131 for chronological confirmation. Full protocol in research/grid_model/README.md.
HYPOTHESIS grid-model-solar-displacement: After frozen upstream demand, wind, nuclear, thermal and selected tape/fuel controls, expected solar should improve confirmation daily MAE for gross fossil-eligible supply and reduce its estimated daytime MW with other forecasts held fixed. Test three proxy price bands.
HYPOTHESIS grid-model-execution: On matched parity-verified days, fill-conditioned conservative orders should improve EUR/day versus capped unconditional orders in the sign of predicted settlement basis. Test the unchanged books across three incremental RT sensitivities before comparison to production.

### HYPOTHESIS · round2-sunday-weak-buy-no-extra

On Sunday UTC, zero only the aggressive extra offset for 0 < s_hat < WEAK_S. Expect about one paired MDE from avoiding bad marginal buys if the Saturday mechanism transfers. Freeze the current HB14 and beta 0.10 selector with the Saturday flag unchanged. Compare the full observed Round 2 panel and reconciled Sunday curves at all three impact coefficients. Preregistered in `research/round2_sunday/README.md`.

### KILL · round2-sunday-weak-buy-no-extra

The fixed-price transfer lost €10.10/day on 231 captured days and €19.81/day on 462 organizer-clock days. Both gates failed with NOISE. The 462-day attribution had effective HB14 in 351 of 352 Sunday weak-buy products. Weak buys earned €8.42 per filled MWh and the remaining buys lost €4.94 per filled MWh.

Curve run `20261129T025429Z_dev_round2_sunday_weak_buy_cdec84` versus `20261129T025406Z_dev_round2_sunday_weak_buy_20aaac` lost €41.22 per scored Sunday at k_RT 0.02 over 65 Sundays and 946 validated hours. `GATE[dev]: FAIL / NOISE`, t −0.49 versus 1.67 required, bootstrap p5 −€173.95. All three impact signs were negative. Dropping the five best dates leaves −€164.27 per Sunday. Kill the fixed Sunday-only offset removal with the Saturday, HB14 and beta 0.10 settings preserved.
### HOLD hb14-receipt-price-shift — positive estimate, FAIL / NOISE
On 30 fresh 60 MW live days, repricing the actual accepted tranches by the reconstructed 14-day correction adds +2,070 €/day at K_RT=0.02, or +62,086 € total. Default-off is IDENTICAL, gate FAIL, t=1.61 vs 1.70, and ex-top-five is −822 €/remaining day. Midday buys and evening sells contribute 70% in aggregate. This estimates a price-only counterfactual. Original writer state remains unverified. Run 20261129T025536Z_dev_hb14_conditional_f8d38e vs 20261129T025508Z_dev_hb14_receipt_control_0ed865.
### KILL wind-ramp6-r2-full · positive mean is concentrated and does not improve the book robustly
- **Measurement:** fresh bundle-matched control `20261129T024643Z_dev_bot_active_959f78`, 390 complete live 60 MW days, 2025-07-31..2026-09-21, mean 1330.7306 EUR/day, data fingerprint `75a10436590c7553`. Flags-off `20261129T024939Z_dev_wind_ramp6_455e44`: `GATE[dev]: n/a [IDENTICAL] | raw_Δ=+0.0000 | trimmed_Δ=+0.0000 | boot_p5=+0.0000 | risk_adj_Δ=+0.0000`; `VERDICT: t=0.00 vs req=1.65 | shrink_Δ=+0.0000 (tried #1) | MDE=0.0000`. Enabled `20261129T025224Z_dev_wind_ramp6_b59af0` has the same fingerprint, periods and causal-ok, so the score change is the flag, not a split/scorer mismatch.
- **Result:** enabled mean 1682.1298 EUR/day, raw Δ **+351.3992**, total Δ +137045.69. `GATE[dev]: FAIL | raw_Δ=+351.3992 | trimmed_Δ=+465.0233 | boot_p5=-1128.5405 | DM(lag=5) p=0.6978 | risk_adj_Δ=-3712.4538 | tail_Δ=-8156.7789 | cvar_ok=False(info)`. `VERDICT: t=0.39 vs req=1.65 (deflate n=1) | shrink_Δ=+351.3992 (tried #1) | MDE=2247.9615 <- NOISE: t below required, do not chase`.
- **Attribution:** ex-top-5 Δ **−315.9876 EUR/day**; first/second half −360.1964/+1062.9948 (`FRAGILE`, `UNSTABLE`). Changed hours on all 390 days; 252 net-position side flips. Of 15 months with changed hours, 7 have positive mean changed-day Δ and 8 negative. Gains are concentrated in hours 06–10 and 15–17, while evening 20–23 loses 163369.60 EUR combined; the effect is not a uniform high-ramp improvement. CVaR10 worsened −37170.77→−51023.40.
- **Baseline hygiene:** the earlier no-bundle active job `48d83e9e` produced `20261129T024618Z_dev_bot_active_3fc6b2`, mean 1104.3564. It predates the bundle-matched control and ran while production `bot/` changed independently (new beta sizing commit at 02:34:57 UTC). It is not used for the candidate gate or as evidence for the feature. No comparison is made across these different bot versions.
- **Decision / next:** KILL this exact archive-frozen six-hour ramp × CF augmentation; no parameter or window tuning and no deployment/select. The original screen's weak correlation did not survive as a robust economic mechanism. The refit work in `research/sf_refit26/PREREG.md` remains the separate hypothesis for stale wind weights, not something to replace with more ramp variants.

### HYPOTHESIS wind-ramp6-r2-full · causal six-hour wind trajectory in the native ridge (dev)
- **Scope:** finish the audit's strongest unused gate-known feature as a separate experiment, without changing `bot/` or the concurrent `wind_augmented` writer. Fresh `live_bots:active` control and all candidate runs use `market_full`, delivery dates 2025-07-31 through 2026-09-21 (`--stop 2026-09-22`), dev only, 60 MW. This covers the available settled R2 interval; incomplete 2026-09-22 is excluded. The signal was found in an exploratory full-R2 correlation screen, so this remains selection-window evidence and never authorizes deployment/select by itself.
- **Mechanism:** `sf_harness/strategies/wind_ramp6.py` refits only the native wind imbalance ridge with two additional columns: current DA-blend wind minus its value six hours earlier, and that ramp times DA wind capacity factor. The six lagged hourly values are in the same opening outlook; first six UTC hours use zero and are already excluded by the production night rule. All other structural heads, final ridge, drift, DA forecast and execution stay identical. One boolean `wind_ramp6`, default false, must reproduce active exactly. This is distinct from the concurrent provider-range/one-hour-ramp experiment and from the previously killed 1h ramp overlay.
- **Expected:** at least +1 paired MDE if six-hour wind trajectory adds directional information beyond same-hour provider deviations; expected benefit primarily on high-ramp hours, without a blanket wind-side flip or abstention.
- **Protocol / decision:** run fresh baseline, flags-off parity and exactly one enabled arm on the same window and bundle. Require `[IDENTICAL]` for off, then read actual `GATE[dev]` / `VERDICT` and `diagnose`. Clean PASS without WORSE/NOISE, ex-top-5 positive, with gains in high-ramp hours = KEEP as a research candidate only. WORSE or NOISE = KILL this exact specification; other gate failure = HOLD. Report raw Δ, t/req, ex-top-5, month signs and changed-day/tail attribution. No parameter sweep, no production edit, no select/holdout. Any later live auction decision still requires independent fresh paired data and the prescribed curve re-clear at K=0.0087/0.02/0.028.
### HYPOTHESIS solar-delivery-energy-full-extension · frozen ridge on the remaining settled season
- Extend the unchanged daily solar ridge and the same pinned HB14 order policy from June 25 through November 3, 2026, inclusive. All 132 dates are settled at the organizer. Use the original 163-day fit and fit fingerprint, gate-matching opening vintages, captured brief/price history, and release/settlement matches. Audit excluded dates, sizes and game cap. Report the June 25 onward marginal dev gate, monthly and downside stats, and descriptively pool with the prior 61 post-development dates. Do not retune or switch reference policies. Require physical improvement versus both forecasts, green trading gate, surviving ex-top-five and stable downside for a positive conclusion. A positive observed-price screen still does not meet live re-clearing requirements.

### KILL solar-delivery-energy-full-extension · 132 additional days, forecast gain holds, orders still miss gate
- All 132 dates 2026-06-25..11-03 matched verified opening forecast vintages and settlements, 60 MW cap, frozen fit `39f7f7cf11d8`. Native `20261129T025453Z_dev_bot_active_44c7a2`, off `20261129T025648Z_dev_solar_daily_energy_ridge_507b77` [IDENTICAL], on `20261129T025650Z_dev_solar_daily_energy_ridge_706c50` +€1,236.32/day, t 1.67 vs 1.66, bootstrap p5 −€1.63/day, GATE[dev] FAIL. Six positive monthly slices and ex-top-five +€97.23/day. Exact oracle `20261129T025447Z_dev_solar_daily_energy_oracle_9f9204` +€16,378.92/day. Matched fingerprint `5fe7b121a2c15341`.
- Across all 193 later dates after development, forecast RMSE 29,811 → 29,140 MWh, mean trading delta +€466.09/day, ex-top-five −€541.09/day, paired block 95% mean interval −€1,161 to +€2,082/day. PnL sample variance ratio 1.065, paired interval 0.973–1.185. Supports a parallel physical forecast. Keep the fixed order correction off. No 180 MW or re-cleared evidence. [Expanded comparison and coverage](research/_archive/solar_generation_forensics/delivery_energy_full_extension.md).
KEEP grid-model-r2 component forecasts on chronological dev confirmation (131 days). Day-ahead MAE 26.08 to 8.92 EUR/MWh, t=12.91, 20261129T025155Z_dev_grid_component_da_confirmation_frozen_a91304. Settlement MAE 72.02 to 46.94 EUR/MWh, 20261129T025155Z_dev_grid_component_settlement_confirmation_frozen_7cc334. Other thermal availability and gross fossil-eligible offers passed. Load, solar, wind, low-priced nuclear offers and flexible bids kept their anchors. All ten demand corrections were screened; none passed on selection. See research/grid_model/COMPONENTS.md.
KEEP grid-model-solar-displacement as an explanatory market proxy. At the central price boundary, including solar improved later-day gross eligible fossil MAE by 1,246 MW, t=12.70, 20261129T025504Z_dev_solar_band_20_confirmation_plus_solar_14c5ac. Consistent sign at both sensitivity boundaries. Individual fuel burn is unobserved.
HOLD grid-model-execution and integrated book. All 393 days pass receipt/auction parity. Later-day K_RT=.02 candidate 1721 vs team 5678 EUR/day, paired t=−1.26 NOISE, 20261129T025538Z_dev_grid_trading_paired_error_0_02_16ad00. Difference negative across all K. Conditional book also fails its direct improvement gate against unconditional execution. No promotion.
HYPOTHESIS grid-model-demand-level: Independently screen ten explanatory consumption drivers on 232 days following 30 warmup days against both expanding settled mean and four-provider opening forecast, then confirm frozen recipes on 131 days.
KEEP grid-model-demand-level as an explanation. Five drivers jointly reduced confirmation daily demand MAE from 3437.93 to 1073.54 MW against historical mean. Opening-forecast correction confirmed at +0.02 MW, NOISE. Keep official mean for trading. See research/grid_model/LOAD.md.
HYPOTHESIS grid-model-transfer-spread: After architecture and execution freeze, isolate the pinned relative spread inside the clean order book and compare to transferring absolute settlement. Retrospective follow-up to the weak spread sign diagnostic.
HOLD grid-model-transfer-spread relative-spread book. On the same 131 days K=.02, relative spread earned 5948 EUR/day vs actual 5678, compared with 9559 using pinned absolute settlement. Preserve the absolute-settlement substitution for an independent test. One-slot absolute settlement gate vs the clean book 20261129T030553Z_dev_grid_trading_paired_error_production_settlement_0_02_db3c56, paired t=2.40, +7838 EUR/day. New DA inserted into the pinned order policy yielded −683 EUR/day, t=−1.62.
HYPOTHESIS grid-model-absolute-settlement-forward: Freeze exactly one primary candidate before opening later R2 outcomes. Test clean auction forecast and conditional order policy with the pinned absolute settlement forecast on 2026-08-28 through 2026-12-12 inclusive against actual receipts, pinned selector, and clean-only trading, across the three incremental RT impacts. Require positive sign, paired t≥2.5 vs live and a positive drop-top-five across nonzero K before considering a change. No tuning on this extension.

### HYPOTHESIS solar-delivery-energy-actual-180 · re-clear the unchanged ridge on settled 180 MW auctions
- Use the 2026-11-23 through 2026-12-21 actual 180 MW game window with the current uncapped selector at `4d42e79` in both arms. The forecast retains the original `39f7f7cf11d8` fit and its book-time solar mapping. Require all captured opening forecasts to match official latest vintages. Strip each accepted submitted tranche from official curves and reinsert it to verify actual day-ahead price and fills. Score only complete matched add-back dates.
- Primary paired dev gate uses re-cleared PnL at nominal combined K 0.0200, with companion K 0.0087 and 0.0280 using the observed curve and linear settlement terms 0, 0.0113 and 0.0193. Require flag-off parity. A trading decision additionally requires paired t ≥2.5, positive all K, ex-top-five survival and historical sign check. No result from a short initial window authorizes a live swap on its own.

### KILL solar-delivery-energy-actual-180 · weak forecast transfer and negative re-cleared PnL
- All 29 actual 180 MW dates 2026-11-23..12-21 matched opening and settlement, and all 696 curve products passed original-price and fill add-back. Same frozen fit `39f7f7cf11d8`, current uncapped selector `4d42e79`. Native `20261129T031333Z_dev_bot_active_ed2cb4`, off `20261129T031545Z_dev_solar_daily_energy_ridge_f680b4` [IDENTICAL], on `20261129T031549Z_dev_solar_daily_energy_ridge_f5e9c0`. Δ −€284.75/−€295.71/−€303.47 per day at nominal combined K 0.0087/0.0200/0.0280. Primary t −0.73, GATE[dev] FAIL / NOISE, ex-top-five −€1,452.18/day, 0 positive / 2 negative months. Match `d7c9fbbe53f5a25f`.
- Daily forecast RMSE rose from 12,774 to 13,343 MWh. Perfect daily energy `20261129T031551Z_dev_solar_daily_energy_oracle_dfc3db` gained +€11,338.14/day at primary K, +€5,452.71/day ex-top-five. Leave the order correction off. [Actual 180 MW report](research/_archive/solar_generation_forensics/delivery_energy_actual_180.md).
KILL grid-model-absolute-settlement-forward as a trading replacement. All 107 original settled days passed both parity audits. At K_RT=.02, −4110 vs +615 actual and +541 pinned EUR/day; paired candidate-minus-actual −4725 EUR/day, t=−0.64 NOISE, ex-top-five −11732, months 2+/3−, run 20261129T032003Z_dev_grid_extension_absolute_settlement_0_02_bd0839. Loss concentrated in observed 180 MW phase. New DA MAE 5.60 vs pinned 13.94 EUR/MWh, run 20261129T031953Z_dev_grid_extension_da_be3886. No promotion.
HOLD grid-model-production-gaps. The aggregate thermal forecast lagged pinned production by 135.87 MW MAE on 107 fresh days (paired t=6.06, 20261129T032421Z_dev_grid_total_thermal_143b6b). At 180 MW the combined book took 178.3 MWh per active hour against pinned 51.1. The same combined forecasts earned −285 EUR/day with the production ladder versus −30138 with the new order policy. Full-window forecast/execution interaction −4381 EUR/day, t=−1.43. Diagnostic run 20261129T032559Z_dev_grid_extension_hybrid_minus_pinned_attribution_3ec212. No promotion.

### HYPOTHESIS round3-hold-retest · fresh 180 MW dev evidence

Replay remaining economic HOLDs on settled UTC delivery days beginning 2026-11-23 with frozen parameters and matched flag-off controls. Test the crowd seasonal prior and aggressive-offset arms, the gate-known daily fundamental correction, and any other held policy whose original inputs and mechanism are recoverable. Expected effects are at least one paired MDE in the original regimes, including weak-signal and crowd-sensitive execution for the crowd arms, and persistent daily forecast bias for the fundamental correction. First screen on recorded prices if a complete validated curve tape is unavailable. Verify parity and active exposure. A fixed-price PASS or missing critical inputs leaves the original decision on HOLD. Curve-based advancement additionally requires the repository's three-K, history-sign, top-five, month-count and t ≥ 2.5 checks. Keep superseded decisions scoped to their original evidence.

### HYPOTHESIS round3-held-hb14-saturday / round3-held-wind-level

Transfer the exact HB14 weak-buy Saturday flag with the frozen book cap lifted in both arms to the brief's 180 MW game cap. Expect benefit within weak buy hours only. Score only Saturdays with accepted-book add-back and preserve the three settlement-impact coefficients. This small transfer remains HOLD on any apparent gain until a sample can survive dropping its top five days. Compare the frozen daily wind-level overlay to its matched fuel/no-solar parent on the organizer's Round 3 feed and settled price reconstruction. Expect effects on net daily alignment, and attribute common-shortfall hours separately. Fixed-price wind comparisons can inform the HOLD. Any production decision requires live curve execution and the archive sign check.

### HYPOTHESIS round3-held-wind-physical

Repeat the frozen blended revision shape and level ablations and the provider-envelope diagnostic on Round 3. Expect the archived coefficient to contribute shape and daily level unequally and provider upper-envelope misses to account for much of the attainable error. Require original −9 h and −1 h vintages, latter-vintage opening parity, and settled wind. Report paired physical effects on the original metrics. These tests make no trading decision.

### HYPOTHESIS round3-held-market-curves

The captured-price screen has sparse gate-visible prior-morning data. Repeat the held crowd and daily-fundamental comparisons on the 20 settled Round 3 dates with published forecast vintages, outage notices, and organizer curves. Use only whole days where released curves reproduce actual add-back prices and fills. Compare HB14 against the exact same selector with its global bias, holding sizing and the ladder otherwise fixed, as a reconstructed 180 MW transfer rather than exact historical-writer attribution. Primary K is 0.02 with 0.0087 and 0.028 sensitivity. The target is one paired MDE on the original operating regimes. Keep the deployed selector unchanged.

### HYPOTHESIS round3-held-wind-high-capacity-conditioning

Repeat the native wind error cross-tab on the organizer Round 3 panel at the frozen 0.30485 fraction of installed capacity recorded in the original scorecard. Compare high wind identified at opening with high wind identified after delivery, and retain four-day block intervals by selection. Expect larger underprediction in the latter subset. This is a physical diagnostic with no new trading flag.

### KILL grid-model-transfer-spread / round3-180 · frozen absolute settlement substitution

- The canonical extension verified the frozen historical forecast and order prefix and admitted 107 receipt- and pinned-book-parity days, including all 20 Round 3 dates (2026-11-23..2026-12-12). Against receipts, the selected hybrid lost €22,412.59 / €28,608.46 / €32,994.91 per Round 3 day at incremental RT K=0.0087 / 0.02 / 0.028. Primary run `20261129T032003Z_dev_grid_extension_absolute_settlement_0_02_bd0839` vs `20261129T031953Z_dev_grid_trading_incumbent_receipts_4b73f1`. The recorded gate covers the full 107-day extension and fails (t −0.64 vs 1.66, NOISE). On Round 3 at K=0.02, ex-top-five −€84,215.68/day, one positive and one negative month. The hybrid also lost versus the matched all-clean book at all three Ks.

### HOLD grid-model-execution / round3-180 · all-clean book is top-five driven

- On that same 20-day slice, the all-clean book gained €8,780.87 / €7,939.57 / €7,343.96 per day versus receipts at K=0.0087 / 0.02 / 0.028. Primary run `20261129T032002Z_dev_grid_extension_all_clean_0_02_e1e56d`, full 107-day gate fails (t 0.22 vs 1.66, NOISE). At K=0.02, Round 3 ex-top-five −€17,913.32/day with one positive and one negative month. No advancement. These comparisons verify another session's already-running confirmation from its saved harness summaries.

### HOLD round3-held-wind-physical · forecast attribution

- Organizer 2026-11-23..2026-12-12, 20 days, archived wind head and reconstructed issue-time vintages. Muting the whole blended revision yields −13,703.76 MW²/day of shape-MSE gain (FAIL/NOISE, t −0.19 vs 1.73, `20261129T032240Z_dev_mute_blended_wind_revision_3b2dd9`); muting just its daily mean yields +121,710.81 MW²/day of level-MSE gain (FAIL/NOISE, t +0.61 vs 1.73, `20261129T032240Z_dev_mute_wind_revision_daily_mean_c4eb95`), turning negative ex-top-five. Each had one positive and one negative month.
- The provider-envelope diagnostic `20261129T032035Z_dev_full_feed_native_wind_2c8982` leaves 43.6% of DA-blend squared error even under hindsight hourly convex weighting. Above-envelope misses account for 76.7% of that floor. These issue-time data cannot certify receipt of the earlier forecast vintage by the original writer.

### HYPOTHESIS round3-held-ridge-shape

Reconstruct both original within-day shape ablations from the documented model formula on the frozen 8b774cb selector. Independently remove either the demeaned standardized structural term or the demeaned standardized noncalendar direct terms only at the native book boundary, after native state updates. Both preserve daily spread means and use the original ladder, actual 180 MW caps and common matched full-feed gates. Read each relative to the native reference. This uses the organizer product-end release convention. The archived wrapper is unavailable, so require local parity before reporting the reconstructed test as supporting evidence. Require active treatment and fresh 180 MW add-back parity. A binding failure or concentration leaves the original cross-regime attribution unresolved.

### HOLD round3-held-hb14-saturday · gain on one Saturday

- Flag-off parity `20261129T032153Z_dev_round2_saturday_weak_buy_7e6f2b` was IDENTICAL to `20261129T031936Z_dev_round2_transfer_incumbent_c0502a`. Candidate `20261129T032153Z_dev_round2_saturday_weak_buy_47893b` gained €1,332.40 / €1,393.79 / €1,437.26 per scored Saturday at K=0.0087 / 0.02 / 0.028 across three dates and 36 add-back-validated hours. Only one date contributed to the difference. FAIL/NOISE at primary K (t 0.00 vs 2.92). The sample cannot support an ex-top-five comparison. This is a 180 MW transfer of the frozen HB14 parent with its internal 60 MW cap lifted in both arms.

### HOLD round3-held-wind-high-capacity-conditioning · bias depends on when high wind is identified

- `20261129T032414Z_dev_full_feed_native_wind_7fa186` (20 days) finds roughly −497 MW signed native error (actual minus forecast) when opening forecasts put wind above the frozen capacity-factor threshold and +1,626 MW when conditioning on realised high wind. This repeats the selection difference on the reconstructed organizer panel without identifying a tradable uplift.

### RESULT round3-hold-retest · coverage and historical HOLD scope

- The VM index provided 47 matched 180 MW opening briefs and complete settled days from 2026-11-23 through 2027-01-08. Only two openings had all 12 previous-morning prices captured by the brief and none included embedded forecast or notice rows. The fixed-price controls passed causality. The five candidate/parity jobs on that panel exceeded the 240 s limit during parallel execution. The matched official-feed re-clear uses 20 dates through December 12.
- The 20-day organizer forecast exports preserve both original wind issue times for each of four providers, and each later vintage reproduces the opening outlook. The original writer receipt timestamp for the earlier feed still needs provenance. No endpoint is qualified by substituting later-issued values.
- The old wrong-side online refit, load/solar anomaly, load-calendar calibration and wind-ramp entries have superseding KILLs. The dashboard, cache and replay pairing entries concern tooling. The fallback audit was resolved by a same-code matrix. The early thermal writer and receipt checks require those October accepted revisions and the exact old writer state. The October lag-restoration HOLD requires the lag-off book and drift state from those rounds. The tail-margin study requires the original frozen April–June 2025 full-feed training fixture. The HB14 receipt attribution requires matched before-gate writer state, and the 180 MW selector contrast only tests the reconstructed policy.

### HOLD round3-held-ridge-shape · rebuilt ablations fail at 180 MW

- On all 20 verified Round 3 curve days, the frozen 8b774cb reference is `20261129T032543Z_dev_bot_active_863333`. Flag-off `20261129T032726Z_dev_round3_frozen_ridge_shape_927e7e` is IDENTICAL. Direct flattening `20261129T032726Z_dev_round3_frozen_ridge_shape_d11041` loses €2,198.89/day at K=0.02 (FAIL/NOISE, t −1.01 vs 1.73). Weekday losses dominate the weekend gain.
- Structural flattening `20261129T032726Z_dev_round3_frozen_ridge_shape_6a4362` gains €8,726.09/day at K=0.02 (FAIL/NOISE, t 0.88 vs 1.73). Drop-top-five is −€6,764.37/day. The five best periods account for 158% of the gain. The protocol reconstructs the documented contribution at the book boundary, and uses issue-time feeds and organizer product-end releases rather than the original captured writer state.

### KILL round3-held-market-curves · crowd changes, daily fundamental correction and HB14 transfer

All rows use the same 20 complete 180 MW auction days, receipt add-back parity and causality checks. Deltas are EUR/day. K is incremental settlement self-impact with auction clearing handled explicitly. The daily correction starts with 120 earlier official opening briefs. The HB14 comparison uses the frozen selector's reconstituted DA forecast state.

| Candidate | Run ID | Δ at K=0.0087 / 0.02 / 0.028 | t vs 1.73 | Ex-top-five at 0.02 | Months +/− |
|---|---|---:|---:|---:|---:|
| Crowd seasonal prior | `20261129T032718Z_dev_crowd_adapt_v2rs_a34ba5` | +9,368.73 / +8,834.61 / +8,456.46 | 1.08 NOISE | −5,171.47 | 1/1 |
| Crowd aggressive offset €8 | `20261129T032718Z_dev_crowd_adapt_v2rs_aa5c63` | +332.80 / +444.42 / +523.45 | 0.27 NOISE | −3,275.77 | 2/0 |
| Crowd both | `20261129T032718Z_dev_crowd_adapt_v2rs_f631b9` | +9,036.44 / +8,598.27 / +8,288.06 | 1.04 NOISE | −5,801.31 | 1/1 |
| Daily fundamental level | `20261129T032716Z_dev_round2_daily_fundamental_level_497cac` | −1,045.21 / −1,049.43 / −1,052.41 | −1.10 NOISE | −2,669.02 | 0/2 |
| HB14 versus global DA bias | `20261129T032712Z_dev_round3_hb14_075e43` | −631.91 / −628.53 / −626.14 | −1.88 WORSE | −1,192.58 | 0/2 |

- All five dev gates failed. The crowd arms use their own all-off reference `20261129T032350Z_dev_crowd_adapt_v2rs_479cae`, which averaged −€18,813/day at K=0.02. The daily off arm `20261129T032716Z_dev_round2_daily_fundamental_level_61c355` is IDENTICAL to active `20261129T032349Z_dev_bot_active_30c0a4`. HB14 uses global-bias `20261129T032350Z_dev_round3_hb14_44fc02` as its control. These decisions apply to the matched Round 3 reconstructions. Exact historical HB14 writer attribution remains open.

### RESULT round3-held-ridge-shape · K sensitivity

- Direct flattening gains −€2,361.51 / −€2,198.89 / −€2,083.77 per day at K=0.0087 / 0.02 / 0.028, with one positive and one negative month at primary K. Structural flattening gains +€8,394.39 / +€8,726.09 / +€8,960.92 per day, with one positive and one negative month. Both changes affect PnL on 19 of 20 days.

### HYPOTHESIS grid-physical-upgrade
Freeze one gate-causal correction for each of total thermal availability and demand before reading Dec 13 2026 through Feb 23 2027 outcomes. Use 262 Round 2 days to warm up and the next 238 previously studied days to compare each correction against both the clean and pinned component on daily MAE. Require clean dev PASS against both for an economic substitution. Rebuild fixed production orders on original opening briefs, compare the clean DA center using native spread and test the qualifying physical slots. Fresh outcomes are confirmation only. See research/grid_model/PHYSICAL_UPGRADE.md.

### KILL round3-held-wind-level · frozen fuel/no-solar parent

- The frozen deployed-level comparator `20261129T033007Z_dev_wind_tail_deployed_wind_level_364f69` vs matched off `20261129T032349Z_dev_wind_tail_fuel_nosolar_4775a5` uses all 20 Round 3 receipt-verified auction days and passes causality. Δ is −€2,339.73 / −€2,483.26 / −€2,584.87 per day for K=0.0087 / 0.02 / 0.028. At K=0.02 the gate fails with NOISE, t −0.52 vs 1.73, ex-top-five −€12,828.09/day and one positive and one negative month. Both shortfall and non-shortfall day groups lost. Fixed-price `20261129T032432Z_dev_wind_tail_deployed_wind_level_76616e` was also negative at −€2,698.12/day. This rejects the old wind-level correction in the tested frozen parent and window.

### HYPOTHESIS nova-v3-weak-signal-cut
At the final fitted spread, skip products with |Ŝ| < 25 EUR/MWh. Expect positive paired daily PnL, with losses avoided in weak-signal products, strongest at the 180 MW cap. The Nova sample selected this threshold. Round 2 tests transfer, and Round 3 confirmation starts on Jan 22, 2027. See research/nova_v3/README.md.

### HYPOTHESIS nova-v3-midday-buy
Halve submitted BUY volume from 09 through 14 UTC without changing its limit prices. Expect positive paired daily PnL from reduced midday crowd exposure, strongest at the 180 MW cap. See research/nova_v3/README.md.

### HYPOTHESIS nova-v3-f3-load
Add the F3 load deviation from the auction load blend after controlling for hour and the incumbent signal, with calibration fitted on gate-available observations only. Expect positive paired daily PnL across the active hours when the F3 deviation has incremental information. See research/nova_v3/README.md.

### HYPOTHESIS nova-v3-strong-sizing
 Restore beta 0.10 only for |Ŝ| ≥ 25 EUR/MWh on the upstream beta 0.05 active policy. Keep the brief caps and native limit construction. Expect higher paired PnL from strong-signal fills, with the main effect at the 180 MW cap. See research/nova_v3/README.md.

### KILL nova-v3-weak-signal-cut
The 25 EUR/MWh cut lost €680.12/day in Round 2 (WORSE, t −2.41) and gained €1,085.35/day in fresh Round 3 (NOISE, t 1.04), with −€758.11/day after removing the top five delta days at K=0.02. This cut fails on the pinned 0.05 parent. Runs `20261129T034232Z_dev_nova_v3_e3ff0b` and `20261129T034113Z_dev_nova_v3_241f80`.

### HOLD nova-v3-midday-buy
Half-size BUY orders in 09–14 UTC gained €949.87/day at K=0.02 on the fresh Round 3 window. The standalone eval passed dev at t 2.26, below the live 2.5 threshold, and kept €58.28/day after removing the five best delta days. Round 2 was WORSE at −€548.77/day and t −3.14. Keep the hypothesis scoped to Round 3. Runs `20261129T034253Z_dev_nova_v3_4c0e2b` and `20261129T034314Z_dev_nova_v3_c15b5a`.

### HOLD nova-v3-f3-load
The F3 correction passed the Round 2 dev gate at +€217.80/day and t 1.70. The confirmation carries LIKELY WINNER'S CURSE. Round 3 lost €358.86/day at t −1.67. Both deltas are at K=0.02. Runs `20261129T034535Z_dev_nova_v3_e37686` and `20261129T034142Z_dev_nova_v3_05371f`.

### KILL nova-v3-strong-sizing
Restoring beta 0.10 at |Ŝ| ≥ 25 EUR/MWh gained €366.25/day in Round 2 (dev PASS, t 2.29) and lost €6,090.94/day in fresh Round 3 (WORSE, t −2.25) at K=0.02. The Round 3 loss held across all three impact settings and was concentrated in 15–23 UTC. Runs `20261129T034622Z_dev_nova_v3_239cd8` and `20261129T034158Z_dev_nova_v3_b7c98f`. The combined flags lost on both rounds. Full gates, coverage, impact sensitivity and month counts are in research/nova_v3/README.md.

### HYPOTHESIS holiday-load-five-date-screen

A single downward adjustment to the median opening load forecast will reduce paired daily hourly MAE on five 2026 delivery dates: Good Friday (Apr 3), Easter Monday (Apr 6), May Day (May 1), Friday after Ascension (May 15) and Czech November 17. Freeze one common additive MW adjustment using the median of the ten 2023–2024 holiday-day mean load residuals after subtracting each day's mean residual on the four prior same weekdays, excluding the five candidate calendar rules. Constrain the adjustment to be nonpositive. Compare the flag on with the raw four-provider median on the five dates in the dev harness. Require a positive paired MAE gain and clean dev PASS to advance to a fresh production-forecast comparison. This is retrospective because the dates were selected after a descriptive screen. A forecast pass alone cannot authorize placing trades.


### KEEP holiday-load-five-date-screen · load forecast only

- The history-fitted common adjustment was −334.54 MW. Relative to the unadjusted opening median, the five retrospective dates improved in all five cases, with daily hourly MAE falling from 1,063.45 to 872.27 MW. The gain was 191.18 MW; the dev gate passed with bootstrap p5 +150.93 MW.
- Control `20261129T034952Z_dev_holiday_load_five_dates_96775a`. Candidate `20261129T034953Z_dev_holiday_load_five_dates_129d2d`. `VERDICT: t=5.74 vs req=2.13 (deflate n=1) | shrink_Δ=+191.1813 (tried #1) | MDE=88.5355`.
- Keep for shadow load testing on the five calendar rules. Rule selection used exploratory views of the scored dates, and the comparator was the four-provider opening median. Fresh paired results against the production forecast and the auction and PnL gates are still required to change orders.

### HYPOTHESIS holiday-load-five-date-pnl

The frozen −334.5436 MW correction may improve the pinned production spread estimate and raise paired daily PnL on the five already selected 2026 dates. Test one demand switch with the same production auction center, book ladder, gate limits, and scored hours. Re-clear matched official books at the three registered self-impact settings. See research/holiday_load/README.md for the frozen decision rule.


### KILL holiday-load-five-date-pnl · pinned structural spread path

All five selected 60 MW days matched the accepted fills and pinned selector book. The holiday adjustment gained €2,798.40 / €2,457.30 / €2,215.81 at incremental settlement K = 0.0087 / 0.02 / 0.028. At primary K = 0.02, the dev gate failed, removing the best day left −€14,582.00, and one month gained while two lost. The forecast benchmark remains a load diagnostic.

Primary run `20261129T035509Z_dev_grid_thermal_demand_pinned_ladder_demand_a8efe4`. `VERDICT: t=0.08 vs req=2.13 (deflate n=1) | shrink_Δ=+491.4591 (tried #1) | MDE=16210.8661  <- NOISE: t below required, do not chase`. See research/holiday_load/README.md.

### HYPOTHESIS nova-v3-weak-signal-r3-expanded
Replay the fixed |Ŝ| < 25 EUR/MWh cut on the same 0.05 parent and all complete 180 MW dates from 2026-11-23 through 2027-04-25 UTC. Use the dates from 2027-02-24 onward as the primary confirmation window because the previous study ended on Feb 23. Expect losses avoided on weak-signal fills and positive paired daily PnL. Keep the threshold and decision gate frozen. Require receipt add-back and report all three impact settings, the drop-top-five comparison and month signs.

### KILL nova-v3-weak-signal-r3-expanded
The unchanged global 25 EUR/MWh cut on the 0.05 parent lost €909.60/day on 61 new Round 3 days (2027-02-24 through 2027-04-25, t −0.97, FAIL/NOISE) and €168.58/day on all 154 complete Round 3 days (t −0.28, FAIL/NOISE) at K=0.02. It lost at all three impact settings in both windows. On the new days the drop-top-five result was −€2,270.02/day and all three month slices were negative. Original overlapping daily scores matched exactly. Runs `20261129T035559Z_dev_nova_v3_90e331` and `20261129T035603Z_dev_nova_v3_e734d5`. Keep the global cutoff disabled on this parent.
### HYPOTHESIS grid-physical-upgrade
Freeze one gate-causal correction for each of total thermal availability and demand before reading Dec 13 2026 through Feb 23 2027 outcomes. Use 262 Round 2 days to warm up and the next 238 previously studied days to compare each correction against both the clean and pinned component on daily MAE. Require clean dev PASS against both for an economic substitution. Rebuild fixed production orders on original opening briefs, compare the clean DA center using native spread and test the qualifying physical slots. Fresh outcomes are confirmation only. See research/grid_model/PHYSICAL_UPGRADE.md.

### HYPOTHESIS grid-physical-upgrade-r3
The organizer's November 23, 2026 transition to 180 MW identifies Round 3 inside the same game. Before scoring, require the original 238-day dual-control screen and an additional dual-control screen on only the preceding 218 days at 60 MW. Freeze the choices before reviewing any of the 91 unseen 180 MW days through March 13, 2027. Preserve the original 73-day window and report the final 18 separately.

### KILL grid-physical-upgrade
Neither candidate passed both physical controls on the 218-day 60 MW screen or the registered 238-day screen. Over 91 fresh 180 MW days, thermal MAE was 578.97 MW against production 573.66 (t −0.60), demand 840.08 against 835.05 (t −0.28). Retain production forecasts. Evidence: 20261129T034218Z_dev_grid_component_thermal_available_mw_upgrade_r3_all_upgrade_vs_production_f4be39 and 20261129T034218Z_dev_grid_component_demand_mw_upgrade_r3_all_upgrade_vs_production_13819c.

### KILL grid-physical-upgrade-r3
Fresh 180 MW clean DA MAE was 7.08 vs production 16.71 EUR/MWh (t 13.85). Changing just the price center on the pinned ladder added 624.74 EUR/day at incremental RT K=0.02 (t 1.23, ex-top-five −100.65 EUR/day); actual receipts comparison +190 EUR/day (t 0.07). Retain the clean DA forecast for price estimates and keep the trading switch off. 91/91 common days. Evidence: 20261129T034219Z_dev_grid_component_da_auction_r3_all_clean_1d1ef2 and 20261129T034233Z_dev_grid_thermal_demand_pinned_ladder_clean_auction_control_ce3345.

### HYPOTHESIS grid-current-r3-reference
Compare the already frozen 180 MW book with the selector on team master at 9b3d97f at matched impact and on the same receipt-verified days. Treat the additional source-default replay as retrospective because its authors consulted overlapping days. Keep the physical screening and fixed-price decision closed.

### HOLD grid-current-r3-reference
At incremental RT K=0.02, the current 9b3d97f selector reconstructed at +6,984 EUR/day vs −404 EUR/day for the frozen price-center challenger, delta +7,388 (t 2.00), and +7,578 vs actual receipts (t 4.68). 9b3d97f was developed on overlapping dates. Its advantage versus the challenger reversed on the last 18 days (−3,050/day, t −0.39). Keep this as a retrospective comparator, not an independent deployment test. Evidence: 20261129T034734Z_dev_grid_current_r3_9b3d97f_retrospective_7e7e1b.

### HYPOTHESIS grid-current-r3-price-center
After inspecting the two full selectors, isolate the price-center change on the newer 9b3d97f execution. Replace only the day-ahead price argument reaching its native ladder, keep all quantities, side exclusions, shape and wind changes, and validate matching hourly submitted exposure. Compare with the unmodified current selector at all K values and on both fixed portions. This follow-up contrasts components retrospectively and cannot qualify a trade switch on its own.

### HYPOTHESIS grid-current-r3-night-price
Freeze the reference at e2fc631, which adds the wind-jump night book and changes daytime sizing. Apply the same price-only test to these exact source orders and the preregistered 91-day common window. Evaluate for deployment only under the team's existing shipping gate including paired live t ≥ 2.5, impact sensitivities, ex-top-five robustness, and nonnegative history. No parameter search.

### KILL grid-current-r3-price-center
On 9b3d97f, replacing only the DA center gained 44 EUR/day at incremental settlement K=0.02 (t 0.43), with −100 EUR/day after dropping the five best relative days and two positive / two negative months. All 4,368 product-side totals matched and all 91 gate shadow books matched the original emitted books. The change falls short of the live shipping gate. Evidence: 20261129T035303Z_dev_grid_current_r3_9b3d97f_clean_da_0c34a1.

### KILL grid-current-r3-night-price
On e2fc631 at 180 MW, the matched native ladder earned 11,890.46 EUR/day and the clean-price ladder 11,939.08 at incremental RT K=0.02. The difference was +48.62 EUR/day (t 0.38; required 2.5). It fell to −138.74 EUR/day without the best five days. Two months gained, two lost, and the latest 18 days lost 146.09 EUR/day. Matching native orders and unchanged volume on all 91 days isolate the price center. Leave the deployed policy in place. Evidence: 20261129T035823Z_dev_grid_current_r3_e2fc631_clean_da_f6edc0.

### HYPOTHESIS nova-v3-flip-weak-r3
For 0 < |Ŝ| < 25 EUR/MWh, reverse BUY and SELL by negating the final signal before the native ladder. Reprice the book around the same DA center and apply the correct side cap. Keep the threshold and 0.05 parent fixed. Expect positive paired daily PnL if the crowd systematically overcorrects weak signals. Replay the same full and additional-data Round 3 panels as the skip experiment. Treat those dates as reused dev evidence and apply the live promotion gate before any later promotion decision.

### KILL nova-v3-flip-weak-r3
Reversing the full weak band at |Ŝ| < 25 EUR/MWh on the 0.05 parent lost €2,047.00/day on 61 days (t −1.10, FAIL/NOISE) and €449.70/day on all 154 days (t −0.38, FAIL/NOISE) at K=0.02. Both windows lost at every K. The 61-day loss was largest in 15–18 UTC. Flag-off parity held. Runs `20261129T035918Z_dev_nova_v3_fa57d5`, `20261129T035918Z_dev_nova_v3_45fb5c` and `20261129T035936Z_dev_nova_v3_93f182`.

### OPERATOR OVERRIDE holiday-load-five-date-pnl

The operator explicitly approved live activation after the failed five-date PnL gate. Apply the unchanged −334.5436 MW correction to the native v2rs structural spread on Good Friday, Easter Monday, May 1, the Friday after Ascension, and November 17. Keep the auction-price estimate and unadjusted drift history. The −335 MW correction passed the earlier load-only benchmark. The PnL result remains NOISE on the five retrospective 60 MW dates and this deployment is not a verified 180 MW edge.

The rollback switch is `HOLIDAY_LOAD_ADJUSTMENT = False` in `bot/strategy.py`. The sole writer reloads the selector between rounds.

### HYPOTHESIS nova-v3-cut13-r3
Test the fixed 13 EUR/MWh weak-signal cut on the original 0.05 parent. The existing H13 pricing boundary anchors the threshold. Preserve the 13–25 EUR/MWh orders removed by the earlier cutoff and expect gains only if the smallest forecasts are dominated by weak fills. The primary 180 MW window is April 26 through May 24, 2027 UTC. The previous 154-day panel supplies a matched comparison to the 25 EUR/MWh result. Evaluate the same fixed candidate on both windows and apply the existing dev and live gates.

### KILL nova-v3-cut13-r3
The fixed 13 EUR/MWh skip rule on the 0.05 parent lost €161.31/day on the 29 fresh 180 MW days (t −0.39, FAIL/NOISE) and €66.86/day on the matched 154-day comparison (t −0.37, FAIL/NOISE) at K=0.02. Both windows lost at all three K values. The fresh loss was −€1,039.69/day after removing the five best periods, with both month slices negative. Runs `20261129T040458Z_dev_nova_v3_adbad7` and `20261129T040251Z_dev_nova_v3_4dd8f0`.
### HYPOTHESIS grid-clean-spread-veto
Retain a native e2fc631 order only when the sign of the frozen clean settlement-minus-auction spread agrees with its side. Evaluate the previously inspected 91 days and the newly reserved March 14–May 22, 2027 delivery window independently, at all four incremental RT impact assumptions. Freeze the rule before examining these outcomes. See research/grid_model/SPREAD_VETO.md.

### HYPOTHESIS grid-calibrated-spread-veto
Before reading either result, register an expanding 180 MW spread calibration using the clean basis and within-day clean auction-price deviation. Compare its side-agreement screen with both unfiltered production and the raw sign screen over the same registered windows. No coefficient or threshold search.

### HYPOTHESIS grid-fossil-spread-veto
Before reading veto outcomes, test whether adding the frozen predicted fossil-offer MW deviation from the day's mean improves the calibrated spread screen. Keep calibration, original order sizing and other predictors identical. Require improvement versus the calibrated screen and versus original production on fresh days to attribute incremental value to the fossil signal. Account for three related screens before interpreting individual successes.

### HYPOTHESIS grid-as-played-spread-veto
Apply the three registered masks unchanged to the same submitted opening orders as the team, covering both sides and original limits. Verify native books against actual receipts on the forward window. This tracks changing execution configurations without attributing the result to a single deployed version.

### KILL grid-clean-spread-veto
The raw clean spread screen lost 1,012 EUR/day against the frozen night selector and 56 EUR/day against the as-played receipt-verified orders at K=0.02 on 70 fresh 180 MW days. As-played t −0.05. Evidence: 20261129T040544Z_dev_grid_actual_books_clean_spread_veto_1afdce.

### KILL grid-calibrated-spread-veto
The two-predictor calibration lost 1,918 EUR/day against as-played on 70 fresh days (t −2.03). Sign accuracy fell from 53.0% to 48.0%. Evidence: 20261129T040544Z_dev_grid_actual_books_clean_spread_veto_d7b07e.

### KILL grid-fossil-spread-veto
Adding fossil shape gained 189 EUR/day against plain calibration on as-played books (t 0.72), and the full filter lost 1,729/day against unfiltered as-played (t −1.84). Evidence: 20261129T040544Z_dev_grid_actual_books_clean_spread_veto_c01071.

### KILL grid-as-played-spread-veto
All unchanged as-played baseline books reproduced the recorded PnL. All three filters had lower mean PnL than the unfiltered team books on the fresh period at K=0.02. No live change. See research/grid_model/SPREAD_VETO.md.

### HYPOTHESIS round3-overlay-grid-comparison

Freeze the active R̂ selector source and compare the archived two-harmonic load prior and the demeaned structural spread term at that selector's actual raw forecast boundary. Each is an independent, default-off flag. Score the all-off control, each flag and the joint configuration on matched, settled 180 MW auction curves. Expect about one paired MDE from a cheaper daily level correction or from reduced hourly structural bias, or from their combination. Use the latest contiguous receipt-verified organizer extension as dev. Preserve each day's native reference book and make no use of outcome-based day exclusions. Then compare the frozen all-clean Grid book and one 50/50 order allocation to the best gate-passing overlay configuration, or to the all-off incumbent if none passes. The blend must beat both parents. Scale capacity before clearing, respect per-side quote counts, and omit the €8 offset. Promotion requires the standing live checks, separately from this dev comparison.

### RESULT round3-overlay-grid-comparison · writer source pinned before scoring

The VM order log identifies the running selector as V2RS with the wind-jump, HB14, weak-buy Saturday and holiday-load changes. R̂ market making is disabled in the writer checkout. The comparison uses this installed selector, source-tree SHA-256 `db2585e99fec9aff8d7f94f1df918eab5a5c1a8c89261bb67ba98c59510dedee`, with replay-local state and the same working branch for each overlay. The matching market features use organizer publication at product end and publication-stamped forecast and notice feeds.

### KILL round3-overlay-grid-comparison · keep the current writer on this panel

All 70 days from 2027-03-14 through 2027-05-22 were at 180 MW, receipt-verified, and scored with passing causality checks. The pinned VM writer `20261129T040807Z_dev_round3_current_writer_3660ff` earned €6,643.47/day at incremental settlement K=0.02. Overlay all-off `20261129T040856Z_dev_round3_writer_overlays_23c230` and blend all-off `20261129T041009Z_dev_round3_grid_equal_blend_31394f` were IDENTICAL to the reference.

| Variant | Run ID | Δ EUR/day at K=.0087 / .02 / .028 | t at .02 | Drop best five | Drop both tails | Months +/− |
|---|---|---:|---:|---:|---:|---:|
| Seasonal prior | `20261129T040913Z_dev_round3_writer_overlays_2050b4` | −408 / −412 / −415 | −0.88 | −1,055 | −502 | 0/3 |
| Structural flattening | `20261129T040931Z_dev_round3_writer_overlays_34a233` | −96 / −99 / −100 | −0.15 | −941 | −75 | 1/2 |
| Both overlays | `20261129T040949Z_dev_round3_writer_overlays_35323d` | −505 / −511 / −516 | −0.52 | −1,685 | −718 | 1/2 |
| Grid all-clean | `20261129T041006Z_dev_round3_grid_clean_d401d0` | −8,046 / −8,766 / −9,275 | −1.64 | −13,999 | −4,250 | 0/3 |
| 50/50 writer and Grid | `20261129T041027Z_dev_round3_grid_equal_blend_8bd95b` | −3,773 / −3,778 / −3,782 | −1.39 | −6,386 | −1,463 | 0/3 |

Every comparison above failed with NOISE at t required 1.67. The same blended book against Grid alone `20261129T041045Z_dev_round3_grid_equal_blend_e27f19` passed at t 1.91 with +€4,988/day, but a blend must improve on both parents. The tested options do not improve the pinned writer on this panel. Day exclusions were sensitivities based on realised paired PnL. No live swap or parameter search followed.
### HYPOTHESIS grid-as-played-all-r3
Repeat the frozen raw spread-sign filter against actual submitted orders for the whole 180 MW phase. At the request the open delivery day was June 19, 2027. Include every settled delivery from November 23, 2026 through June 18, 2027; report the full paired EUR/day and equal best/worst-five trim, and separate the 27 newly available days. No model refit or parameter selection.

### KILL grid-as-played-all-r3
The unmodified raw spread veto lost 184.46 EUR/day against actual orders across all 208 settled 180 MW days through June 18 at incremental RT K=0.02 (paired t −0.16). Dropping the five best and five worst gave −311.17 EUR/day; 27 newly settled days averaged −1,044.18. The original 70-day middle-60 result +581.54 EUR/day did not generalize. Evidence: 20261129T041155Z_dev_grid_actual_books_clean_spread_veto_2ddd2a.

### HYPOTHESIS grid-fill-conditional-sizing
Change only submitted MW with twice the smoothed probability of profit given execution, estimated from same-hour paired clean DA/settlement errors on mature 180 MW days. Compare original vs resized orders on the 208 known days and independently on June 19–July 5, 2027 (17 newly settled dates), all four impact scenarios. Freeze before scoring. See research/grid_model/PRICE_SIZING.md.

### HYPOTHESIS grid-fill-payoff-sizing
Separate registered sizing flag with the same simulated fills, using normalized signed settlement-to-auction margin in place of win frequency. Compare payoff-weighted size with native MW and probability-weighted size on the same 208 and 17 days. No search.

### KILL grid-fill-conditional-sizing
At K=0.02, same-hour paired-error probability sizing gained 579 EUR/day on the 208 previously examined days then lost 2,698 EUR/day on all 17 reserved days (t −2.85); trimming both tails left −1,460/day. Replayed 4,982 original orders on the forward window and changed filled MW in 360 of 408 hours. Keep original sizes. Evidence: 20261129T041731Z_dev_grid_actual_books_clean_fill_conditioned_sizing_3826f0.

### KILL grid-fill-payoff-sizing
Payoff-based sizing gained 655 EUR/day on the earlier 208 days, then lost 2,486/day (t −2.57) on the 17 new days, with −1,446/day after symmetric trimming. Reduced absolute fills cost 42,349 EUR on the forward sample; increased absolute fills gained 93 EUR. Keep original sizes. Evidence: 20261129T041731Z_dev_grid_actual_books_clean_fill_conditioned_sizing_8647dd.

### HYPOTHESIS round3-overlay-grid-full

Extend the prior overlay/Grid benchmark to the 208 receipt-verified 180 MW delivery days from 2026-11-23 through 2027-06-18. Freeze the same writer source, flags, clean Grid fit and blend rule from the 70-day comparison. Test whether the seasonal prior or structural flattening recovers its original edge once the delivery window changes with the parent held fixed. Read the original 20 days, the previous 70-day window, and the latest 27 days as prespecified attribution slices of the full-run scores. A mean gain in a slice cannot override the full paired gate or the original live checks.

### KILL round3-overlay-grid-full · full 208-day replay

The same pinned writer, original Grid recipe and cap-safe blend were re-cleared on 208 settled 180 MW days through 2027-06-18. Writer `20261129T041441Z_dev_round3_current_writer_f57161` averaged €10,544.59/day at K=0.02. The all-off overlay `20261129T041544Z_dev_round3_writer_overlays_481a3f` and blend `20261129T041811Z_dev_round3_grid_equal_blend_af02c4` were IDENTICAL, and the March 14–May 22 score reproduced exactly. All comparisons passed causality. Each row is EUR/day versus the same reconstructed writer, at K=0.02.

| Challenger | Run ID | Original 20 | Prior 70 | Latest 27 | All 208 | Full t | Full drop best and worst 5 |
|---|---|---:|---:|---:|---:|---:|---:|
| Seasonal prior | `20261129T041617Z_dev_round3_writer_overlays_f7aa3e` | +1,107 | −412 | −203 | −245 | −1.04 | −235 |
| Structural flattening | `20261129T041652Z_dev_round3_writer_overlays_73b062` | −258 | −99 | −152 | −15 | −0.05 | −57 |
| Both overlays | `20261129T041727Z_dev_round3_writer_overlays_14ee42` | +698 | −511 | −328 | −277 | −0.66 | −360 |
| Grid all-clean | `20261129T041802Z_dev_round3_grid_clean_4fae95` | −2,834 | −8,766 | +1,461 | −12,197 | −3.39 | −10,683 |
| 50/50 writer plus Grid | `20261129T041844Z_dev_round3_grid_equal_blend_7f092b` | −578 | −3,778 | +1,376 | −5,417 | −2.98 | −4,717 |

All rows fail the full dev gate (required t=1.65). Grid and the blend are WORSE. The Grid and blend gains on the latest 27 have descriptive t values 0.13 and 0.24. Grid reproduces its original 20-day absolute PnL (€6,409.72/day). Its +€7,939.57/day against actual receipts on those dates becomes −€2,834.46/day against the later writer replay on the same auctions. On all 208 dates Grid also loses €1,949.78/day against actual receipts. The original seasonal and structural gains used different parents and forecast boundaries. Their same-date transfers are much smaller or adverse. The VM index reached 237 settled days through 2027-07-17 when checked. The last 29 were outside this receipt-verified capture.

The identical 50/50 book beats Grid alone by €6,780.36/day, t 3.81, in `20261129T041920Z_dev_round3_grid_equal_blend_d284c0`. It falls short against the writer, so the blend fails the two-parent comparison.

### HYPOTHESIS grid-marginal-value
Fit realized counterfactual incremental EUR per changed offered MW for one-tranche size changes around the submitted book. Test book-only, incremental clean auction distance, and settlement-minus-auction edge through nested arms. Freeze before inspecting the 225-day development and 23-day forward scores. Decision rules in research/grid_model/MARGINAL_VALUE.md.

### KILL grid-marginal-value
At K=0.02 the book, auction and auction+settlement versions gained −€0.001, +€0.592 and +€0.480 total over 23 reserved days. Native prices and both side capacities were effectively fixed by the as-played books. Across all 248 days the forecast variants lost €0.49 and €2.76 per day. Forward gate failed, t=0.98 and 0.92 respectively, runs 20261129T042648Z_dev_grid_actual_books_marginal_execution_95e43a and 20261129T042648Z_dev_grid_actual_books_marginal_execution_5acd2c.

### HYPOTHESIS grid-marginal-allocation
Reallocate one average submitted tranche between more and less aggressive price levels on the same side with exact native side totals. Use the existing conservative book, auction and settlement learners and honest D−2 labels. July 29–August 12 inclusive, 15 newly settled dates, are a frozen forward comparison. Compare with the unmodified production book and each immediate predecessor. Pre-registration in research/grid_model/MARGINAL_VALUE.md.

### KILL grid-marginal-allocation
All 263 settled 180 MW dates through August 12 paired. At K=0.02 book-only, plus clean DA, and plus settlement yielded −€33.67, −€36.67 and −€40.60/day against native receipts. All 15 reserved days were flat to the cent for each arm; auction and full models moved volume in 13 and 9 hours but never changed net fills. Hindsight best permitted action or hold was worth €5,855.47/day on those same dates. No deployment. Forward runs 20261129T043024Z_dev_grid_actual_books_tranche_reallocation_cbf20b and 20261129T043024Z_dev_grid_actual_books_tranche_reallocation_b4dbad; full 20261129T043111Z_dev_grid_actual_books_tranche_reallocation_b2fbbe, t=−1.85.

### HYPOTHESIS · order-size-response
Re-clearing the actual ladder should produce diminishing incremental EUR per quarter of submitted volume, particularly at 180 MW. Test half versus full and feasible doubling within cap on matched R2 and R3 dev days. A 28-mature-day full-minus-half trigger may recover one MDE or more where the extra volume persistently loses. Decision rule and fixed size grid in research/order_size_response/README.md.

### KILL · order-size-response
At K=0.02 the second half of the submitted book earned €937/day at 60 MW and €835/day at 180 MW. Full-size PnL was 1.59× and 1.64× half-size PnL. A request to double from the actual book hit side caps and showed NOISE in both phases. The 28-mature-day marginal-return rule lost €616/day at 60 MW (t −1.38, run 20261129T043407Z_dev_order_size_response_7ff22a) and €475/day at 180 MW (t −1.04, run 20261129T043308Z_dev_order_size_response_9f3652). Both dev gates failed. Retain actual sizing. Full stress and exposure evidence in research/order_size_response/README.md.
### HYPOTHESIS grid-tranche-forecast
Predict signed additional fills at each existing price level and their conditional cash value jointly using same-hour mature clean price errors. Select a single capacity-neutral tranche move only on positive expected incremental EUR. Freeze 263 historical Round 3 days plus 17 previously unexamined dates August 13–29 inclusive, dev zone, exact as-played native books, all four K. Decision and forecast targets in research/grid_model/TRANCHE_FORECAST.md.

### KILL grid-tranche-forecast
The joint transfer policy gained €161.02/day on the 17 fresh days, t=0.36, and lost €102.57/day on all 280 days, t=−0.92, versus unchanged native books at K=0.02. Runs 20261129T043608Z_dev_grid_actual_books_tranche_forecast_9fd9aa and 20261129T043742Z_dev_grid_actual_books_tranche_forecast_14e385. The component comparison favors conditioning the spread on execution (fresh +€776/day, t=2.34; all +€144/day, t=2.37). The auction forecast lowered fill MAE to 1.14 MWh vs 2.77 MWh using historical crossings. In 106 fresh hours it anticipated a fill but gave the best profitable move nonpositive estimated payoff. Keep the native book.

### HYPOTHESIS grid-prod-night-increment
On the production EW5/NEL selector at 2a9c2b4, changing just the existing gated overnight jump from 40 to 60 MW/z might improve expected fills against the new actual price ladder. Reserve all 20 newly settled 180 MW dates August 30–September 18 inclusive before scoring. Test paired change on original curves and explicit publication gates, spec in research/grid_model/PROD_NIGHT_INCREMENT.md.

### KILL grid-prod-night-increment
Keep 40 MW/z on EW5/NEL. Exact accepted-book replay on all 15 September 11–25 dates gave −€67 to −€65/day for 60 versus 40 at K=0.02, t≈−0.05, with −€1,292/day on the later seven dates. Runs 20261129T050139Z_dev_grid_prod_ew5_night_40_to_60_9759e6 and 20261129T050144Z_dev_grid_prod_ew5_night_40_to_60_1d886b bound exchange-cent ambiguity. Pinned source on 300 days gave −€41.88/day, t=−0.13, run 20261129T044657Z_dev_grid_ew5_nel_production_night_tranche_1bd20e. The original 20-day reserved replay's +€803/day changed to −€1,046/day after dropping its five best days. No live configuration change.

### HYPOTHESIS grid-prod-night-midpoint
At the user's requested 50 MW/z, test whether reducing the size of the 60 MW/z wind change improves the marginal overnight payoff versus production's 40. Re-clear the 15 previously studied September 11–25 EW5 books and freeze the following 22 calendar dates through the last observed same-writer trace on October 17 as a fresh window. Report paired PnL, impact sensitivity and removals of five days from each tail. Decision in research/grid_model/PROD_NIGHT_INCREMENT.md.

### HOLD grid-prod-night-midpoint
Keep EW5's 40 MW/z live. Against the accepted EW5 books, 50 lost €368/day over the first 15 matched dates and gained €367–€400/day over all 22 subsequently reserved dates at K = 0.02. The fresh paired t was 1.24–1.29 and the mean after dropping the best five days was −€242/day. Dropping the worst five gave +€751 to +€794/day. Canonical bounds 20261129T051143Z_dev_grid_prod_ew5_night_40_to_50_100df8 and 20261129T051149Z_dev_grid_prod_ew5_night_40_to_50_7fab55. Full results and the two source-replay comparisons belong in research/grid_model/PROD_NIGHT_INCREMENT.md.

### HYPOTHESIS summer-solar-winsor
An isolated extreme provider harms summer daylight solar MAE. Winsorize
the outer forecasts to the inner two and target at least one MDE on
the paired 2025–26 live summers.

### HYPOTHESIS summer-solar-reliability
Provider reliability changes by expected capacity factor. Weight each
provider by its recent causal MAE in the matching daylight bin and target
at least one MDE on the paired 2025–26 live summers.

### HYPOTHESIS summer-solar-calibration
The ensemble has conditional bias across summer solar capacity factors.
Shrink a causal median residual correction in each daylight bin and
target at least one MDE on the paired 2025–26 live summers.

### HYPOTHESIS summer-solar-price-shift
Apply the reliability-weighted solar correction to accepted summer book
prices using the fixed archive solar coefficient, with a 12 EUR/MWh collar.
Expect at least one MDE in summer 180 MW PnL if the physical correction is
tradeable. Check the same mechanism with perfect solar as a hindsight
diagnostic. Pre-registration in research/summer_solar/README.md.

### KILL summer-solar-winsor
On the four-provider mean, winsorizing outer provider values lost 4.89 MW
of paired MAE on the 2025–26 live summers and was tagged NOISE.
Run 20261129T054241Z_dev_summer_solar_f2c4d0.

### KILL summer-solar-calibration
On the four-provider mean, the shrunken daylight-bin median residual
lost 1.27 MW of paired MAE on the 2025–26 live summers and was tagged NOISE.
Run 20261129T054242Z_dev_summer_solar_c90697.

### KEEP summer-solar-reliability
Keep as a physical solar forecast candidate for trading research. GATE[dev]:
PASS on 2025–26 (+4.92 MW paired MAE, t=3.25; run
20261129T054612Z_dev_summer_solar_e0f8ac) and 2027 (+3.42 MW, t=1.97;
run 20261129T054614Z_dev_summer_solar_c2cd50). Late 2027 was positive but
NOISE and the archive sign was positive. Proceed to PnL replay.

### HYPOTHESIS summer-solar-intraday-shape
Fit capacity-normalized daylight residuals against provider contrasts and
the whole-day forecast shape from mature live observations. Target a
development MAE gain above the inverse-MAE ensemble, followed by live
transfer and exact re-clearing only if the development gate passes.

### KILL summer-solar-price-shift
The reliability-based shift lost at all three K values. At K=0.02 the
60 MW and 180 MW windows averaged −€32/day and −€131/day, respectively.
Late-summer 180 MW lost €285/day. Ex-best-five also lost at both caps.
Runs 20261129T054917Z_dev_summer_solar_price_shift_6a0b0d,
20261129T054957Z_dev_summer_solar_price_shift_b51edd and
20261129T055031Z_dev_summer_solar_price_shift_34025f.
Hindsight solar returned +€4,876/day on the 180 MW panel, so the next
experiment is a stronger signed-error forecast.
Run 20261129T054958Z_dev_summer_solar_price_shift_oracle_4d2c6c.

### HYPOTHESIS summer-solar-feasible-bias
Re-test the fixed upstream C2_12 daylight lagged-bias signal as a legal
submitted book using same-side cap headroom and tail tranche reallocation.
Target a positive 180 MW summer gain of at least one MDE that survives
all three K values and ex-best-five. Unlike a fill-based cap, the candidate
uses only opening constraints and the submitted book.

### KILL summer-solar-intraday-shape
The capacity-normalized ridge passed on 2025–26 (MAE improvement 40.50 MW,
t=2.26, run 20261129T055013Z_dev_summer_solar_c7fdab). The 2027 forecast
gate was NOISE and the fresh April 2028 error increased by 203.44 MW.
At K=0.02 accepted-book re-clear gained €366/day at 60 MW, lost €208/day
at 180 MW, and lost €358/day in July–September at 180 MW. The 180 MW
change lost at all three K values. Run
20261129T055223Z_dev_summer_solar_price_shift_shape_4f6323.

### HYPOTHESIS summer-solar-feasible-bias-combo
Re-test the published C2S8 combination with the same gate-legal book
transformation as the C2_12-only leg. Keep fixed gains and caps, check the
archive sign and all three K values, and use fresh 2028 settled curves as a
forward check of both fixed legs.

### HOLD summer-solar-feasible-bias
At 180 MW in 2027, the gate-feasible C2 leg gained €2,288/day at K=0.02
(t=2.03), passed dev at all K values, and kept €751/day after removing
the five best days. The July–September ex-best-five mean was negative.
Archive sign was positive. On 41 new dates through May 11, 2028 the
primary gain was €2,010/day, t=1.05, dev FAIL/NOISE, ex-five −€1,173/day.
Runs 20261129T055430Z_dev_summer_solar_feasible_bias_59043f and
20261129T060046Z_dev_summer_solar_feasible_bias_3f1713.

### HOLD summer-solar-feasible-bias-combo
The legal C2S8 book gained €3,013/day at 180 MW and €639/day at 60 MW at
K=0.02, with positive archive sign and both dev gates passing in the old
windows. July–September 2027 ex-five was negative. New 180 MW deliveries
through May 11 gained €2,655/day, t=1.25, FAIL/NOISE, ex-five −€979/day.
Hold for deployment and retain the fixed configuration as a research
candidate. Runs 20261129T055857Z_dev_summer_solar_feasible_bias_anomaly_a5de1a
and 20261129T060046Z_dev_summer_solar_feasible_bias_anomaly_211299.
