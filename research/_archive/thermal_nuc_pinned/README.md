# Nuclear return attribution on the all-hours selector

## Preregistration

Pinned selector and model source: 8b774cb6822c96e2963fbfbdf4bcc63aaacd08a9. The default policy is v2rs-kguard-nosolar-thermal-nuc. The later night filter is absent. The experiment slug is thermal-nuc-pinned-archive. This registration precedes this comparison. The earlier wind-on and night-filtered research informed the hypothesis.

The question is whether the nuclear return correction improves archive PnL at published prices after the aggregate returning-outage input and the other enabled components. Predict a positive on-minus-off mean concentrated on hours with positive gate-known returning nuclear GW. No coefficient is tuned. No assertion about live accepted books follows from this test.

Use MetaCentrum, market_historical, dev, 2023-07-01 inclusive to 2024-12-31 exclusive UTC. Run separate panels at symmetric 60 and 180 MW with ten orders per side. The same days and events appear at both caps. Freeze training, chronological warm-up, input archive, state seed/masks, lag, drift K=0.5, physical solar off, wind and fuel off, V2 extras on, V2 beta=1, split offset=20 and fraction=0.5. Preserve the aggregate outage input. Causality on in all arms.

For each cap the baseline delegates directly to live_bots.active.fit_predict. A temporary observer hashes the returned ordered side/price/MW arrays, with a separate hash for zero-exposure hours; it returns the same arrays. The default-off wrapper leaves the selector's _thermal_active true; the disable_thermal=true arm overrides that one attribute only within fit_predict. Gate each against the same baseline. Require flag-off [IDENTICAL] and equal full action digests. Require equal zero-exposure digests even with the flag on. Use product exposures only to classify finished predictions. All state and all other code are shared by design via identical isolated bundles and separately initialized jobs.

Report eligible hours/days, positive nuclear hours/days, distinct contributing notice event IDs, changed fills by exposed/unexposed hours, dates with trades and positive/negative/flat months. Check matched fingerprints, period IDs, default parity and causal probes; failed integrity checks mean HOLD. For removal, use the actual off-minus-on gate and verdict. Evidence for the archive mechanism requires on-minus-off positive at both caps after removing its five best days, with unchanged zero-exposure books. A clean positive dev gate for removal with matching localization argues against the archive mechanism. Mixed, sparse or inconclusive evidence means HOLD. A historical sign is insufficient for a live change. Live evidence requires gate-known writer inputs, accepted receipts and curve re-clearing with the repository K grid.

The first job labeled 180 MW returned exactly the 60 MW action hash, 60 MW data fingerprint and fills bounded by 60 MW. Exclude that reference and its parity attempt from 180 MW evidence. Before the corrected comparison, bind the same preregistered cap inside the isolated worker process before split loading. Assert both caps in every scored row, the caps and ten-rung constraint in every warm-up/scored brief, and the effective model settings. Require a different fingerprint from the 60 MW panel. This correction changes the transport of the registered configuration.

## Live evidence available

The failover dashboard returned one complete, nonvoid round per UTC day from 2025-09-21 through 2025-10-08 for game 652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de, history revision 0. All 18 rounds had 24 products, 24 outlook records, 60 MW caps and 24 published team hours. Each round's execution endpoint returned unavailable with no submission or settlement revision. Example round b5e98d56-78dc-44bd-b329-dbd10ff6cd19. The underlying reads were GET api/agent/v1/rounds?day=YYYY-MM-DD, GET api/agent/v1/rounds/{id}, and its links.execution on sf.krejzac.cz.

The worker can have the captured market SQLite without the writer's separate feeds and order logs. A dev harness run using that staged SQLite (20261129T002512Z_dev_native_wind_MW_2e2baa) reported zero extras days and zero days with ten eligible prior-morning settlements among 29 scored dates from 2025-08-29 to 2025-09-26. Six of these dates overlap our 18-day window. Under the pinned lag gate that reconstruction cannot exercise the nuclear spread adjustment on those dates. The missing live evidence is the writer's gate-time feed snapshot, settlement history and native stores, tied by round and revision to the accepted orders. Live re-clearing also requires the original curves and removal of our own accepted orders.

During the worker change the 60 MW parity retry returned a different data fingerprint from its baseline. The harness rejected the pair. Re-run the 60 MW series with the same explicit in-process window and constraints used by the corrected 180 MW series. Compare only within a cap on identical fingerprints and date lists.

The hub also returned an existing pinned-selector market_full dev baseline, 20261129T003406Z_dev_bot_active_76b32d, fingerprint 1887f7a70b2c4cfe. Its verified summary covers 210 live days and zero archive days from 2025-04-01 through 2025-10-27, including all 18 public rounds above. It confirms the worker can load the live market snapshot when bound correctly. Its score and daily artifact do not identify accepted revisions or a nuclear on/off pair.


## Verified archive decision

KILL removal of the nuclear correction on this archive and parent. Both removal gates failed with WORSE. The sign check favors retaining thermal. Fresh live accepted-book PnL and the re-clearing gate remain unresolved.

