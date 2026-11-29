# Full round 2 replay of three clean-room models

Before the rerun, freeze the three original implementations and use the official brief and published settlement for every round 2 date from 2025-07-31 through 2026-08-27 inclusive. Include the initial cold start in PnL. Use only previous round 2 hourly outcomes whose products have ended by the recorded simulated gate. Confirm every missing hourly receipt against the team's final submitted book. An explicit revision-zero empty book earns zero. Gate against the team's positions on those same dates and reuse the original dev and shipping criteria. The earlier sampled run is recorded in commit 2b76a55.

## Results

The official-data replay scored **393 consecutive days** (9,432 hourly products) from July 31, 2025 through August 27, 2026. Every original brief specified 60 MW per side. The team earned €1,120,419 over the window, or €2,851/day. All three frozen candidates earned less than the team at the recorded clearing prices. All passed causality and failed the dev promotion gate, with a required paired t of 1.65.

| Model | PnL €/day | Paired gain €/day | Paired t | Bootstrap p5 €/day | Gain excluding best 5 days €/day | Positive / negative months | Run |
|---|---:|---:|---:|---:|---:|---:|---|
| Fundamentals | +2,629 | −222 | −0.11 | −3,549 | −1,953 | 8 / 6 | `20261129T022854Z_dev_r2_new_fundamentals_d96b3b` |
| Online regime matching | +1,263 | −1,587 | −0.72 | −5,158 | −3,576 | 7 / 7 | `20261129T022921Z_dev_r2_new_online_d49484` |
| Empirical distribution | +773 | −2,078 | −0.98 | −5,454 | −3,722 | 6 / 8 | `20261129T022858Z_dev_r2_new_distribution_175f4b` |

In this single continuous replay, fundamentals gained €2,996/day against the team on the 78 dates in the earlier study and lost €1,019/day on the other 315. The backfill also restored intervening training history. This explains the small change from the earlier estimate of +€2,948/day on those 78 dates. The full-window comparison gives no evidence to replace the live policy.

The organizer supplied 210 complete sets of hourly team receipts. For 178 more days, the final order book supplied the missing hours, with order-level PnL checked against the final round score. Five settled rounds had an explicit revision-zero empty book. On all 388 dates with a published team leaderboard entry, daily receipts agreed within half a cent. The 121 locally captured opening briefs and their previously observed prices agreed with the official data. The original 78 scored days also matched on settlement prices and actual team positions.

The team reference is `20261129T022850Z_dev_r2_team_receipts_5466d5` and the data fingerprint is `aa86fb690054b77e`. To rebuild the pinned dataset, use the organizer client with a configured API key. Run scoring on the VM or MetaCentrum.

```sh
PYTHONPATH=kit python research/round2_official/capture.py data/market_index/r2-official-20260828 --stop 2026-08-28
sf-harness selfcheck --problem round2_official
sf-harness eval --problem round2_official --strategy sf_harness.strategies.r2_books:TeamReceipts --zone dev
sf-harness eval --problem round2_official --strategy sf_harness.strategies.r2_books:Fundamentals --params '{"enabled":true}' --baseline 20261129T022850Z_dev_r2_team_receipts_5466d5 --causality-check --zone dev
```

The VM retains the byte-verified snapshot at `data/market_index/r2-official-20260828`. Independent fundamentals confirmation `20261129T023045Z_dev_r2_new_fundamentals_8c24a0` reproduced all 393 daily scores.
