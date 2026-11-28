---
name: sf-live
description: "Run a live market bot: a valid bid within 30 minutes of the data drop, then swap in better strategies while it runs. Use at kickoff of a live round, before every strategy swap, and to monitor the bot."
---

# sf-live

One market day per tick; a missed day earns nothing, and later days carry larger volume limits. Priority: a bid goes out every day first, a better bid second. Until the bot is live, every other skill runs only in the subset below; after that, in full.

## 1. Kickoff (exit: bot live by T+30)
Hats work in parallel; each row has a hard time box.

| Hat | Only this | Box | Exit |
|---|---|---|---|
| Data | Raw files in pandas: target, rows per day, columns; one as-of row per column (`sf-discover` step 2, blind subagent later) | 10 min | `feature_cols` and `rows_per_period` handed to Eval |
| Eval | Copy `problems/auction_sim.py` into the adapter: `load_split`, `score` per the rules, `selfcheck` on the organisers' example (`sf-setup` step 1, first two bullets) | 15 min | `selfcheck` PASS; `live --exchange replay --strategy naive` ends with `cum_pnl` equal to `eval naive` total_PnL |
| Exploit | Copy `live.TemplateExchange` and fill it from the API docs; send one test order | 20 min | one accepted order |
| Explore | First model to beat `naive` (lags d−1/d−7, hour, weekday; bid only where the edge is positive) through `sf-experiment` on dev | until it gates | `GATE[dev]: PASS` vs `naive` |

By T+25, Exploit starts the one bot of the team on one machine: `uv run sf-harness live --problem <p> --strategy naive --exchange <module:Class>`.

## 2. Swap (exit: the new name in `source`, no error, for 5 days)
1. The candidate passes `GATE[dev]` against the running strategy (for the auction bot in `bot/`, the AGENTS.md evaluation gate as well), and `live --exchange replay --strategy <candidate>` shows no fallback rows and `decide_s` far below `--deadline`.
2. Rewrite `runs/live/ACTIVE.json` (`{"strategy": "<module:Class>", "params": {...}}`) on the bot's machine. The next tick re-imports that module; a failed load keeps the previous strategy and prints `SWAP FAILED`. Put helpers in the strategy module itself, because only that module is re-imported.
3. Watch the next 5 days in the console.

Swap early: limits grow through the night, so a bad swap costs most late. In the last quarter of the time, also require `sf-robustness` steps 1–3 before a swap.

## 3. Monitor (every ~15 min, exit: no lost day since the last check)
- `source` = fallback or `abstain`, or `SUBMIT FAILED`: each is a lost or degraded day; fix before anything else.
- `decide_s` close to the deadline: refit less often, or switch to a faster model.
- Live PnL per day against the replay PnL of the same strategy: a gap beyond noise means the live market (rivals, fills, price impact) differs from the history, not that the forecast got worse. Live days are data: the exchange appends revealed days to history, so each refit learns from them.

## 4. Deep work (after the bot is live)
`sf-discover` in full (the generator first when the data looks synthetic, the largest lever there is), `sf-setup` steps 2–3 (waterfall, levers), the `sf-experiment` loop, and `sf-debug` on surprises. Each candidate goes back through step 2.

**Reply:** bot live since <day> · running strategy · fallback/abstain days · live vs replay PnL.
