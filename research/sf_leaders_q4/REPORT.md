# SF60 leaders Sep–Oct (09-04..10-27, 54 days @60 MW): gex, aLLMonds, qs595 vs us (29 Nov 2026 ~00:55 CET)

This was read-only and used GET only. Nothing was deployed. Data (not in git) is in `data/sf_leaders_q4/td_<day>.json`, fetched from dashboard `/api/teams/day?day=D`.
**No orders were decoded for Sep–Oct.** There are no curves after 09-03 locally, and there is no game key in this checkout.
The side proxy is the dashboard `implied_avg_mw`, which is defined only on one-sided days (21/54). Mixed days are compared by PnL only.

```
uv run python -I research/sf_leaders_q4/analyze.py    # per-day table, regression, gate features -> out.txt, out_days.csv
uv run python -I research/sf_leaders_q4/onesided.py   # side stats on one-sided days -> out_onesided.txt
```

## Totals 09-04..10-27
| | us | gex | aLLMonds | qs595 | full_buy | hourly_bias |
|---|---|---|---|---|---|---|
| total | **−136k** | +358k | +223k | +124k | +174k | +66k |
| 09-04..09-30 | −29k | +188k | +251k | +142k | +226k | +153k |
| 10-01..10-15 | −56k | +127k | +75k | +72k | −127k | −113k |
| 10-16..10-27 | −51k | +42k | **−103k** | **−91k** | +75k | +26k |
| one-sided days (21) | **−232k** | +222k | −41k | +48k | +328k | +158k |
| mixed days (33) | +96k | +136k | **+264k** | +76k | −154k | −92k |

Regression `pnl ≈ a·full_buy + b·hourly_bias` over the window explains little (R² 0.01–0.19):
us a=−0.10 b=+0.17, gex a=+0.24 b=+0.12, aLLMonds a=+0.20 b=+0.24, qs595 a=−0.19 b=+0.42.
Nobody is a long-bias clone. The leaders' residual is +130k..+307k, and ours is −129k.

## What differs
1. **We are on the wrong side on one-sided days.** On one-sided days our side matched the realised day 38 % of the time (8/21). gex matched 67 %, qs595 57 %, aLLMonds 43 %.
   We lost −232k on days where full_buy made +328k. Those losses came from short days on `one_sided_buy`: 09-14 −78k, 09-19 −55k, 09-07 −48k, 10-13 −30k, 10-27 −10k.
2. **Size:** the mean |implied MW| on one-sided days is 37 for gex, 42 for aLLMonds, 15 for qs595 and 27 for us.
   aLLMonds plays a full ±60 all day (10-13, 10-14, 10-19, 10-25), as it did in Jul–Aug.
   qs595 is small on trend days (1–15 MW) and makes its money on mixed days. Its b=+0.42 means it trades the hourly profile.
3. **Mixed days are aLLMonds' edge:** +264k vs our +96k on 33 days where full_buy was −154k. This matches the dashboard tag "Selektivní / intraday timing".
   Without decoded curves I can't tell which hours. This is the same "quality of Ŝ per hour" gap found in Jul–Aug.
4. **The leaders are not consistent with each other.** On one-sided days gex and aLLMonds take opposite sides on 10-02, 10-16 and 10-22.
   From 10-16 to 10-27 aLLMonds and qs595 both lost money (−103k, −91k) while we lost −51k.
   gex is the only one that is positive in all three sub-periods.

## Days that make the gap (mean of 3 leaders − us = +370k)
- 8 one-sided days where the leaders' net side ≠ ours make up **+301k** of the gap. The leaders were right on 6 of the 8.
  Top: 09-14 +87k, 09-19 +81k, 10-13 +68k, 10-14 +54k, 10-27 +41k, 10-16 +27k.
- Other big days: 09-24 +55k (same side, but we had only +4 MW vs their 32–60), 09-28 +42k (mixed), 09-07 +37k, 10-05 +38k (we went long into the 10-05 sell), 10-21 +36k.
- By driver, the gap is load +233k and wind +161k. On load-driven buy days we were short or small.

## Gate-legal signal (known at D−1 12:00 UTC)
| feature | matches the leaders' side on the 8 disagree days | matches the realised side, all 54 d |
|---|---|---|
| am1 = mean spread D−1 00..10 UTC | **0.75 (6/8)** | **0.61** |
| D−2 mean spread | 0.50 | 0.44 |
| D−2 pm (11..23) | 0.50 | 0.43 |
| EW7 (D−8..D−2) | 0.50 | 0.54 |

am1 is the only feature above 60 %. But n=8 is noise: a 95 % interval on 6/8 is roughly 35–97 %.
It is also exactly the `lagdis` rule from `research/sf60_leaders`: q×f on days where sign(ΣŜ) ≠ sign(am1).
That rule is already **KILLED** on history: −1.80M (t −4.88) over 550 d @60 in the gate engine, and −308k (t −3.5) over 210 live 20 MW days.
In Jul–Aug, am1 matched the leaders' side on disagree days only 44 % of the time. Sep–Oct 75 % vs Jul–Aug 44 % is a regime/sample flip, not a stable edge.
**I did not rerun bt.py.** The candidate is identical to a rule that is already falsified, and the 20-minute budget did not allow more.

## Verdict
- Concrete difference: in Sep–Oct we were **short or small on load/wind one-sided buy days** (−232k on one-sided days vs gex +222k).
  We also capture less on mixed days than aLLMonds (+96k vs +264k).
- No new deployable gate rule. The only >60 % feature, am1, is the already-killed lagdis/am1 rule.
  If anything is tested, use a **live-only** paired check of "am1 shrink" on Sep–Oct (`research/sf60_leaders/live_rule.py` with these days). It is not a history candidate.
- Next lever if a key and curves become available: `research/orders_decode/fetch.py --from 2025-09-04` + `batch.py` to decode the leaders' hours on mixed days and on 09-14/09-19/10-13.
