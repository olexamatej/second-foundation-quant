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
