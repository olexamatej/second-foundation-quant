# Marginal wind-revision value in the native MW head

Registered before scoring. Remote dev only. Baseline is the reconstructed full-extras wind ridge from 8b774cb6822c (lambda 50). Set just its wind_rev coordinate to its stored training mean in the treatment, equivalent to dropping that fitted standardized term. No refit, no changes to other technologies' heads, other inputs, spread ridge, DA anchor or order policy. The treatment is a diagnostic of that coefficient conditional on its correlated inputs. No model tuning.

Use three predeclared 29-day UTC delivery blocks, Aug 29–Sep 26, Sep 27–Oct 25 and Oct 26–Nov 23, 2025 inclusive. The first was used for agreement and ramp research. The second was examined for raw public weather error. The third is a retrospective replication for this hypothesis. These blocks do not share delivery dates but share the model fit and market. A pooled claim requires at least 24 complete eligible days per block, matching fingerprints, native/off prediction parity and a clean causality probe. Include only non-void active round/release pairs with complete opening wind and complete wind realisations. Reject inconsistent forecasts, timestamps or duplicate dates. Use 03:00 and 11:00 UTC provider issuances prior to the D−1 noon gate and require latest values to match the opening outlook. Both arms use the corrected D−1..D+1 notice window and identical publication cutoff. Inputs are backfilled; receipt at the original opening is unverified.

Primary is the native versus muted difference in squared hourly shape error after removing each day's mean residual. Separately measure squared daily mean error and total squared MW error, which equals their sum. Report all three by block, with positive native gain meaning muting increased error. Use a paired moving-day-block 95% interval for pooled differences (four consecutive days, resample within the three panels, 10,000 samples, seed 20261129). Measure absolute changes in MW forecasts, both ramp directions and actual above/below all four, plus the overlap of provider tails with steep ramps. Hindsight tags describe location only.

If native shape gain is positive in all blocks, remains positive after dropping its best five days, and its pooled 95% lower bound exceeds zero, record support for the existing term on these dates. Apply the same descriptive rule to daily level; report countervailing level and shape effects if present. A muted dev PASS meeting the symmetric replication rule supports removal for physical investigation only. With adequate coverage but weak or contradictory evidence, HOLD the component and report the paired interval. Flag parity failure or cohort mismatch invalidates the comparison. No execution test or new signal search in this experiment.

## Verified result

HOLD the component. Removing the blended wind revision worsened hourly shape on the matched days. The existing term's contribution to total wind MW accuracy was indistinguishable on this cohort. The registered threshold for a replicated shape benefit also required coverage in all three periods and a positive native gain after dropping its best five days. Both conditions failed.

All three remote runs passed the causality probe and shared fingerprint 343ec45f62a9abb0. The fixture SHA-256 was 4666bdebd7873420c3445b0983f9f09bad17e00ef11aef79fee9b531c78a3187. Flag-off reproduced all 1,584 timestamps, outcomes and predictions exactly. Muting the single coordinate changed all 1,584 predictions, averaging 184.18 MW in absolute magnitude.

| Arm | Dev run |
|---|---|
| Native | 20261129T010146Z_dev_full_feed_native_wind_44b702 |
| Flag off | 20261129T010208Z_dev_mute_blended_wind_revision_6fb8ea |
| Revision muted | 20261129T010213Z_dev_mute_blended_wind_revision_60a8ec |

    GATE[dev]: FAIL vs 20261129T010146Z_dev_full_feed_native_wind_44b702 | raw_Δ=-28285.1893 | trimmed_Δ=-23992.5921 | boot_p5=-51332.4924 | DM(lag=3) p=0.08333 | risk_adj_Δ=-46646.5649 | tail_Δ=-27792.8386 | cvar_ok=False(info)
    VERDICT: t=-1.76 vs req=1.67 (deflate n=1) | shrink_Δ=-28285.1893 (tried #1) | MDE=40039.0913  <- WORSE: significantly worse than baseline

| Available-day diagnostic | Native RMS, MW | Muted RMS, MW | Native MSE gain, MW² | Descriptive paired 95% interval, MW² |
|---|---:|---:|---:|---:|
| Daily level | 1,359.81 | 1,349.17 | −28,819 | [−114,133, +78,625] |
| Within-day shape | 1,274.40 | 1,285.45 | +28,285 | [+12,226, +64,137] |
| Total | 1,863.65 | 1,863.51 | −534 | [−88,417, +127,972] |

| Delivery block, inclusive | Eligible days | Native level gain, MW² | Native shape gain, MW² |
|---|---:|---:|---:|
| Aug 29–Sep 26 | 29/29 | −83,681 | +34,968 |
| Sep 27–Oct 25 | 29/29 | +4,207 | +26,776 |
| Oct 26–Nov 23 | 8/29 | +50,335 | +9,531 |

The public round index and detail endpoints confirmed 29 complete current releases in the last block. Only October 26 through November 2 had opening outlooks (24 hours each); all 21 later round records lacked the brief. The worker's matched panel ends on the same day. Capture coverage of eight days falls short of the registered minimum of 24. The original vintage export documents pre-gate issuance; contemporaneous receipt remains unverified. All three blocks use one trained model.

The native term improved shape loss on 39/66 days. Dropping the *native term's* five best days leaves −576 MW²/day. The opposite orientation in the harness's drop-top-five line removes the muted candidate's best days; it answers a different question. Native shape gain was +61,422 MW² on 515 above-all hours (52 days), −34,146 on 403 below-all hours (45 days), +54,694 on 195 steep rising hours and +47,998 on 201 steep falling hours. The steep-ramp subsets overlap 144 above-all and 107 below-all hours. These are hindsight attributions. No bid, fill, EUR/MWh or PnL effect was measured.

The corrected notice window changed returning-outage features on 288/696 hours in the first panel. Comparing the two saved native forecast artifacts confirmed a constant daily prediction shift on 12 days, with within-day variation below 1e-12 MW. This preserves the first panel's native hourly shape score while changing some daily levels. Evaluate future level comparisons on identically reconstructed notices.

Reproduce with the study submit.py prepare/native/off/muted commands against the same fixture; pass the native run ID as --baseline for off and muted. review.py takes the pulled runs directory followed by the three run IDs above. The Hub job records, summaries, artifacts, leaderboard and diagnose outputs agree. The local ledger command on the downloaded folder is empty because pull transfers summaries and artifacts.
