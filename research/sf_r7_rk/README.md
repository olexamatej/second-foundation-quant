# sf_r7_rk: rank vs PnL for the 180 MW phase. VERDICT: do not trade EV for rank; no decorrelation policy

Scripts: `rank_sim.py` → `out/rank_sim.txt`, `size180.py` → `out/size180.txt`. Inputs: the failover team table
`https://sf.krejzac.cz/api/agent/v1/teams?days=all` (fetched 01:50 UTC, 552 days 2025-01-01..2026-07-06, saved to
`/tmp/sfm_rk_teams_all.json`, not committed), and `sf_r5_nh/out/{hours,shat_full}.parquet` (hourly crowd net, Ŝ, spread).
API use: `/openapi.json` (public) and one `GET /api/game/status`. No writes, no sf-* services touched.

## 1. Rules: score = total EUR PnL; final ranking by that; no prize tiers found
- `kit/03_competition-start.md:22`: "**Final rankings use only total PnL in EUR.** Organisers post updates on game rules, settings, deadlines and outages in `#announcements` on Discord."
- `kit/02_game-description.md` §Scoring: "**Total P&L in EUR over the whole period.**"
- `kit/04_client-guide.md:123-127`: "When `frozen_at` is set, `get_leaderboard()` returns the last public standings and `get_score()` keeps updating your own PnL with `rank=None` … Final standings appear when `results_published_at` is set."
- `TODO.md:11`: "Total cumulative PnL in EUR … Voided recovery days (`voided_by`) are excluded. Public standings freeze near the end."
- `HACKATHON_DEEP_RESEARCH.md:27,168`: pure cumulative PnL, no risk/Sharpe penalty, no drawdown cap.
- OpenAPI (`/openapi.json`, 18 paths) and `/api/game/status` contain no prize, award or top-N text. **The prize structure (how many places pay) is not in any source I can read.** It is probably in Discord `#announcements`; someone with Discord access should check it.
- So the outcome is decided by **rank on total PnL**. The objective is P(top N), not E[PnL]. This report uses N = 1/3/5.
- Practical note: the public board freezes near the end, so late in the game we will not see our rank.
- `/api/game/status` at 01:50: round 553, `round_count` 1500 (the kit says 1411), delivery day 2026-07-07, 30 s rounds, cap 60. The 180 MW phase is about 720 rounds.

## 2. Team daily PnL at 60 MW (k€/day; failover table; omitted keys = 0)
Standings as of 2026-07-06: opice 2.856M, Els 2.709M, Gaians 2.452M, aLLMonds 2.177M, 2Good 1.959M, gex 1.807M, **us 1.761M (7th)**, nahé 1.737M.
Gaps: −1.10M to #1, −0.69M to #3, −0.20M to #5.

| team | all 60 MW (313 d) mean / sd / corr | since 10-30 (222 d) | since H13 01-26 (162 d) mean / sd / corr | t(mean − ours), H13 window |
|---|---|---|---|---|
| fritezovane opice | 6.90 / 37.2 / +0.54 | 7.79 / 38.7 / +0.54 | 7.90 / 40.9 / +0.60 | +1.65 |
| Els Quantre Fantàstics | 5.50 / 42.6 / +0.67 | 6.03 / 46.6 / +0.69 | 6.01 / 49.7 / +0.69 | +0.93 |
| Gaians | 5.03 / 37.1 / +0.68 | 5.98 / 38.4 / +0.71 | 4.54 / 41.2 / +0.72 | +0.50 |
| aLLMighty aLLMonds | 3.86 / 47.3 / +0.51 | 2.40 / 50.5 / +0.56 | 3.72 / 51.8 / +0.60 | +0.10 |
| 2Good2BeTrue | 3.59 / 22.1 / +0.47 | 3.67 / 24.4 / +0.47 | 3.57 / 27.5 / +0.53 | +0.07 |
| gex | 2.91 / 37.6 / +0.54 | 0.88 / 38.6 / +0.57 | −1.22 / 40.5 / +0.59 | −1.69 |
| **us (bahnaci.cz)** | **2.38 / 34.4** | **3.52 / 34.7** | **3.40 / 35.9** | — |

