# Four-provider wind revision agreement
Registered before any arm was scored. This is a reconstructed, retrospective MW test on dev. The registered capture-verified study remains on HOLD. Backfilled rows were retrieved in a later game round. Compare the exact same archived issues to the same captured opening outlooks in both arms. A reconstruction can falsify this implementation on this cohort but cannot establish contemporaneous receipt.

Score the same 29 complete days, August 29 through September 26, 2025 UTC, pinned by the wind vintage coverage round/revision/release digest. The baseline is the full-extras native wind ridge from 8b774cb6822c, lambda 50. Use the observed opening provider values, installed capacity, thermal outlook, original three blended revisions and returning-outage calculation with notices filtered by simulated gate. Require both true issue times, four finite quarters per provider and technology, and all late hourly means within 0.1 MW of the opening outlook. Guard the game ID. The compressed job fixture contains hourly gate features only. Actual wind labels come from the matched settled release on the worker.

One flag adds a single coefficient times the within-day demeaned agreement indicator (+1 if all four wind revisions are positive, -1 if all negative, zero otherwise). Fit the unconstrained no-intercept coefficient on demeaned native wind residuals on the last 30 complete eligible days strictly preceding each gate, requiring the settlement release to have arrived before capture as well as the delivery day to have finished. Supply up to 60 calendar days of pre-panel gate features. With insufficient days or zero training variation, fall back to zero correction. No refit of the native wind head or spread map. Physical MW score only. No price or order inputs to the correction.

Independent native/off parity and causality are required. The primary endpoint is paired daily shape MSE gain. For a retrospective feasibility pass require dev PASS, positive gain both in unanimous-up and above-all hours, and gain remaining positive after dropping the five best days. Report daily bias, steep-ramp overlap, mixed and unanimous-down hours and signed blended-revision buckets. If there is no activation or coverage is incomplete, HOLD. If the mean gain is adverse or the verdict NOISE, KILL on this reconstructed panel. With a positive but concentrated or ambiguous result, HOLD. Fresh, capture-verified days with a paired day-block 95% lower bound above zero are required for confirmation. Separate frozen-map spread, fixed-price execution and re-clearing comparisons follow only after physical confirmation.

The notice feed reports row counts and a completeness flag. Sparse notices can carry complete=false; use the returned published versions as reconstructed, checking the declared count and filtering by publication time. This limits the interpretation of full feed to the full-feature ridge evaluated with these matched inputs.

## Verified remote decision

KILL on this reconstructed panel. The fixture SHA-256 was df88ff2f1d53e5ecceda2de5c55b31d49dc167f49ba550332edf7e70d37ceea2. All three runs used fingerprint 7357eb5e3257dcbb and passed causality. The authenticated Hub reported completed jobs. The downloaded summaries, raw artifacts and harness leaderboard/diagnose agree. The Hub pull exports summaries and artifacts only; the local ledger command returns empty.

| Dev arm | Run ID | Hourly shape RMSE |
|---|---|---:|
| Full-extras native | 20261129T005501Z_dev_full_feed_native_wind_286981 | 1,190.45 MW |
| Flag off | 20261129T005532Z_dev_wind_provider_revision_agreement_32e08f | 1,190.45 MW |
| Flag on | 20261129T005528Z_dev_wind_provider_revision_agreement_f8fddc | 1,196.33 MW |

Flag-off matched all timestamps, targets and predictions. Flag-on changed 672/696 predictions. On September 2 all 24 indicators were -1, so demeaning removed the entire correction. Mean error remained -312.40 MW and daily level RMS was 1,434.01 MW for both arms. Gain in daily shape MSE was -14,049.71 MW². Ten of 29 days improved. Both halves lost; removing the five best days gave -32,760.51 MW².

    GATE[dev]: FAIL vs 20261129T005501Z_dev_full_feed_native_wind_286981 | raw_Δ=-14049.7092 | trimmed_Δ=-19100.0309 | boot_p5=-31564.5675 | DM(lag=3) p=0.1816 | risk_adj_Δ=-15456.1141 | tail_Δ=+17656.7808 | cvar_ok=False(info)
    VERDICT: t=-1.37 vs req=1.70 (deflate n=1) | shrink_Δ=-14049.7092 (tried #1) | MDE=25608.0385  <- NOISE: t below required, do not chase

| Slice | Hours / days | Increase in shape MSE, MW² |
|---|---:|---:|
| Unanimous up | 171 / 20 | 12,494 |
| Unanimous down | 185 / 20 | 33,040 |
| Mixed or tied | 340 / 28 | 4,499 |
| Actual above all four | 195 / 20 | 14,261 |
| Above all, outside steepest ramps | 141 / 18 | 8,825 |

Only 61 of 195 above-all hours coincided with unanimous upward revisions (12 days); 98 were mixed and 36 unanimous down. Extreme signed blended-revision bins had little common support (over 750 MW up: 59 unanimous, 11 mixed; over 750 MW down: 13 unanimous, zero mixed). Prior slope and level studies overlapped this delivery window. No confirmation or economic comparison follows the failed endpoint. A distinct next attribution is the existing weighted wind revision's marginal contribution to daily bias and hourly shape, holding the native full-feature head fixed.

To reproduce from the dated cache, run the research submit.py prepare command with a temporary fixture path, then native with that path and off/on with the same path plus --baseline and the matched native ID. The helper uploads only the derived gate features, experiment module, job registry and three pinned model files. No bot order code runs.
