# PnL response to submitted order size

## Protocol

Pin the VM's matched archive through July 28, 2027. Study July 31, 2025 through November 22, 2026 at 60 MW and November 23, 2026 through July 28, 2027 at 180 MW, on harness dev. Compare the actual submitted ladder with 25%, 50%, 75%, 100% and a request for 200% of each original order. Hold the limit prices and other participants' orders fixed. Bound each side proportionally by the original product cap, floor changed quantities to the executable tick and omit subminimum orders. Half to full is the doubling contrast. Full to requested double measures feasible expansion from the actual position.

Accept a day only if the original book reproduces the released auction and fills and agrees with settlement receipts. Use exact day-ahead re-clearing. Adjust settlement by −K times the change in signed net MWh from actual, with K = 0, 0.0087, 0.02 and 0.028 EUR/MWh per MW. Zero isolates the auction and fill effects. Compare paired daily full versus twice half and compare each additional quarter's PnL. Report absolute filled net MWh to distinguish orders from exposure.

For a single prospective sizing rule, compare the realized full-minus-half increment on the prior 28 consecutive same-phase days fully matured by gate and D−2 or older. Use the primary K = 0.02 labels at all scoring stresses. Use half size when that mean is negative, otherwise full size, with full size during warm-up or incomplete history. Do not choose a window length or trigger from the outcomes. An adaptive candidate advances only if it clears the dev gate and the team live shipping criteria. Otherwise retain the actual sizing. This is a dev replay of evolving as-played policies. Any shipping decision also requires independent fresh evidence and a nonnegative history check.

## Results

At K = 0.02, doubling submitted quantities from half to full nearly doubled the absolute net MWh filled. PnL increased **1.59× at 60 MW** and **1.64× at 180 MW**. The second half earned €937/day and €835/day respectively. Both increments were positive on average, with paired t statistics of 1.29 and 0.73 for full versus half. The curvature estimate is more precise than the absolute return to taking extra exposure.

![Average PnL by order size in both competition phases at K = 0.02](size-response.png)

| Average PnL at K = 0.02 | 25% | 50% | 75% | 100% as submitted | Request 200%, capped |
|---|---:|---:|---:|---:|---:|
| 60 MW · 480 days | €883 | €1,598 | €2,148 | €2,535 | €2,499 |
| 180 MW · 248 days | €714 | €1,309 | €1,780 | €2,144 | €2,269 |

All figures in the table are EUR/day. At 60 MW the four successive quarters earned €883, €715, €550 and €387/day. At 180 MW they earned €714, €595, €472 and €364/day. Absolute hourly net fills summed to 459 versus 917 MWh/day at half and full size in the 60 MW phase, and 283 versus 566 MWh/day in the 180 MW phase. Every day in each window passed receipt and curve parity. Each comparison uses only days within its own phase. Different market conditions and changes to the submitted strategy prevent interpreting the difference between phases as the causal effect of the cap. [60 MW run IDs](runs_60.json) · [180 MW run IDs](runs_180.json)

### How much comes from each price?

For a signed hourly fill q, the scorer values q × (settlement − auction price). Increasing a buy can raise the auction price on every filled MWh, and increasing a sell can lower it. A resize can also change which limit orders fill. The K stress adds a second effect by moving settlement against the change in net position. The actual-size book keeps its observed settlement at every K. Other participants' orders stay fixed in every replay.

| Settlement response K (€/MWh per MW) | Full ÷ half, 60 MW | Full − twice half, €/day | Full ÷ half, 180 MW | Full − twice half, €/day |
|---|---:|---:|---:|---:|
| 0, auction re-clearing only | 1.88× | −155 | 1.93× | −81 |
| 0.0087 | 1.74× | −375 | 1.79× | −252 |
| 0.0200 | 1.59× | −660 | 1.64× | −474 |
| 0.0280 | 1.49× | −863 | 1.55× | −631 |

