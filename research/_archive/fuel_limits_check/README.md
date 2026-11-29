# FUEL_LIMITS check (2026-11-28, before the 180 MW / 20 s phase)

**Verdict: TURN OFF** (`FUEL_LIMITS = False` in `bot/strategy.py`). The reason is **value**. The rule loses money at
180 MW on the 550-day archive, and the live shadow is negative too. **Latency is not the reason.** Fuel costs about
0.3 s per round, and the 2–2.8 s `decide_s` spike has another cause.

The claim being checked had two errors. First, the mode is not always `baseline`: the fuel book was **active on 24 of
67 live days**, mostly on the sell side from 2025-07-02 to 07-26. Second, the cost is not about 1 s per round. The
1.0 s figure is the quote-RPC timeout cap. The measured cost is about 0.3 s.

## What the feature does (bot/fuel_live.py, wired via strategy_v2rb.decide → fuel_live.apply)

1. **Quote RPC.** `run.py` fetches the commodity quotes for the delivery day with
   `quote_budget = min(1.0, left − SAFETY_S − DECIDE_RESERVE_S)` (lines 228–247). If that budget is under 0.25 s,
   the step is skipped.
2. **Fuel D̂.** `fuel_live.apply` takes the latest gate-eligible gas, coal and CO2 quotes. It builds two cost
   features: the cheapest marginal cost, and |gas − coal|. A ridge model fits these plus the v1 features
   (walk-forward, cutoff = gate) to predict D̂_fuel.
3. **Shadow book.** It builds a second v2rd book with limits at D̂_fuel and shift 0. Sides, volumes and ladder stay
   the same; only the limit prices change.
4. **Settled shadow edge.** `fuel_anchor.json` stores every past day's (hour, side, MW, old limit, new limit).
   `settled_edge` re-settles the fully settled days in [D−28 d, gate) at the actual DA and realised prices, with fill
   iff DA crosses the limit and no impact. The result is a fuel-minus-base EUR figure per side.
5. **Switch, per side.** A side uses the fuel limits iff `settled_days ≥ 7` and that side's 28-day sum is > 0.
   Mode is `active` if any side qualifies, `warming` if there are fewer than 7 settled days, and `baseline` otherwise.
   It is re-evaluated every round, so a side can flip on whenever one good day enters the window.
   Exceptions produce `fallback` and the base book.

**Can it activate in the 180 MW phase?** Yes. The state is keyed by `[game id, history_revision]`.
- **Same game continues:** the trailing window carries over, and a side switches on as soon as its 28-day sum turns
  positive. Live, that happened on 24 of 67 days.
- **New game or revision:** the state resets to `warming` and the bot trades the base book for 7 settled days. During
  that time the feature costs latency and adds nothing. After that, it can activate as above.

## Value

### Historical: `hist.py`, 550 days 2023-07..2024-12, 10 orders/side, `agg20_0.5` (v2rs) ladder

Method: recorded v2rb predictions, the h1_hist engine (zero-team curve re-clear, realised − K·net), and walk-forward
fuel D̂ on archive quotes (99.9 % coverage). The **trail** row applies the live selection rule. Its shadow uses the
bot's impact-free fill-at-DA rule, and its window is settled days in [D−28, D−2].

DA MAE is 14.3 for D̂+shift (what v2rs uses), 18.3 for plain D̂ and 17.2 for fuel D̂. The fuel forecast is better than
plain D̂ but **worse than the shift-corrected base**, so swapping limits onto it moves them away from DA.

Paired daily Δ against v2rs:

| MW | candidate | window | Δ €/d | t | months +/− | worst day |
|---|---|---|---|---|---|---|
| 60 | trailing rule (live) | all 550 d | −164 | −1.33 | 5/12 | −17.1k |
| 60 | trailing rule | last 90 d | −61 | −0.18 | 1/2 | −13.8k |
| 60 | always fuel | all | −897 | −3.01 | 3/15 | −31.0k |
| **180** | **trailing rule (live)** | **all 550 d** | **−802** | **−2.44** | **3/14** | −47.7k |
| 180 | trailing rule | last 90 d | −1385 | −1.72 | 0/3 | −38.1k |
| 180 | always fuel | all | −2040 | −2.64 | 5/13 | −80.1k |

The rule switches a side on for 23–39 % of days. On those days the 180 MW Δ averages −1.6k €/d. At 60 MW the five
worst days carry 82 % of the loss, so that result is fat-tailed. At 180 MW they carry 44 %, so the 180 MW loss is
broad-based. The only positive evidence is the rollout's dev replay (8dab5a8: +423 €/d, t 1.41, 52 days in
March–April). It was labelled NOISE, and it failed the t 1.68 gate.

### Live: `live.py` on the VM's `bot.jsonl`, `pnl.jsonl` and `fuel_anchor.json`, read-only copies at 23:00 UTC

