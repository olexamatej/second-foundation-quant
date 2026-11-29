# sf_re_re1: per-team PnL after 10-29 (leaderboard poller)

## Poller (running)

- Script: `research/sf_re_re1/lb_poller.py`. It calls only GET `api/game/leaderboard?limit=100`, every 10 s (POLL_S). It appends one line to `data/leaderboard_snaps/snaps.jsonl` each time `as_of_round_id` changes, giving one line per game round, about one every 30 s.
- Started with `nohup .venv/bin/python research/sf_re_re1/lb_poller.py >> data/leaderboard_snaps/poller.log 2>&1 &` (no systemd).
- **Stop:** `kill $(cat data/leaderboard_snaps/poller.pid)`. Restarting is safe because it resumes from the last as_of in snaps.jsonl.
- Analysis: `.venv/bin/python research/sf_re_re1/analyze.py`. It writes `data/leaderboard_snaps/{daily.csv,blocks.csv,spreads.json}`. Spreads come from GET `round_data`, 3 days per call, cached, 1 s apart.

## API exploration (read-only GETs)

| endpoint | per-team history? |
|---|---|
| `leaderboard?reference_round_id=` | no. It returns the latest standings no matter which round is given (rechecked 00:15 UTC). |
| `score?reference_round_id=` | no. Latest only, own team only. |
| `round_data` (≤3 days) | no. Market, fundamentals, `own_results` and `window_summary` for our team only. |
| `results?round_id=` | no. Market prices and spreads only. |
| `day_ahead_curves` | aggregate curves only. Teams' orders can only be inferred by decoding (see orders_decode, sf60_lead). |
| VM dashboard `/api/teams/day` | this was the source of teams.json. It is down. It derived the data from leaderboard snapshots, which is what this poller does. |

So no endpoint gives per-team daily PnL for 10-30 onward. The only history is `runs/live/leaderboard.jsonl` (written by sf-pnl), which stores the **top-5 plus us** about every 5 game days. Combined with the cumulative totals from teams.json at 10-29, that gives coarse blocks. The poller gives exact daily data from 2025-12-29 onward.

## Day key: verified

A snapshot at `as_of_simulated_at = D 12:00` adds exactly the PnL of **hours D−1 12:00 .. D 11:00**, not delivery day D−1. Our snapshot diffs match `runs/live/pnl.jsonl` re-cut to that window on all 7 complete windows (max |diff| 0 EUR). Against whole delivery days the error is up to 32k EUR. So every "daily" team number here is a noon-to-noon window keyed by its start day d. `full_buy` = 60·Σs and `hourly_bias` = 60·(Σs over hours 06..16 − Σs over hours 20..23) are computed on the **same window**, from settled spreads.

## Findings: coarse blocks 10-30 .. 01-06 (69 days, 21 blocks; k EUR)

| market in block | blocks | days | full_buy | us | top-3 avg (aLLMonds/gex/Els) | gap vs top-3 | gap/day |
|---|---|---|---|---|---|---|---|
| long (fb>0) | 12 | 45 | +972 | +485 | +537 | −52 | −1.1 |
| short (fb<0) | 9 | 24 | −313 | **−230** | **−51** | **−179** | **−7.5** |

Per-day averages over the period: gex 8.2k, Els 7.5k, opice 6.6k (60 d), aLLMonds 5.4k, Gaians 10.9k (37 d, in top-5 from 12-01 only), 2Good 3.8k (41 d), **us 3.7k**. Beta of block PnL to full_buy, per day: **us +0.34 (t 2.3)**, gex +0.28 (1.9), Els +0.18, opice +0.12, aLLMonds +0.09, Gaians −0.06, 2Good −0.17. Gap per day vs top-3 over the blocks: −3.3k, t −1.0, n 21. That is not significant on its own.

**The story has reversed since 07-31..10-29.** We are now the *most* long-exposed of the top teams. In long markets we roughly keep up (−1.1k/day). Almost all of the gap (−179k of −231k) comes from the 24 days of short-market blocks. There the leaders lose almost nothing (about −2k/day) while we lose −9.6k/day. Worst blocks: 11-17..11-21 (fb −32k: us −135k, leaders −27..−78k) and 12-11..12-14 (fb −119k: us +6k, leaders +12..+106k).

Caveat: blocks are 4–9 days long, and top-5 membership changes, so some teams have gaps in coverage. Block-level betas use n = 15–21.

## Daily from poller (noon windows 12-29..; n grows by about 2 per minute)

Snapshot at 00:25 UTC: n = 17 noon windows, 2025-12-29 .. 2026-01-14. Rerun `analyze.py` for more.

| team | mean/day | t | beta full_buy (t) | beta hourly_bias (t) |
|---|---|---|---|---|
| aLLMonds | −11.07k | −1.36 | −0.16 (−1.1) | +0.48 (+1.1) |
| gex | −1.32k | −0.25 | −0.02 (−0.2) | +0.64 (+2.6) |
| Els | −8.27k | −1.26 | −0.17 (−1.4) | −0.06 (−0.2) |
| opice | −3.51k | −0.74 | +0.03 (+0.4) | +0.18 (+0.7) |
| Gaians | +4.84k | +0.72 | −0.06 (−0.4) | −0.24 (−0.7) |
| 2Good | +3.23k | +0.95 | −0.06 (−0.9) | −0.05 (−0.3) |
| **us** | **+3.93k** | +0.49 | **−0.46 (−4.4)** | −0.40 (−0.9) |

Over these 17 windows we are ahead of every leader except Gaians, and our beta to full_buy has flipped strongly negative (−0.46, t −4.4). In the coarse blocks it was +0.34. This is a short window that may coincide with a strategy change (`night20`) and a few large days. Treat it as unstable until n ≥ 60.

## Candidates (ranked; none deployable yet; no history test done in this slot)

1. **Short-side asymmetry check (live-only evidence).** In fb<0 blocks the leaders go flat or short and we stay long. Next step: on history (550 d), compare our config's PnL split by the sign of the window's full_buy against a version that caps the long tilt (for example, clip net long when the D−1 00–10 UTC mean spread is < 0). PASS needs a paired t ≥ 2. This overlaps with the failed "lag-1 morning sign as copy" result. The difference is that this variant only *removes long exposure* and adds no short.
2. **Keep the poller until the game ends (07:00 UTC).** That is about 1300 more daily windows, enough for per-team daily betas with t-statistics. Rerun `analyze.py`.
3. Do not chase the 07-31 to 10-29 "lean long like leaders" idea. Since 10-30 our beta to full_buy is already above every leader's.
