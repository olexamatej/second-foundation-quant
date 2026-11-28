# Live self-impact K (2026-11-28, 23:37 UTC)

Code, pre-registration (committed 9361936 before any result) and generated tables: `research/live_impact/`
(`README.md`, `run.py`, `RESULTS.md`, `out/summary.json`). Rerun: `.venv/bin/python research/live_impact/run.py`.

Data: 282 live delivery days (2025-01-01..10-09), 6 768 hours. 211 days at 20 MW, 71 days at 60 MW (10 orders).
Re-clearing reproduces the API DA price exactly in 6 767 of 6 768 hours.

| sample | K_DA taker 180 MW (R = live/hist) | K_DA from our actual orders | **K_real** (day FE, cluster-by-day) | spread residual on flow |
|---|---|---|---|---|
| all | 0.0078 ± 0.0002 (0.91) | 0.0084 ± 0.0004 | **−0.0149 ± 0.0018** | −0.0223 ± 0.0017 |
| 20 MW | 0.0075 ± 0.0002 (0.87) | 0.0076 ± 0.0005 | **+0.0016 ± 0.0030** | −0.0048 ± 0.0029 |
| 60 MW | 0.0088 ± 0.0005 (1.02) | 0.0086 ± 0.0005 | **−0.0205 ± 0.0021** | −0.0282 ± 0.0019 |

- **K_DA matches history.** Live curves with the other teams are not steeper (R 0.9–1.0). The impact of our own orders agrees too.
- **K_real depends on the phase.** At 20 MW it is zero, which reproduces crowd_live's null. At 60 MW, where others' flow is larger
  (within-day sd 189 MW/h) and our ladder is in the market, it is **−0.0205 ± 0.0021**. That is the physics value: the spread slope is −0.028 = −(0.0195 + 0.0087).
  The pooled estimate mixes both regimes.
- **Pre-registered verdict (pooled): C, no change.** The pooled point estimate of −0.0149 is 0.0001 above the B threshold, and its CI excludes −0.0195.
  Rule A fails clearly because the point estimate is not > −0.005.
  The 60 MW sample alone would trigger B. That sample is the one closest to the 180 MW regime, so the evidence supports keeping `K_REAL = 0.0195`
  and does **not** support lowering it to 0.010. Whether to drop the +20 EUR aggression is a judgement call: B was not formally triggered.
- Caveats: the cap-bucket estimate adds noise (attenuation toward 0). Team-order identification is heuristic. The 60 MW days come from about 40 minutes of rounds.
