# Frozen solar ridge through November 3

The next scheduled delivery day at the organizer was November 4, 2026. Its GET-only data confirmed November 1–3 were complete and unvoided. Freeze June 25 through November 3 as the remaining settled date range after the prior test, with no outcome-based date choice.

Use the identical 163-day model fit and the HB14 reference policy used in the prior test. Accept captured opening briefs and official complete releases only. Match all opening provider values against the archived latest pre-gate forecast at 0.1 MW per product and include the native outage feed. Reuse cached organizer snapshots where possible. Pull missing forecasts by date and outage vintages in three-day read-only requests. For adjacent outage windows, use the union of relevant versioned events and filter to gate-known publications in the replay. A check on all 61 dates of the preceding April–June window reproduced the exact hourly returning-outage feature from the dedicated daily extracts.

The fitting cutoff, coefficient search, forecast-to-spread mapping and native order path stay frozen. Report actual game caps separately from the pinned HB14 policy’s own cap. Each pair is scored at recorded prices. The June 25–November 3 comparison is the marginal test, with combined April 25 onward numbers descriptive only. Earlier dates predate the frozen fit or entered its training window and therefore supply no further forward test of this specific model.

[Prior variance replay](delivery_energy_variance.md) · [Replay implementation](../../../sf_harness/strategies/solar_energy_ridge.py)

## Results

All **132 of 132** dates qualified, with complete captured opening briefs, native full feeds, latest-vintage parity and settled solar labels. All had an actual game cap of 60 MW, which also matches the pinned selector cap. The frozen model ID matched the earlier windows at `39f7f7cf11d8`. The four new runs share data fingerprint `5fe7b121a2c15341`. Flag-off matched every daily score and the hourly fills and PnL. The causal runs passed the causality probe.

| Scope | Days | Daily RMSE, native → ridge (MWh) | Mean PnL delta (EUR/day) | Delta after removing five best days |
|---|---:|---:|---:|---:|
| Apr 25–Jun 24, previous | 61 | 31,930 → 31,409 | −1,201 | −4,190 |
| Jun 25–Nov 3, expanded | 132 | 28,778 → 28,030 | +1,236 | +97 |
| Apr 25–Nov 3, pooled forward dates | 193 | 29,811 → 29,140 | +466 | −541 |

The count including the original 74 development dates is **267 distinct scored days**. The 193-day pooled physical RMSE fell **2.25%**, compared with 29,863 MWh for the constant bias adjustment. The forecast error standard deviation fell from 29,871 to 29,216 MWh and mean signed error fell from +1,014 to +79 MWh (forecast minus realised). The physical result replicated across both forward windows.

In the expanded 132-day window, all six calendar-month slices were positive, with partial June and November. Both halves were positive. The five best dates still accounted for about 92% of the net gain, leaving only +€97/day when removed. The t threshold was met, and the binding bootstrap fifth percentile missed by **€1.63/day**. The 95% descriptive paired moving-block interval for mean PnL delta was **−€181 to +€2,460/day**. For the pooled 193 days the interval was **−€1,161 to +€2,082/day**, and seven of eight calendar-month slices were positive. The pooled figures are descriptive across matching completed evaluations.

Daily PnL sample variance was **2.5% higher** in the 132-day extension, with a paired seven-day block 95% ratio interval of **0.96–1.14**. The average of the worst decile improved from −€53,153 to −€51,984/day in the extension. On all 193 later days the variance ratio was **1.065**, interval **0.97–1.19**. The two forward periods therefore do not establish that overall PnL variance increased. Downside improved on the extension and worsened on the first later block.

Perfect daily energy improved the extended replay by **€16,379/day**, with the same recorded-price HB14 lens. Preserve the ridge as a parallel physical forecast. Leave the fixed order correction off. The extended gate was narrowly negative and the pooled gain disappears after dropping five days. All evidence here is recorded-price 60 MW replay.

| Arm | Extended run |
|---|---|
| Native | 20261129T025453Z_dev_bot_active_44c7a2 |
| Perfect daily energy | 20261129T025447Z_dev_solar_daily_energy_oracle_9f9204 |
| Flag off | 20261129T025648Z_dev_solar_daily_energy_ridge_507b77 |
| Flag on | 20261129T025650Z_dev_solar_daily_energy_ridge_706c50 |

```text
GATE[dev]: FAIL vs 20261129T025453Z_dev_bot_active_44c7a2 | raw_Δ=+1236.3206 | trimmed_Δ=+650.9862 | boot_p5=-1.6327 | DM(lag=4) p=0.09829 | risk_adj_Δ=+1029.4512 | tail_Δ=+3701.9867 | cvar_ok=True(info)
VERDICT: t=1.67 vs req=1.66 (deflate n=1) | shrink_Δ=+1236.3206 (tried #1) | MDE=1846.7036
```
