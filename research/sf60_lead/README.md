# sf60_lead: what the leaders trade at 60 MW — VERDICT: no new copyable rule (live-only evidence, small sample)

## Data
- `fetch_curves.py` (GET, key from env/~/.config, never printed): released live DA curves **2025-09-04..12-07** are now in `data/orders_decode/curves/` (not committed).
- **No per-team daily PnL exists after 09-03.** The dashboard is down. `GET /api/game/leaderboard?reference_round_id=` **ignores the reference** and always returns the latest standings (checked with `fetch_lb.py`: every day gives the same as_of). The only per-team source after 09-03 is `runs/live/leaderboard.jsonl` (top-5, about 50 irregular snapshots). Without daily PnL, attribution for 09-04+ is impossible. The priority days 09-07/09-14/09-19/10-13 can only be seen as unattributed crowd flow.
- So the analysis uses the 34 settled 60 MW days 2025-07-31..09-03 that have team-day PnL (`data/orders_decode/teams`) plus `batch.json` attribution. The priority day 08-24 is covered.

## What they do (`decoded.py`, `vs_shat.py`)
| team | PnL k€ (34 d) | median PnL / full-buy | decoded days (cap) | size | one direction all day | hourly hit (decoded) | agrees with sign of D−1 00–10 mean spread |
|---|---|---|---|---|---|---|---|
| aLLMonds | 437 | 0.64 | 21/35 | **always ±60** (market orders, no binding limit) | 57 % | 0.54 | 0.76 |
| gex | 408 | 0.79 | 29/35 | ±60 in 86 % of hours, otherwise 0 | 52 % | 0.46 | 0.66 |
| opice | 375 | 0.57 | 4/35 (rest ladder/partial) | ±60 | 4/4 | 0.52 | 1.00 |
| Els | 338 | 0.64 | 0/35 (too_big: ladder or partial fills) | — | — | — | — |
| 2Good2BeTrue | 182 | 0.10 | 0/35 | does not scale (about 20 MW, see orders_decode) | — | — | — |
| us | 113 | 0.50 | 3/35 | | | | |

- **Average hourly net MW (decoded days)**: aLLMonds +9..+31 MW every hour, with the largest values in 07–09 UTC. gex is +25 MW in 00–13 UTC, falling to +10 MW in 20–23 UTC. Both have a long bias, and neither shows a midday sell pattern.
- **Priority day 08-24**: gex `.SSSSSSSSSBBBBBSS.BB.BBB`, sold the morning and bought the midday solar-error hours. aLLMonds is too_big on 08-24 and made +77k, which is 0.91 of full buy, so it was near-full long. On 08-19 both sold almost all day (aLLMonds `BBBBSSSSSSSSSSSSSSSBBSSS`) against a full-buy loss of −103k.
- **Limit prices**: the decodable leaders hold all-or-nothing ±60 market orders, flipping by hour (PnL is bit-exact to 60·Σ sign·spread). No price-step fingerprint is needed for them. Els and opice are partial or laddered and stay unidentifiable.
- **Size vs gate-known info**: size is constant (60). Only the direction varies, and that direction agrees 66–76 % with the sign of the D−1 morning spread. Our Ŝ comparison was not possible because the local `v2rb_shat.jsonl` only covers 03-15..05-19. The VM copy is unreachable.
- Caveat: the decoded days are biased toward days with clean cap positions, and the decoded hourly hit rate is just 0.46–0.54. Their edge comes from **being on the right side on the few big trend days** (see leaders60 REPORT §2), not from hourly accuracy.

## Simplest reproducing rule and test
The rule closest to their decoded behaviour is "±60 all hours in the direction of the D−1 00–10 spread sign, flipped by hour, with a long bias". That is the lag-1 morning-sign rule, **already tested and FAILED**: research/sf60_leaders gave −1.8M on history, and leaders60 found lag-1 explains 25–85 % of their PnL out of sample. I did not rerun bt.py because the rule is identical.

| candidate | history 550 d Δ / t | live 2025 | ex-top5 | verdict |
|---|---|---|---|---|
| copy = D−1 morning sign, ±60 all day | −1.8M (sf60_leaders) | (leaders60: lag-1 +131k vs our +109k in 60 MW phase) | — | FAIL |
| hourly bias (leaders60 hbs5) | +267k / t 1.41 @60 | +32k | negative | FAIL |
| full-day direction (sf60_a5) | — | — | — | FAIL (earlier) |

**Bottom line:** the leaders are full-size (±60 MW), long-biased price-takers. In about half their days they hold one direction all day, and their direction tracks the D−1 morning spread more often than it tracks the realised outcome. I found nothing new and gate-legal to copy. What separates them from us is avoiding large contra-trend bets on wind/solar-error days, which is a Ŝ-quality problem, not a rule.

Next step, if it is wanted: decode 09-04..12-07 crowd flow from the new curves with `research/sf60_h4/crowd_flow.py`. That serves as the holdout H4 asked for (k = 0.0256).