| Symmetric cap | Thermal on minus off, €/day | After dropping five best on-minus-off days, €/day | Months positive / negative / flat | Hours with changed signed fill | Days with changed signed fill |
|---|---:|---:|---:|---:|---:|
| 60 MW | +779.17 | +440.38 | 12 / 4 / 2 | 483 | 70 |
| 180 MW | +2,049.92 | +1,175.63 | 12 / 4 / 2 | 703 | 78 |

Both panels cover 549 complete archive delivery days, 2023-07-01 through 2024-12-30 UTC, with trades every day in both arms. Exactly 1,546 of 13,176 products have positive returning nuclear GW, clustered on 85 days and 43 distinct notice event IDs. Zero-exposure books matched byte for byte on all 11,630 remaining products. Each cap has identical ordered books between the reference and default wrapper. Each summary records a completed causality check.

At 60 MW, the 483 changed fills comprise 184 products with opposite signed positions, 238 with a changed same-side position, and 61 with only one arm filled. At 180 MW the corresponding counts are 184, 455 and 64. These are fixed-DA signed fills, in hourly products. A same-side difference can arise through intended quantity or limit placement. Most days were unaffected, the harness trimmed mean was zero, and the second half had a smaller raw effect at both caps.

Against the independently saved 60 MW night-filtered archive runs 20261129T002005Z_dev_thermal_nuc_attrib_9d3843 and 20261129T002005Z_dev_thermal_nuc_attrib_69cf7b, each corresponding arm had identical signed fills on all 9,882 products starting at 06–23 UTC. The all-hours selector contributed an additional €60,376.69 of on-minus-off gain during 00–05 UTC. Older wind-on historical curve research and the later night-filtered observed-price comparison are different experiments.

The archive scorer fills at recorded DA and uses realised minus DA without a counterfactual auction or self-impact charge. No scoring K was applied. Fits and bid sizing use the pinned policy. The gate below is oriented as removal minus reference. The table above reverses that orientation and removes the five most favorable days for retaining thermal.

## Saved run evidence

### 60 MW

Panel fingerprint bbdd4143a2a66335.

- Base [20261129T003842Z_dev_pinned_thermal_reference_368976](../../runs/summary/20261129T003842Z_dev_pinned_thermal_reference_368976.json), hub job 20181ccecc2440dfb6eb2be73f5f07ec.
- Parity [20261129T004349Z_dev_pinned_thermal_audit_3e05f2](../../runs/summary/20261129T004349Z_dev_pinned_thermal_audit_3e05f2.json), hub job d6aa4ad9b8b2468681ced7a972965fa9.
- Off [20261129T004349Z_dev_pinned_thermal_audit_e37687](../../runs/summary/20261129T004349Z_dev_pinned_thermal_audit_e37687.json), hub job 4a5b5d0304fc47e3969750d409a12d57.

```text
GATE[dev]: FAIL vs 20261129T003842Z_dev_pinned_thermal_reference_368976 | raw_Δ=-779.1695 | trimmed_Δ=+0.0000 | boot_p5=-1213.1741 | DM(lag=5) p=0.001641 | risk_adj_Δ=-812.3886 | tail_Δ=+226.4252 | cvar_ok=True(info)
VERDICT: t=-3.16 vs req=1.65 (deflate n=1) | shrink_Δ=-779.1695 (tried #1) | MDE=612.0134  <- WORSE: significantly worse than baseline
```

### 180 MW

Panel fingerprint b6ed87ce8e3eb2a1.

- Base [20261129T003407Z_dev_pinned_thermal_reference_892a6f](../../runs/summary/20261129T003407Z_dev_pinned_thermal_reference_892a6f.json), hub job 9cef47af325242aabf7cd81a61b2c711.
- Parity [20261129T003804Z_dev_pinned_thermal_audit_728332](../../runs/summary/20261129T003804Z_dev_pinned_thermal_audit_728332.json), hub job 575102e7fa13432a98412ab4eba20067.
- Off [20261129T004338Z_dev_pinned_thermal_audit_ca46ef](../../runs/summary/20261129T004338Z_dev_pinned_thermal_audit_ca46ef.json), hub job c1eaf6706c5845108636011db5b5cd92.

```text
GATE[dev]: FAIL vs 20261129T003407Z_dev_pinned_thermal_reference_892a6f | raw_Δ=-2049.9167 | trimmed_Δ=+0.0000 | boot_p5=-3205.8916 | DM(lag=5) p=0.00198 | risk_adj_Δ=-2146.7713 | tail_Δ=+371.2021 | cvar_ok=True(info)
VERDICT: t=-3.11 vs req=1.65 (deflate n=1) | shrink_Δ=-2049.9167 (tried #1) | MDE=1639.1244  <- WORSE: significantly worse than baseline
```

Next, test whether nuclear exposure predicts a spread residual after matching aggregate returning MW, headroom and regime, using writer-captured gates and paired accepted revisions. Separate forecast accuracy on all eligible products from changes in executable fills. Use whole-book re-clearing on the live curves before drawing a deployment conclusion.
