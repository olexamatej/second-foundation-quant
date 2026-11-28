# Crowd at 60/180 MW: how much does the lag-1 cluster move DA and the spread, and should v2rs react?

Question: 5–10 teams trade a full day (all 24 h, at the cap) on the sign of the last known day. At 60 MW (from 00:00 CET)
and 180 MW (from 04:00 CET) their flow is 3× / 9× larger than at 20 MW. Does it move DA and realised enough that our bot
should adjust (Ŝ_adj = Ŝ − kk·F̂), cut, or ignore it?

Scripts: `mech.py` (DA mechanics), `realised.py` (realised move, live 20 MW), `bt.py` + `summ.py` (gate-engine backtest),
`live60.py` (live measurement against our logged Ŝ/D̂), `fetch.sh` (dashboard GET only, into `data/`, not committed).
Candidate: `bot/strategy_v2rs_crowd.py` (not live; `SF_CROWD_N=0` ⇒ byte-identical to v2rs).

## 1. Mechanical DA shift (solid)

Price-taking crowd added to the day-ahead curves, mean signed DA shift EUR/MWh (buy symmetric, + sign):

| crowd flow (MW/h) | = | history 2024 | live curves 2025-01..05 |
|---|---|---|---|
| 100 | 5×20 | −0.84 | −0.74 |
| 300 | 5×60 | −2.49 | −2.28 |
| 900 | 5×180 | −7.28 | −6.34 |
| 1800 | 10×180 | −14.59 | −12.24 |

Linear: 0.0081–0.0086 EUR/MWh per MW (history), 0.0068–0.0076 (live). Median ≈ half the mean (jumps across merit-order
gaps). By hour ±15 %: sell1800 −12.1..−17.2 (hist), −9.2..−15.1 (live), weakest 11–14 and 20 UTC.

Empirical check (live 20 MW, DA minus DA without the identified team limit orders): full-sell cluster 0–2 teams −0.34,
3–5 teams −1.43 (net −153 MW/h), ≥6 teams −1.88 (net −186 MW/h). Daily slope 0.0111/MW — consistent with mechanics.

## 2. Realised beyond DA (ambiguous)

`realised.py`, realised-only residual yR on daily crowd net flow F (live 20 MW, ~130 days):
yR ~ F −0.0145 ± 0.0033 (t −4.4); + lag controls −0.0130 (t −3.3); + month FE −0.0101 (t −2.2); per full-sell team
+0.22 ± 0.15. Within-day (day FE) +0.0069 ± 0.0044 — rejects the physics −0.0195 at hourly level. Era DiD
(Mar–May with cluster vs Jan–Feb without, same lag sign) ≈ −0.018/MW, t ≈ 1.7. The daily effect is confounded with the
regime the crowd itself reacts to (lag-1 sign, spread autocorrelation). Treat realised k as 0..0.015, unknown.

## 3. Backtest (gate engine, 550 days 2023-07..2024-12, simulated gate-legal crowd)

Δ EUR/day vs v2rs (`base`), Newey-West t. "world" = (realised k of total flow, share of days the crowd follows its rule).

| world | config | adj0.0075 | adj0.0175 | adj0.028 | cut0 / cut0.5 | dhat |
|---|---|---|---|---|---|---|
| crowd, k 0.0195, a 1 | 180 N10 | +77k (t 18) | +136k | +146k | <adj | −24k |
| crowd, k 0.0195, a 1 | 180 N5 | +19k (t 9.8) | +41k | | | |
| crowd, k 0.0195, a 1 | 60 N10 | +3.1k (t 6.8) | +6.4k | | | |
| crowd, k 0.010, a 0.77 | 180 N10 | +34k (t 8.8) | +48k | | | |
| DA only, k 0, a 1 | 180 N10 | +14k (t 3.8) | +8.8k (t 1.2) | −2.2k | −9.4k / −4.3k | |
| DA only, k 0, a 0.77 | 180 N10 | +8.2k (t 2.3) | −2.7k | | | |
| no crowd, a 0 | 180 N10 | −11..−12k (t −3.4) | −43k | −66..−69k | −28k / −12k | |
| no crowd, a 0 | 180 N5 | −3.8..−4.2k | | | | |
| no crowd, a 0 | 60 N10 | −0.4k (t −1) | | | | |

Full table: `out/bt_summary.csv`. Parity: N=0 base at 180 = 18,541,665 = `research/sizing/evaluate.py` agg20_0.5.
Cut variants are dominated everywhere; contra-trading (adj, side may flip) is the right form. The correct kk is
≈ KDA + k_real per MW of *real* F. Misspecified N (crowd absent) costs ~12k/day at 180 N10, kk 0.0075.

## 4. Live measurement (`live60.py`)

Per day: cluster counts and implied MW from `/api/teams/day`, rS = spread − Ŝ (our `v2rb_shat.jsonl`), rD = DA − D̂
(`v2rd_dhat.jsonl`), Fc = (n_fullbuy − n_fullsell)·cap. Baseline at 20 MW (65 days from 2025-04-15): full-sell cluster
days (≥3) 37/65, mean 5.4 teams, Fc −108; rD slope +0.020/MW (physics +0.0075, noisy, SE 0.02), rS slope +0.013/MW
(wrong sign for a realised effect). See section 5 for the 60 MW result.

## 5. Verdict

See the bottom of this file (updated after the 60 MW round) and note-mcp `sf-crowd-180`.
