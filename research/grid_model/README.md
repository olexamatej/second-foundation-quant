# Modular Round 2 electricity auction model

**Independent result across 107 fresh days:** the combined book lost €4,110/day versus €615/day for the real team at K = 0.02. The new day-ahead forecast cut MAE to €5.60/MWh versus €13.94/MWh for the pinned producer. [500-day model and forward decision](FORWARD.md) · [Ten demand mechanisms](LOAD.md) · [Component comparisons](COMPONENTS.md)

## Protocol recorded before evaluation

Use the 393 complete original Round 2 delivery days from 2025-07-31 through 2026-08-27. Use the first 262 days to screen component mechanics, freeze the entire architecture, then confirm once on the last 131 days. Both windows are harness dev experiments. The actual published 60 MW cap determines all orders. Round 1 and the historical archive are optional transfer checks and do not enter fitting or feature selection here.

In order, estimate load, solar, wind, nuclear offers and remaining thermal capacity from the opening brief and releases available by its simulated gate. From those walk-forward predictions estimate higher-priced cleared supply and discretionary cleared bids. Use their forecasts to predict the day-ahead auction and balancing settlement separately. Estimate paired, historical, out-of-sample price errors by hour to price and size orders. All learning uses fully settled days through D−2. No production model inputs or output are consulted while selecting the architecture.

Within each component, compare each named correction in isolation against its physical or lagged anchor using paired daily mean absolute error and the harness dev gate with per-family Bonferroni adjustment. Try passing groups together. Freeze that combination if it passes, otherwise keep the strongest passing singleton by paired t. If none pass, retain the anchor. Confirmation does not change freezes. Archive all group runs including unsuccessful drivers. The ten demand candidates are intraday cycle, weekends, winter heating calendar, summer cooling calendar, provider contrasts, provider disagreement, within-day load shape, forecast solar yield, forecast wind conditions, and persistence of matured load forecast errors.

Record associations with forecast solar via conditional displacement, compare alternative low-price bands, and identify the limits of interpreting anonymous offers. With installed capacity, outages, provider forecasts, load and prices one can predict market state. The official feeds contain no grid-referenced air-temperature measurements, metered AC or heating, or fuel-tagged dispatch. The calendar/renewables features are explicit proxies.

The order policy optimizes conservative conditional filled spread using historical paired errors and a declared 0.028 EUR/MWh per MW impact scale. Compare to the sign-of-predicted-basis book. After the whole recipe is frozen, compare the frozen portfolio to the submitted team book on common parity-verified hours/days, with exact day-ahead re-clearing. The incremental RT sensitivity moves the observed settlement by −K times the change in signed team MWh. Evaluate K at 0.0087, 0.02, 0.028. Report dates, coverage, paired differences, drop-top-five and monthly signs. Compare any accessible production component one slot at a time only after isolation. Evidence of improved forecast accuracy alone does not promote a trading model. A live swap requires the repository's separate promotion gates.

The auction tests also re-clear the last fully mature book and the same weekday's prior public book after shifting by the opening forecast change in system net demand. The settlement tests include the contemporaneous structural auction forecast and the matured auction–settlement basis. Forecasts of flexible demand and fossil-priced offers use independent screens. A separate paired diagnostic compares common demand, wind, nuclear and thermal controls with and without expected solar.

## Results and reproduction

The [component report](COMPONENTS.md) gives all ten demand tests and all nine forecast outcomes. The [trading report](TRADING.md) gives the execution comparison, monthly signs, stress cases and solar displacement.

Run on the evaluation VM from a checkout with the pinned official dataset and supplemental data accessible. The supplemental archive is under `data/market_index/grid-r2-feeds-20260828`. The input capture modules accept a new destination and use read-only organizer endpoints.

```sh
export PYTHONPATH=.:kit
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
official=data/market_index/r2-official-20260828
feeds=data/market_index/grid-r2-feeds-20260828
out=data/grid-study-replay
python -m research.grid_model.study --official "$official" --feeds "$feeds" --outdir "$out" --runs-dir runs
python -m research.grid_model.interactions --study-dir "$out" --feeds "$feeds"
python -m research.grid_model.trading --study-dir "$out" --official "$official" --feeds "$feeds" --runs-dir runs
python -m research.grid_model.predict --frozen "$out/frozen.json" --official "$official" --feeds "$feeds" --replay-day 2026-08-27
```

For a new gate, pass `--brief opening.json` to the prediction command with the matured panel, gate-available notices and quotes, and the previously released curve feeds. For programmatic use, `sf_harness.strategies.grid_portfolio.forecast_gate` returns the candidate orders, the nine forecast series and the additive contribution of each enabled term.

One post-freeze follow-up keeps the new auction price and its execution policy, then replaces its expected settlement–auction spread with the reconstructed production spread. This tests the economically relevant relative price while keeping the limit-price center fixed. It is a retrospective follow-up to the confirmation-window spread diagnosis.

A separate fresh-context demand analysis distinguishes explanatory power for the level of electricity consumption from incremental accuracy over the organizer's opening forecasts. Its ten prespecified mechanisms are intraday occupancy, weekends, workweek transitions, winter, summer, expected darkness, forecast cloud attenuation, wind exposure, winter–wind interaction and recent same-hour demand. Each is screened against both an expanding settled-load mean and the four-provider opening consensus. The analysis uses the same earlier and later dev windows and cannot change the frozen trading model on the previously observed dates.

## Fresh Round 2 window

After the one-slot comparisons, a read-only status check identified later settled dates in the same game and revision. Before collecting their outcomes, we froze one primary candidate: keep the newly fitted day-ahead forecast and paired-error order policy and substitute the pinned selector's **absolute** settlement forecast. Evaluate 2026-08-28 through 2026-12-12 inclusive against the historical team receipts, the pinned execution policy and the clean-only policy. Coefficients and historical error samples can expand when observations mature. Feature groups, component choice and order settings remain fixed. Report the three incremental RT stress cases, full coverage, monthly signs and drop-top-five, with no reselection on this period.

The [post-freeze transfer report](TRANSFER.md) compares five production outputs directly, measures the PnL change for every accessible substitution and records which incumbent outputs had no like-for-like match. The private VM stores this replay and its hourly data at `data/market_index/grid-r2-study-20260828`. The original model run used the forecast implementation in commit `20add71`.

The [production gap analysis](PRODUCTION_GAPS.md) ranks like-for-like forecast errors and breaks the trading difference into direction, participation, volume and price impact. The four-way replay also holds each side of the forecast and execution comparison fixed.