Since H13 we are level with #4/#5 on EV (≈3.4–3.7k/d) and 1.1–4.5k/d behind the top 3. None of these gaps is significant (t < 2). Our daily correlation with the top teams is 0.5–0.72.

## 3. Simulation of the rest of the game
- **Horizon:** 120 more days at 60 MW, then 720 days at 180 MW, 20k paths.
- **Bootstrap:** stationary block bootstrap with 5-day blocks over whole team-day rows. Every team's PnL on a sampled day comes from the same real day, so cross-team correlation is preserved.
- **180 MW day:** `3·(g·(1+e_i)·μ_i + (x − μ_i))`. Variance scales by 3²; only the mean is haircut.
- **Crowd-impact uncertainty bands:**
  - **L:** linear, g = 1.
  - **M:** g ~ U(0.3, 1) per path, plus a team-specific e_i ~ N(0, 0.3).
  - **T:** crowd tax, g ~ U(−0.3, 0.7), e sd 0.5. This is the nh "over-shoot" world, where every consensus book loses edge.
- **(b) policies, gate-legal:** take the less crowded side in the weakest-|Ŝ| hours. The crowd agrees with sign(Ŝ) 75–78 %, so flipping weak-Ŝ hours is the only gate-legal way to move against it.
  - **Day shape** comes from the q·spread proxy (`sf_r5_nh` hours, 252 d), demeaned.
  - **Mean** is the re-cleared EV from `sf_r6_180/out_dry60.txt`: V1 flip |Ŝ|<6 −959 €/d, V2 flip |Ŝ|<13 −2646, V3 cut |Ŝ|<13 −392. Skip 25 % is not in r6, so I assumed −480.
  - The proxy alone says +0.5..+1.7k/d. It ignores the re-clear, so I did not use its mean.
- **(c) variance:** our demeaned daily PnL is scaled up with the mean unchanged.

**Key table: the H13 window (162 d), which is our current book. P(top1 / top3 / top5).**

| policy | L | M | T |
|---|---|---|---|
| (a) current book | 0.000 / 0.015 / 0.13 | 0.006 / 0.076 / 0.24 | 0.018 / 0.108 / 0.25 |
| (c) var ×1.5, same EV | 0.000 / 0.062 / 0.23 | 0.016 / 0.127 / 0.30 | 0.051 / 0.181 / 0.32 |
| (c) var ×2.0, same EV | 0.003 / 0.136 / 0.30 | 0.038 / 0.192 / 0.34 | 0.108 / 0.250 / 0.36 |
| ref: EV −1k/d @60 (−3k @180) | 0.000 / 0.001 / 0.01 | 0.001 / 0.015 / 0.08 | 0.012 / 0.067 / 0.17 |
| ref: EV +1k/d | 0.001 / 0.168 / 0.54 | 0.024 / 0.216 / 0.46 | 0.034 / 0.172 / 0.33 |
| ref: EV +2k/d | 0.007 / 0.560 / 0.90 | 0.077 / 0.396 / 0.65 | 0.061 / 0.239 / 0.41 |

**(b) on its paired window, 07-31..04-24, 230 d** (this window is worse for us; the current book has P5 0.017 under L and 0.075 under M):

| policy | EV €/d @60 | corr with top-5 (current: .50/.67/.67/.49/.41) | P3 L / M / T | P5 L / M / T |
|---|---|---|---|---|
| (a) current | 0 | — | 0.001 / 0.020 / 0.079 | 0.017 / 0.075 / 0.170 |
| flip weakest 25 % (\|Ŝ\|<6.3) | −959 | .59/.73/.68/.55/.46 | 0.000 / 0.001 / 0.047 | 0.000 / 0.007 / 0.109 |
| skip weakest 25 % | −480 | .56/.72/.69/.53/.44 | 0.000 / 0.004 / 0.051 | 0.001 / 0.021 / 0.123 |
| flip weakest 50 % (\|Ŝ\|<13.2) | −2646 | .54/.60/.62/.44/.41 | 0.000 / 0.000 / 0.064 | 0.000 / 0.001 / 0.116 |
| skip weakest 50 % | −392 | .58/.71/.72/.52/.46 | 0.000 / 0.002 / 0.040 | 0.000 / 0.015 / 0.106 |
| the same four at EV 0 (decorrelation only) | 0 | as above | ≤ 0.013 in M | 0.037–0.053 in M (current 0.075) |

