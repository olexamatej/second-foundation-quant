# Round 2 clean-room rebuild

## Preregistration

Three independent implementations start with the organizer's order contract. Each candidate builds its own book. No archived prices, fitted weights, earlier game phases, or incumbent predictions may enter a policy.

Use the 60 MW round 2 session starting on UTC delivery 2025-07-31. Pin the exclusive end at 2026-07-24, before the latest observed day when this study began. Warm up on captured openings in August and July. Score each complete day from 2025-09-01 with a matching captured opening, settlement and all 24 official hourly team receipts. Feed any intervening eligible openings to the policies chronologically. Only prior releases indexed by the time of the opening brief, for products already ended by its simulated gate, supply training labels. Preserve missing days.

- **Distribution** estimates execution payoff across nearby hours and recent days, then chooses a noncrossing buy/sell pair. Expected advantage is at unusually low and high day-ahead prices within the hour.
- **Online** reweights comparable days by recent DA level, volatility and spread. Expected advantage is when recent conditions persist.
- **Fundamentals** fits DA and settlement against each opening outlook, with price limits around their conditional break-even. Expected advantage is during net load ramps and tight thermal headroom.

Run the default empty-book identity check and a hindsight full-volume ceiling. Compare each enabled policy to the team's published, realised round 2 book performance, including days where the team submitted no energy. Validate signed energy times spread against every paired receipt. This benchmark represents the policies actually traded on those days. The screen uses observed auction prices, without re-clearing. A dev PASS and t ≥ 2.5 with gains in the predicted regime qualifies a candidate for subsequent impact validation. KILL a significant loss, HOLD a qualified dev result pending impact validation. Publish the independently implemented source so the study can be reproduced. No live switch on this screen.

## Verified results

The team averaged −€1,427/day from published receipts. The empty book averaged €0/day. The hypothetical strategy that always took the full 60 MW on the correct side at the recorded clearing price averaged €57,185/day. All three models used the same inputs and each enabled run passed the harness causality check.

| Model | PnL €/day | Gain vs team €/day | Paired t (required 1.66) | Shrunk gain €/day (trial) | Positive / negative months | Dev decision | Run |
|---|---:|---:|---:|---:|---:|---|---|
| Fundamentals | +1,521 | +2,948 | 0.62 | −4,881 (#4) | 3 / 2 | KILL, noise | `20261129T020706Z_dev_r2_new_fundamentals_12d141` |
| Online regime matching | −741 | +686 | 0.17 | −6,656 (#5) | 2 / 3 | KILL, noise | `20261129T020709Z_dev_r2_new_online_d190af` |
| Empirical distribution | −967 | +460 | 0.12 | −5,071 (#3) | 2 / 3 | KILL, noise | `20261129T020701Z_dev_r2_new_distribution_e74716` |

The panel contained 78 paired days. September and October 2025 supplied 61 of them. November 2025 supplied three, June 2026 five, and July 2026 nine. The last paired day was July 17, 2026. Coverage gaps reflect the requirement for a captured opening and a complete official team receipt. Each scored hour used the recorded 60 MW cap. The replay held auction and settlement prices fixed. Distribution and online policies assumed a marginal adverse impact of 0.028 €/MWh per MW when constructing orders. The fundamentals policy used a residual-risk reserve.

The independent fundamentals rerun gave the same daily PnL series (`20261129T020914Z_dev_r2_new_fundamentals_1788fb`). Removing the five largest paired daily gains gave −€2,884/day. The first half averaged −€1,135/day against the team and the second half +€7,031/day. Its one-sided bootstrap fifth percentile was −€2,676/day. The observed average fails the robustness and significance criteria for replacing the live strategy.

## Replay

On an authorized evaluator, point `SF_MARKET_DB` at the captured index. The adapter reads only the pinned Round 2 dates. All references and candidates must share the same data fingerprint. This study used `bec4bae4ffd54d56` and the canonical VM receipt reference `20261129T020424Z_dev_r2_team_receipts_77939e`.

```sh
reference=20261129T020424Z_dev_r2_team_receipts_77939e
candidate=20261129T020706Z_dev_r2_new_fundamentals_12d141
sf-harness selfcheck --problem round2_books
sf-harness eval --problem round2_books --strategy sf_harness.strategies.r2_books:TeamReceipts --zone dev
sf-harness eval --problem round2_books --strategy sf_harness.strategies.r2_books:Fundamentals --params '{"enabled":true}' --causality-check --baseline "$reference" --zone dev
sf-harness diagnose "$reference" "$candidate"
```

Use `Distribution` or `Online` for the other policies. Each implementation exposes `Policy().decide(brief, spreads)`. The fundamentals model also has a bot-compatible entry point in `bot.strategy_round2.decide`. It builds its opening-outlook cache in memory and requires at least 36 matched settled hours over two days after a cold start. Its order converter returns an empty book outside the 60 MW phase. All implementations run offline in this study.

The VM scorer selfcheck passed, and each disabled candidate matched the empty reference on every day. The best model produced the same orders through the normal bot order conversion on every captured gate used by the replay.
