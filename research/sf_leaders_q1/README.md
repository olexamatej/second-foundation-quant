# sf_leaders_q1: what the leaders do that we don't (latest data), turned into gate-legal candidates (research only)

29 Nov 2026 ~01:00 UTC. Every API call was a GET. Nothing was deployed, `bot/` was not touched, and no orders were sent.
Live data runs to game day 2026-03-14. The game was at about 03-15 when this was written.

**Verdict: no candidate passes Tier A or Tier B.** The leader-style factors (load level, weekend, stronger lag-1) all have the *opposite sign* in the 550-day history and in live 2025. On the newest live data the gap to the leaders has mostly closed: over the last 35 noon windows we earn more per day than the leaders' average.

## Data
- **Team PnL**
  - P0/P1: `/tmp/sfm/teams.json`, daily per delivery day for all teams, up to 10-29.
  - P2 (11-01..03-15): top-5 + us blocks of about 5 days from `runs/live/leaderboard.jsonl`, plus all-team noon windows from poller snapshots (`data/leaderboard_snaps`, 12-29..01-16, and the restarted copy `lb_poller.py` → `data/sf_leaders_q1/snaps.jsonl`, 02-26..).
  - This gives 56 blocks / 127 days, of which 35 are exact daily windows.
- **Live Ŝ**: the frozen ON book on rebuilt briefs.
  - sf_r3 `r3_arms` + `atlas_arms_ext` cover up to 02-25.
  - `arms_ext.py` → `/tmp/sfrefit2/q1_arms.parquet` covers 02-26..03-16. The caches were extended with `sf_r3/fetch.py`.
  - The v2rb drift and thermal term are applied exactly as in sf_r3/eval.py.
- **Factor legs** (`analyze.py`): hourly `60·S_h·z(f_h)` for gate-known f, plus sign legs (full_buy, our sign, am1/D−2/same-hour-D−2 sign, hourly bias, weekend).
  - corr(team PnL, Σ leg) measures how much a team "trades with f".
  - `da_lvl_z` uses DA of D, so it is **not** gate-legal. It is descriptive only and was not used in any candidate.

## What the leaders do differently (numbers)
| | P1 07-31..10-29 (91 d daily) | P2 11-01..03-15 (127 d blocks) | P2 exact daily 12-29..03-14 (35 d) |
|---|---|---|---|
| us k€/day | −0.4 | 2.1 | **7.1** |
| leaders avg (gex, Els, Gaians, aLLMonds, opice) | 5.4 | 2.9 | 2.9 |
| gap/day | **+5.8** | +0.8 | **−4.2** (we lead) |

1. **P1: the hole was a long-side and weekend gap.**
   - On fb>0 days the leaders made +10..+23k/day vs our +3.9k (gap +13.2k/day). On fb<0 days the gap was −2.2k.
   - Implied net-long fraction (pnl/full_buy on large-|fb| days): leaders +0.23..+0.43, us +0.12.
   - Weekend gap 13.0k/day vs 2.9k on weekdays.
   - This is the constant long-tilt story that sf_re_re7 `tilt3` already covers (history t 1.87). I did not duplicate it.
2. **P2: they no longer beat us on side.**
   - On large-|fb| days the implied net fraction is −0.32..−0.56 for the leaders and −0.53 for us. Same-side agreement with us is 0.53–0.82.
   - Size: |implied| is 0.52–0.71 for leaders vs 0.53 for us. The leaders are slightly bigger, consistent with the ~37–42 vs ~27 MW seen before, but the gap is small in P2.
3. **The leaders' PnL loads on day-level levels more than ours does** (P2 daily corr, leaders avg vs us):

   | factor | leaders avg | us | corr with gap |
   |---|---|---|---|
   | load-forecast level vs trailing 14 d (`z_load_z`) | 0.52 | 0.25 | +0.38 |
   | am1 level (`z_am1`) | 0.70 | 0.55 | |
   | weekend_long | −0.03 | +0.26 | −0.38 |
   | wind level | | | +0.40 |
   | thermal | | | +0.35 |

   - aLLMonds is the most lag-driven: am1 sign 0.56, z_am1 0.72.
   - Gaians and Els track our own book most closely: corr with our proxy 0.72–0.74.
