# After the component freeze

The best one-slot trading result on the 131 comparison days came from keeping the new auction forecast and conditional order policy and using production's absolute settlement forecast. At K = 0.02 it earned €9,559/day versus €1,721/day for the fully new model. The paired gain was €7,838/day (t = 2.40), or €4,017/day after removing the five best gains. The actual books earned €5,678/day on these dates. The winning slot was identified on this window, so the subsequent 107-day test is the independent evaluation of this choice. [One-slot results](production_transfer.json)

## Isolated substitutions on the same 131 days

Each row changes one component inside the fully new model. Coefficients in downstream models stay fixed at their original walk-forward values. Changes to load, solar, or wind also reprice the matured public curves. The execution policy rebuilds its historical forecast errors from the corresponding substitute, with only mature errors used at each gate.

| Production output substituted | New model MAE | Production MAE | Trading EUR/day after substitution, K = 0.02 | Difference from fully new book EUR/day | Paired trading t |
|---|---:|---:|---:|---:|---:|
| Demand, MW | 703.15 | 688.74 | 1,559 | −162 | −0.48 |
| Solar, MW | 1,314.04 | 1,298.49 | 2,439 | +717 | 1.31 |
| Wind, MW | 1,779.76 | 1,659.65 | 2,216 | +495 | 0.96 |
| Day-ahead, EUR/MWh | 8.92 | 14.94 | 2,531 | +809 | 0.67 |
| Absolute settlement, EUR/MWh | 46.94 | 48.44 | 9,559 | +7,838 | 2.40 |

Production wind passed the family-adjusted forecast improvement gate. The production settlement substitution had worse absolute error in this sample and better trading PnL. The pinned implementation exposes no independently comparable nuclear offer, remaining thermal capacity, cleared fossil-offer or cleared flexible-demand forecast. Its nuclear outage overlay adjusts price and its thermal model forecasts total availability. [Component and execution run IDs](production_transfer.json)

## Two different price substitutions

We also placed the new auction price in the pinned production order policy, preserving that policy's spread, sizes, night exclusions and ladder. On all 131 parity-verified days at K = 0.02, that change scored €5,696/day against €6,379/day for the reconstructed policy (−€683/day, t = −1.62). The historical order writer's final per-hour price-center trace was unavailable; the comparison therefore uses two identically reconstructed policies. [Reverse transfer](reverse_transfer_rerun.json) · [Trace coverage](reverse_transfer.json)

A separate diagnostic transferred production's *relative* spread while leaving the new auction price and execution rule intact. At K = 0.02 that earned €5,948/day, €270/day above actual receipts and €4,227/day above the fully new book. With absolute settlement substituted, the model buys or sells against a fair value that is independent of its own auction-price estimate. A better auction-price estimate can therefore change the predicted edge. With relative spread substituted, shifting the auction estimate also shifts the implied settlement estimate by the same amount. [Relative-spread comparison](spread_transfer.json)

## Production provenance

The reconstruction used pinned selector `e8c7c4e61f0017a078771e08acc1069e11e25410` with its code-default configuration, original per-round opening briefs, archived forecast runs and notices filtered to their publication times, and a historical training archive censored at 2024-12-31 12:00 UTC. Inputs covered all 393 days. Walk-forward drift and hour bias state were regenerated. Some defaults in this retrospective selector were developed on dates overlapping the 131-day comparison. The actual receipt baseline uses only orders the team really placed. [Source and data checksums](production_provenance.json)
