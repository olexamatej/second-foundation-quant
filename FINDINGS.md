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