4. **Gap blocks in P2**, i.e. leaders up while we are down:
   - 11-17..22: us −135k, leaders −27..−78k.
   - 01-26..31: us −109k, aLLMonds +40k.
   - 02-14..19: us −33k, Gaians +79k, aLLMonds +69k.

   Since 03-01 we have been ahead (see `out_analyze.txt`, block table).

## Candidates (gate-legal Ŝ shifts; params from history + live 2025-01..07-30)
`feat.py`: loadz/netloadz = the day mean of the 4-provider forecast blend minus the mean of the previous 14 days' day means, scaled by the archive std. The weekend flag uses the UTC delivery day.
- History: `bt_q1.py`, the leaders60 engine (base reproduced at 7,889,550).
- Live proxy: `live_proxy.py`, sizing as in vs_live (q = sgn·min(60, |Ŝ'|/0.039), pnl = q·S − 0.02q²), 438 days.

| candidate | hist Δ (t) | hist ex5 | live Δ (t) | live P2 Δ (t) | z | tier |
|---|---|---|---|---|---|---|
| ld1: Ŝ + 1·loadz | −23k (−0.37) | −75k | +88k (+1.19) | −9k (−0.19) | 0.58 | fail |
| ld2 | −86k (−0.71) | −181k | +147k (+0.99) | −17k (−0.20) | 0.20 | fail |
| ld-2 (opposite) | +95k (+0.85) | −20k | −235k (−1.84) | −8k | −0.70 | fail |
| we-1: Ŝ − 1 on Sat/Sun | −55k (−1.68) | −83k | +45k (+1.18) | −13k (−0.49) | −0.36 | fail |
| we2 (opposite) | +169k (**+2.77**) | +98k | −104k (−1.48) | +12k (+0.28) | 0.91 | fail (Tier A: live worse) |
| nl1: Ŝ + 1·netloadz | −46k (−0.77) | −95k | +37k (+0.66) | −4k | −0.08 | fail |
| stronger lag-1, Ŝ + 0.5·overlay (`lag15.py`) | sf_r3: overlay helps in history (OFF t −1.80) | | −249k (−1.46) | −159k (−1.31) | sign mismatch | fail |

**Best candidate: ld1 (load-level tilt), but it fails.** It is positive on live (P1 t +1.87, all live t +1.19) and negative in history (t −0.37) and in P2 (−0.19).
- The weekend shift is the strongest single effect, but its sign depends on the regime: history wants weekend long (we2, t +2.77) and live 2025 wants weekend short (t −2.44 for we1 on the earlier cut).
- The live-weekend weakness is real, but it is not a stable rule. This is consistent with sf_weekend (sizing, all FAIL).
- The leaders' load-level loading does not transfer into our book. Our Ŝ already contains the load imbalance, and adding the day level on top helps only in P1.

## Notes / for other agents
- The poller copy runs read-only (GET leaderboard every 12 s) and stores exact all-team daily windows from 02-26 onward.
  - **Stop:** `kill $(cat data/sf_leaders_q1/poller.pid)`
  - Rerun `analyze.py` for more P2 daily windows. The block table is written to `blocks.csv`.
- Remaining P2 gap factors (wind, thermal and load level, corr with gap 0.3–0.4) are for the residual factor atlas agent. With n = 35 days, they are not yet tradable.

```
.venv/bin/python -I research/sf_leaders_q1/analyze.py   > research/sf_leaders_q1/out_analyze.txt
.venv/bin/python -I research/sf_leaders_q1/live_proxy.py ld1 ld2 ... > out_live.txt
nice -n 19 .venv/bin/python -I research/sf_leaders_q1/bt_q1.py base ld1 ld2 we-1 we2 ...   # out/<v>_60.csv
.venv/bin/python -I research/sf_leaders_q1/tiers.py > out_tiers.txt ; lag15.py > out_lag15.txt
```
`out.txt` concatenates all outputs.