The state file keeps only 28 days (07-01..07-27), so per-day reconstruction is limited to those days. Reconstructing
`settled_edge` reproduces the logged `shadow_edge` exactly: buy −147.51 and sell −232.99.

| series (impact-free, 27 settled days) | mean €/d | t | days +/− |
|---|---|---|---|
| buy-side shadow | −148 | −0.77 | 6/12 |
| sell-side shadow | −233 | −1.18 | 6/12 |
| both sides | −380 | −1.19 | 8/14 |
| **actually applied by the rule** | **−169** (Σ −4.6k) | −0.84 | — |

The `shadow_edge` trend is a 28-day mean per side, from `bot.jsonl`:
- **Buy:** briefly positive at warm-up (n < 7), then negative on most days, from −657 (06-09) to +274 (07-07). Now −148.
- **Sell:** negative until 07-01, then positive 07-02..07-23, which is what switched the sell book on. Now −233.

The rule chases noise. Turning a side on after one or two good days lost money on the following days. These figures
are impact-free. At 180 MW, extra fills also pay impact, so the real live effect is at most this good.

## Cost: latency

`decide_s` is measured from the start of `play()`. It includes the round-data and brief reads, the feeds, the quote
RPC and the strategy. The table below excludes late-start rounds (`left_s` < 50).

| segment (60 s rounds) | n | decide_s med/p90/max | feeds_s med | decide − feeds med/max | min left_s |
|---|---|---|---|---|---|
| v2rs | 59 | 0.61 / 0.96 / 1.30 | 0.39 | 0.24 / 0.48 | 53.7 |
| + fuel (8dab5a8) | 20 | 1.10 / 1.48 / 1.82 | 0.48 | 0.56 / 1.31 | 53.6 |
| + kguard-nosolar | 11 | 1.99 / 2.75 / 2.80 | 0.75 | 1.20 / 2.15 | 52.2 |
| + wind-level | 29 | 1.27 / 1.88 / 2.34 | 0.52 | 0.73 / 1.79 | 52.3 |
| + thermal-nuc | 6 | 0.94 / 1.91 / 1.91 | 0.33 | 0.57 / 1.01 | 53.3 |

- **Fuel's own cost is about 0.3 s median, 0.8 s at worst.** The non-feed part grew by +0.32 s median and +0.8 s max
  at the fuel deploy. Locally, `settled_edge` over 27 days takes 0.03 s and the state write and read take 1 ms. The
  JSON write is negligible; the rest is the quote RPC, a second `day_frame`/feature build and a second book.
- **The 2–2.8 s spike (22:16–22:23 UTC) is not fuel.** It falls in the kguard-nosolar segment, which made no change
  to fuel. The **network feeds also slowed** (0.75 s vs 0.4–0.5 s), which points to VM, API or CPU contention.
  Dashboard replay jobs were writing on the same VM, peaking at about 55/min at 22:18–22:19 and about 87/min at
  22:35–22:53. The spike came back down to about 1 s once that settled. I could not prove the contention without
  historical CPU data, but fuel cannot explain a feed RPC slowdown.
- **The 6.14 s maximum was a 19:47 UTC round before v2rb**: a re-run of 2025-01-19 right after a restart, with a cold
  fit. It predates fuel by two hours.
- **In the 20 s phase:**
  - Normal round: assuming about 16 s are left at the start, the feeds get ≤ 6 s, quotes ≤ 1 s, and the strategy
    alarm is `left − 5` ≈ 14 s. The worst observed total is 2.8 s, so the margin is large.
  - Feeds time out: the feeds use 6 s and the quote RPC can take its full 1 s. That leaves the strategy about 3 s
    instead of about 4 s.
  - So fuel makes a slow round tighter but does not decide it. Latency alone would justify **keep, harmless**.

## Decision rule and outcome

I wrote the rule after the historical backtest ran but before computing the live settlement. It uses the project's
usual t ≥ 1.68 gate.
- **KEEP** if the 180 MW trailing-rule historical Δ > 0 with t ≥ 1.68 and the live applied Δ ≥ 0.
- **TURN OFF** if the 180 MW historical Δ < 0 with t ≤ −1.68, or if the historical and live Δ are both negative.
- **KEEP, HARMLESS** otherwise, provided the median latency cost is < 0.5 s.

The outcome: the 180 MW historical Δ is −802 €/d (t −2.44), and the live applied Δ is −169 €/d. Both are negative,
so the rule says **TURN OFF**. The 60 MW historical result (−164, t −1.33) points the same way.

Rollback is the runbook's `FUEL_LIMITS = False` in `bot/strategy.py`, as `metju`, which hot-reloads. Keep
`fuel_anchor.json`. This research did not touch `bot/` or the VM.

## Files

- `hist.py`: the archive backtest. Outputs are `hist_summary.csv`, `hist_daily_{60,180}.csv` and `hist_out.txt`.
- `live.py DIR`: the live shadow and latency analysis, run on read-only copies of the VM logs. Output is
  `live_out.txt`.
