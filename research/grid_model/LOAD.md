# Round 2 electricity demand

Five gate-time demand blocks reduced confirmation MAE from **3,437.93 to 1,073.54 MW** against an expanding historical mean. The opening four-provider mean already scored **703.15 MW**. The only block that passed its initial screen against that stronger anchor was expected daylight, and its confirmation gain was **0.02 MW** (`t = 0.003`, `NOISE`). [Full results and hourly example](load_physics.json)

## Ten demand drivers

The screen scored 232 UTC dates from 2025-08-30 to 2026-04-18 after a 30-day warmup. Each day-ahead fit used observed demand through D−2. The historical anchor is the expanding mean across all observed hours through D−2. The opening anchor averages the available load forecasts and uses the historical mean if they are all missing. Both anchors tested the same ten blocks individually at one-sided α = 0.005. Positive Δ means a reduction in the average daily MAE. The paired gate required `t ≥ 2.60` and a positive moving-block bootstrap lower bound. [Model and evaluation code](load_physics.py)

| Driver | What varies at gate closure | Historical mean Δ MW / t | Opening mean Δ MW / t | Run summaries |
|---|---|---:|---:|---|
| Daily activity | Two daily clock harmonics represent recurring intraday demand patterns consistent with occupancy and economic activity. | **+1,429.34 / 27.85 ✓** | +1.28 / 0.51 | [Historical](../../runs/summary/20261129T031011Z_dev_grid_component_demand_mw_load_physics_historical_screen_daily_activity_0b31a3.json), [Opening](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_opening_screen_daily_activity_01ffc5.json) |
| Weekend activity | Saturday and Sunday indicators for all hours and separately for 07:00–18:59 UTC. | **+382.19 / 15.31 ✓** | −1.45 / −0.77 | [Historical](../../runs/summary/20261129T031011Z_dev_grid_component_demand_mw_load_physics_historical_screen_weekend_activity_151b15.json), [Opening](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_opening_screen_weekend_activity_ced64f.json) |
| Schedule transitions | Separate indicators for Friday and Sunday 17:00–22:59 and Monday 05:00–10:59 UTC. | **+42.20 / 6.27 ✓** | −2.68 / −1.34 | [Historical](../../runs/summary/20261129T031011Z_dev_grid_component_demand_mw_load_physics_historical_screen_schedule_transitions_eb9827.json), [Opening](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_opening_screen_schedule_transitions_4f2821.json) |
| Winter demand | Unitless seasonal intensity from zero to one, peaking around the December solstice. | +16.37 / 0.43 | +13.31 / 0.89 | [Historical](../../runs/summary/20261129T031011Z_dev_grid_component_demand_mw_load_physics_historical_screen_winter_demand_333137.json), [Opening](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_opening_screen_winter_demand_445191.json) |
| Summer demand | Unitless seasonal intensity from zero to one, peaking around the June solstice. | +36.34 / 2.43 | +3.91 / 0.46 | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_summer_demand_0687ff.json), [Opening](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_opening_screen_summer_demand_7749e9.json) |
| Expected darkness | Difference between the historical and seasonal probabilities of daylight at the same UTC hour. Solar yield at or above 5% of the daily forecast peak signals daylight. | **+76.96 / 3.93 ✓** | **+6.73 / 3.01 ✓** | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_daylight_lighting_27ceff.json), [Opening](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_daylight_lighting_4b9e43.json) |
| Cloud and illumination proxy | Relative solar yield shortfall against the seasonal same-hour forecast norm during expected daylight. | −2.08 / −0.04 | +7.96 / 2.13 | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_cloud_illumination_cb38e5.json), [Opening](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_cloud_illumination_9cf1c7.json) |
| Wind exposure proxy | Forecast wind MW per installed MW, measured as a deviation from the historical same-hour yield. | +12.26 / 1.55 | +0.54 / 0.29 | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_wind_exposure_407613.json), [Opening](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_wind_exposure_2a8077.json) |
| Winter wind proxy | Wind yield deviation weighted by the cold-calendar intensity, with possible relevance to building exposure. | +13.45 / 0.98 | −3.91 / −0.49 | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_winter_wind_f7a93b.json), [Opening](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_winter_wind_86caff.json) |
| Recent load | Same-hour observed MW over D−2 to D−8 versus the long-run norm, and D−2 versus that seven-day mean. | **+104.92 / 3.32 ✓** | +13.26 / 1.69 | [Historical](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_recent_load_ac4031.json), [Opening](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_recent_load_9e603c.json) |

The screen shows strong recurring hourly and weekly demand patterns. The UTC calendar proxies can pick up other activity that coincides with the designated workweek hours. The renewable outlooks reflect forecast conditions and the response of the generation fleet. Location, measured weather and end-use metering are unavailable, and the panel covers roughly one annual cycle. Estimating occupancy, lighting, heating or cooling effects would require direct observations and a design that isolates their variation.

## Frozen confirmation

The historical-anchor combination passed the screen with a 2,140.61 MW MAE reduction (`t = 42.98`). Expected darkness alone was the opening-anchor combination. Both recipes then predicted 2026-04-19 through 2026-08-27, 131 days in the dev zone, with the feature sets fixed and coefficients updated through D−2. [Historical screen combination](../../runs/summary/20261129T031012Z_dev_grid_component_demand_mw_load_physics_historical_screen_combined_cb9f37.json), [Opening screen combination](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_screen_combined_be4437.json)

| Anchor | Baseline MAE | Frozen MAE | Gain | Confirmation |
|---|---:|---:|---:|---|
| Historical mean | 3,437.93 MW | 1,073.54 MW | +2,364.39 MW | PASS, `t = 40.85` · [Baseline](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_historical_confirmation_baseline_88b756.json), [Frozen](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_historical_confirmation_frozen_0f6375.json) |
| Opening provider mean | 703.15 MW | 703.13 MW | +0.02 MW | FAIL, `t = 0.003` · [Baseline](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_confirmation_baseline_8d8b96.json), [Frozen](../../runs/summary/20261129T031013Z_dev_grid_component_demand_mw_load_physics_opening_confirmation_frozen_43a374.json) |

## One delivery day

Sunday 2026-04-19 was the first confirmation date and the predetermined example. Each column below is an additive forecast decomposition in MW, averaged over all 24 UTC hours. Daily activity mainly shifts load between hours. In the historical model it adds 3,867.70 MW at 12:00 UTC and subtracts 994.21 MW at 06:00. The weekend block makes the largest downward adjustment to the day's mean. [Hourly decomposition and evidence IDs](load_physics.json)

| Forecast term | Historical mean anchor | Opening mean anchor |
|---|---:|---:|
| Anchor | 18,568.10 | 16,024.76 |
| Daily activity | 0.00 | — |
| Weekend activity | −2,392.91 | — |
| Schedule transitions | +75.66 | — |
| Expected darkness | −132.95 | −60.30 |
| Recent load | −884.68 | — |
| **Forecast mean** | **15,233.22** | **15,964.46** |
| Observed mean | 15,943.55 | 15,943.55 |