### Findings
1. **Weak-Ŝ flips and skips do not decorrelate us from the leaders. They *raise* our correlation with them** (e.g. Els 0.67 → 0.73). Weak-Ŝ hours are noise both for us and for the leaders. Removing or flipping them leaves our PnL more dominated by the strong-Ŝ hours, and those hours are exactly where we agree with the crowd.
   - Even at zero EV cost these policies lower P(top-5).
   - The only real decorrelation is the ORACLE "flip the realised most crowd-agreeing 25 %" (not gate-legal), and it costs −2.8k/d in the proxy because those hours carry the edge: the Q4 "with crowd" edge is +4.0 €/MWh.
   - So (b) is dominated in every scenario.
2. **EV dominates rank.**
   - Losing 1k €/d at 60 MW (3k/d at 180) cuts P(top-5) from 0.13 to 0.01 under L and from 0.24 to 0.08 under M.
   - Gaining 1k/d roughly doubles or quadruples it.
   - Over 720 days the EV differences between teams (×3) are of the same order as the sd of pairwise differences (≈ 35k·3·√720·√(2(1−ρ)) ≈ 2.2M).
3. **Variance at the same EV helps, and helps more the further behind we are.**
   - var ×2 lifts P3 from 0.015 to 0.14 under L and P5 from 0.13 to 0.30. That is worth about +0.5..0.7k/d of EV.
   - Break-even: var ×2 is worth giving up about 300–500 €/d at 60 MW (≈ 1–1.5k/d at 180), and no more.
4. **We have no cheap variance lever** (`out/size180.txt`). At cap 180 the ladder is below cap in 28 % of hours (|Ŝ|<7).
   - Sign-only full cap there raises daily sd by only **1.06×**. In the proxy it adds +850 €/d (t 0.85; no re-clear or own-impact cost).
   - Weak-hour edge is +3.35 €/MWh.
   - We are already at cap in 72 % of hours, so we cannot get ×1.5–2 variance at the same EV by size alone.
   - The remaining ways to add variance (whole-day one-direction bets, concentrating size in fewer hours) change EV in ways we have not tested. sf_conf_size / V4 show size cuts lose EV.

## 4. Recommendation
- **Do not sacrifice EV for rank.** No tested decorrelation policy improves P(top-3/5) in any crowd scenario. All of them lose EV *and* raise correlation with the leaders.
- **The rank objective changes only the tie-breaks.** When two variants have equal EV (|ΔEV| < ~0.4k/d at 60 MW), pick the one with the higher daily variance or the lower correlation with the leaders. Never pay more than ~0.4k/d (60 MW units) for ×2 variance, and never pay anything for decorrelation alone.
- **One pre-registerable policy** (a tie-break rule, not a new trade). It applies only to the decision that sf_r6_180's N = 10 check will force anyway, if it triggers on the first 180 MW days:
  - Among the variants that pass that check's own gate, choose by P(top-5) from `rank_sim.simulate` re-run on the 180 MW days, instead of by mean Δ.
  - Allow a variant with lower mean only if its mean Δ is within 0.4k/d·3 = **1.2k €/d at 180 MW** of the best and its P(top-5) is higher by ≥ 0.05.
  - Optional, lowest-risk variance add: **sign-only full cap at 180 MW in |Ŝ|<7 hours** (proxy +850 €/d, t 0.85, sd ×1.06). This is a size change (Tier A: needs the 550-day history engine at cap 180 plus a live re-clear), so it is a candidate only, **not deployable on this evidence**.
- **Caveats:**
  - The prize count is unknown. Check Discord. If only #1 pays, the analysis favours variance a bit more: P1 is ≤ 0.04 everywhere except under T.
  - The 180 MW scaling is a band, not a measurement.
  - (b) EVs come from 60 MW re-clears.
  - The failover table treats omitted results as 0.