At the primary K, the matched daily full-minus-twice-half contrast has approximate 95% Newey–West intervals of −€710 to −€611/day at 60 MW and −€619 to −€328/day at 180 MW. These intervals describe sampling uncertainty conditional on the counterfactual pricing model. Most of the modeled shortfall at K = 0.02 comes from settlement impact. The auction and fill component at K = 0 alone also falls below proportionality in both phases. [60 MW half-size eval](../../runs/summary/20261129T043312Z_dev_order_size_response_737e9c.json) · [180 MW half-size eval](../../runs/summary/20261129T043235Z_dev_order_size_response_d500a9.json)

### Can we use it?

Use the expected incremental EUR of the next executable tranche as the sizing criterion. A decline in EUR per MWh still pays when incremental EUR remains positive. Re-clearing past curves allows estimation on settled examples. At the gate the decision requires a forecast of the incremental return using information available by then.

**Requesting double from the actual book** increased offered volume by only 4.4% at 60 MW and 26.7% at 180 MW after per-side limits. At K = 0.02 it changed PnL by −€36/day (t −0.36) and +€125/day (t 0.07). At 180 MW the gain ranged from +€537/day at K = 0.0087 to −€167/day at K = 0.028. Removing its five best daily differences gave −€1,191/day at K = 0.02. A blanket increase has no demonstrated advantage. [60 MW capped expansion](../../runs/summary/20261129T043354Z_dev_order_size_response_7fd959.json) · [180 MW capped expansion](../../runs/summary/20261129T043256Z_dev_order_size_response_be559b.json)

**KILL the 28-day rule.** Recent losses on the second half failed to predict when cutting it would help. Each stress produced a negative average change. At K = 0.02 the rule did improve mean PnL in the worst 10% of days, while lowering total EUR, the team objective. The result provides no reason to advance this policy to a history check or to live trading. [60 MW adaptive eval](../../runs/summary/20261129T043407Z_dev_order_size_response_7ff22a.json) · [180 MW adaptive eval](../../runs/summary/20261129T043308Z_dev_order_size_response_9f3652.json)

| Adaptive minus actual sizes | Δ €/day at K = 0.0087 / 0.02 / 0.028 | t at K = 0.02 | Δ €/day excluding best five, K = 0.02 | Positive / negative / flat months, K = 0.02 |
|---|---:|---:|---:|---:|
| 60 MW | −679 / −616 / −572 | −1.38 | −1,064 | 4 / 9 / 4 |
| 180 MW | −486 / −475 / −468 | −1.04 | −869 | 1 / 4 / 4 |

## Reproduction

Run on the VM with the matching panel, merged official archive and supplemental curve feeds. Use the canonical VM runs directory for both invocations.

```sh
for cap in 60 180; do
    python -m research.order_size_response.replay --cap "$cap" --panel "$panel" \
        --official "$official" --feeds "$feeds" --runs "$runs" --output "runs_$cap.json"
done
```

### Adaptive dev gates at K = 0.02

60 MW

```text
GATE[dev]: FAIL vs 20261129T043236Z_dev_order_size_response_1b9e12 | raw_Δ=-616.3254 | trimmed_Δ=-279.8816 | boot_p5=-1369.6870 | DM(lag=5) p=0.1672 | risk_adj_Δ=+1931.6174 | tail_Δ=+9870.2128 | cvar_ok=True(info)
VERDICT: t=-1.38 vs req=1.65 (deflate n=1) | shrink_Δ=-1458.8515 (tried #6) | MDE=1107.3528  <- NOISE: t below required, do not chase
```

180 MW

```text
GATE[dev]: FAIL vs 20261129T043216Z_dev_order_size_response_8bb3ff | raw_Δ=-475.1820 | trimmed_Δ=-68.9540 | boot_p5=-1331.1017 | DM(lag=4) p=0.2995 | risk_adj_Δ=+205.2384 | tail_Δ=+3329.2657 | cvar_ok=True(info)
VERDICT: t=-1.04 vs req=1.65 (deflate n=1) | shrink_Δ=-1338.5786 (tried #6) | MDE=1136.1541  <- NOISE: t below required, do not chase
```
