# lead180_oracle: where we lose against the oracle and the leaders at 180 MW

Research only. No game API calls, no SSH, `bot/` untouched, no live change proposed.

## Verdict

- **No hour, side, size or fill leak is large and stable enough to fix.** Every gate-legal fix I tested fails Tier A and Tier B.
  - The leaks that look big on r3 (evening sells, midday buys) flip sign on r2 and on r1.
  - The actual leak is **direction on trend days**.
- **Mechanism: the field absorbs our signal.** Split the spread into a fundamental part (the dashboard's driver components) and a residual. Then regress each part on our gate Ŝ:

  | round (cap) | slope of y on Ŝ | fundamental | residual | share absorbed | day-clustered t of Ŝ·y |
  |---|---|---|---|---|---|
  | r1 (20 MW) | +0.59 | +0.72 | −0.13 | 18 % | +5.1 |
  | r2 (60 MW) | +0.14 | +0.76 | −0.63 | 82 % | +1.5 |
  | r3 (180 MW) | **−0.11** | +0.68 | **−0.79** | **116 %** | −0.5 |

  - Ŝ still predicts the fundamentals at 180 MW: the slope is 0.68, the same as before.
  - The residual cancels all of it and slightly more. The residual is our name for what is left after the fundamental part, i.e. how far the DA price moved against the fundamentals.
  - Absorption jumped at the start of r2 (r1 months 3–43 %, r2 months 56–131 %) and rose again at 180 MW. So it tracks the cap and the crowd, not the calendar.
  - Night 00–05 was already over 100 % absorbed in r2 (124 %), which matches the existing night-off rule.
  - In both r2 and r3 the least absorbed block is 06–09 (75 %).
- **Why the r2 leaders are not the r3 leaders.** Their r2 edge was the Ŝ-type fundamental edge, and at 180 MW the market absorbs it.
  - On top of that, r3 team-day PnL has an SD of 40–130k EUR per day. No r3 team is significant: the best is Mixstars at t 1.38, and every leader's ex-top-5 is ≤ +76k. See `research/lead180_luck`.
  - So the r3 ranking is mostly variance plus December's long full-buy days.
- **The deployed midday buy block (commit 6a07af4, `BUY_OFF_UTC` 10–13) fails on history.** Measured on our logged hourly PnL:
  - r2: −1,178 EUR/d (t −3.33)
  - r1 proxy: −1,447 EUR/d (t −1.88)
  - r3: +1,343 EUR/d (t +1.51)
  - The signs disagree and z(r2, r3) = −1.29. This is the kind of recent-window flip we said we would avoid. Someone with authority should review the rollback (`BUY_OFF_UTC = frozenset()`). I did not change anything.

## Data

- `data/krejzac/days` (refreshed, latest 2027-03-03): our hourly net and PnL, spreads, components and team-day PnL for r2 (480 d) and r3 (101 d).
- VM `rounds/r3/analysis`: fill status, spread side, provider forecasts and the diagnostic nowcast.
- VM `rounds/r3/diagnosis` and `oracle-gap?days=30` are cached in `data/lead180_oracle/`.
- VM r2 analysis, r2 diagnosis and r3 competitors returned `disk I/O error`, so r2 comes from the krejzac mirror. Our krejzac hourly PnL matches the VM to a correlation of 0.9999.
- Our Ŝ:
  - r3: `runs/live/shat_final.jsonl`.
  - r1 and r2 up to 2026-02-17: `data/shat_full.parquet` (s_final).
- Order fills: `runs/live/pnl.jsonl`. Its hour field is UTC; the per-hour match against krejzac is 1.0.

Scripts:
- `build.py` builds the tables.
- `breakdown.py` gives the gap tables (`out_breakdown.txt`).
- `absorb.py` gives the slopes (`out_absorb.txt`).
- `fixes.py` runs the proxy tests (`out_fixes.txt`).

## Where the r3 gap is

EUR/d is a bucket's PnL summed per day, divided by the number of days in the round. t is clustered by day.

**VM fill status for r3, our actual PnL by status:**

| status | hours | EUR/d | t |
|---|---|---|---|
| wrong side | 789 | −13.6k | −6.1 |
| below oracle size, right side | 769 | +12.2k | +6.7 |
| flat | 219 | — | — |

The oracle gap (15.7M) is a hindsight ceiling. The usable signal in it is that the loss is entirely direction, not size.

**By hour block:**

| block | r2 | r3 |
|---|---|---|
| 00–05 | −713 (t −2.1), off since then | off |
| 06–09 | +724 (1.9) | +880 (0.9) |
| 10–14 | +1,949 (2.8) | −668 (−0.5) |
| 15–18 | +1,024 (2.5) | +96 (0.1) |
| 19–23 | −448 (−1.0) | **−1,635 (−1.6)** |

**Block × side in r3:**
- 19–23 sells: −1,502 (t −1.55). That block sells 3.2 h/d against 1.3 h/d of buys. Mean Ŝ there is −11.5 against a mean y of +0.6, and corr(Ŝ, y) is −0.13.
- 10–14 buys: −1,501 (t −1.36), hit rate 0.38.
- 10–14 sells: +833.
- In r2, 10–14 buys were **+1,528 (t +3.59)**.

**By side in r3:** buys −280 EUR/d, sells −1,047 EUR/d. In r2: buys +1,961, sells +575.

**By driver.** This is ex-post and diagnostic only.
- Wind hours: r3 −3,517 (t −1.93), r2 +1,304.
- Residual-dominated hours lose in both rounds: r2 −1,310 (t −5.6, hit rate 0.32), r3 −1,090.

**By size (|net| as a share of cap).** Bigger is not better at 180 MW.
- <15 %: +219
- 15–30 %: −921
- 30–60 %: −151
- >60 %: −474

In r2, >60 % made +2,245.

**Unfilled limit orders.** Fill rate is 92 % by MW. The unfilled volume would have made +207 EUR/d (t 0.8). This is not a leak.

**By weekday.** Saturday is the worst: −1,432 (t −0.95), hit rate 0.40. It is already weak-sized. Thursday is +1,300. Both are noise.

**Trend days, |day-mean spread| ≥ 30:**

| round | trend days | our PnL per trend day | day-side hit | other days |
|---|---|---|---|---|
| r3 | 59 of 101 | **−3.9k EUR** | 0.46 | +2.3k, hit 0.60 |
| r2 | 219 of 475 | +4.4k EUR | 0.52 | — |

This is the gap to the leaders. It comes from day direction on big wind-driven days, not from hours or size.

**By month in r3:**
- Nov −3,328 EUR/d
- Dec +3,024
- Jan +357
- Feb −1,298

The absorption share by month was 0.64 / 1.22 / 13.2 in Dec / Jan / Feb. The fundamental slope collapses in Feb.

## Proxy tests of the fixes (`fixes.py`)

The proxy scales our logged hourly PnL by a gate-legal weight. Dropping or shrinking volume also removes own impact (about K·q² ≈ 12 EUR/h at 25 MW, with K = 0.0195), so the proxy is mildly conservative.

The r1 proxy uses the live-recomputed Ŝ in a linear book q = min(60, |Ŝ|/2K), with night off.

Δ is in EUR/d, with t in brackets.

| fix | r3 (101 d) | r2 logged (480 d) | r1 proxy (211 d) | r3 ex-top-5 | z(r2, r3) | verdict |
|---|---|---|---|---|---|---|
| evening 19–23 off | +1,635 (1.64) | +448 (1.02) | −3,206 (−3.58) | −10.8k | 1.88 | KILL |
| evening sells off | +1,502 (1.55) | +246 (0.68) | −2,587 (−3.42) | −24.3k | 1.58 | KILL |
| evening ×0.5 | +818 (1.64) | +224 (1.02) | −1,603 (−3.58) | −5.4k | 1.88 | KILL |
| \|net\| cap 30 MW | +588 (0.33) | −1,215 (−1.78) | −5,632 (−4.24) | −221k | −1.02 | KILL |
| \|net\| cap 15 % of cap | +677 (0.36) | −2,139 (−1.73) | −9,578 (−4.24) | −226k | −0.97 | KILL |
| keep 06–14 only (blocks picked on r2 slopes) | +1,539 (0.92) | −575 (−0.81) | −5,197 (−3.44) | −97k | 0.08 | KILL |
| midday buys off 10–13 (deployed) | +1,343 (1.51) | −1,178 (−3.33) | −1,447 (−1.88) | −4.4k | −1.29 | KILL (review) |
| evening sells off + cap 30 | +1,100 (0.56) | −1,158 (−1.47) | −6,928 (−4.45) | −201k | −0.64 | KILL |

The evening cut comes closest. It has the same sign on r2 and r3, but z is 1.88 (below 2), r3 ex-top-5 is negative, and it loses badly in r1, where Ŝ still had edge.

It is a bet that absorption stays above 100 % in the evening (r3 evening share absorbed is 2.07). On history that bet is wrong, so it is not deployable. The `round3_N3` re-clear agrees: +305 EUR/d, t 0.48 at 60 MW.

## What would fix it (not tested here)

- The loss is the market absorbing a consensus fundamental signal.
- A fix needs information the field does not trade on, or a forecast of the residual itself.
  - Residual vs Ŝ in r3: corr −0.63 to −0.74 per block. Simply fading Ŝ only gives the net slope of −0.11, which is not tradable.
- The VM diagnostic nowcast (deviation of the weighted provider blend from the plain provider mean) has corr −0.005 with y in r3, so it carries no edge either.
- The direction-on-trend-days gap belongs to the sibling threads: `lead180_trend` and `lead180_luck`.
