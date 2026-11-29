# loss_veto: can a gate-known signal flag our big 60 MW loss days? (2026-11-29 ~01:00 UTC)

Read-only screen, no harness run, nothing deployed. Data: `https://sf.krejzac.cz/api/agent/v1/teams?days=all`
(fetched 2026-11-29 00:47 UTC), the gate briefs and hourly releases in `data/market_index/live.sqlite3` (read-only).
185 settled 60 MW days, 2025-07-31..2026-02-28. Our total is −21k (−114 €/day).

## Decision rule (set before the separation scripts ran)
A feature becomes a flag candidate only if worst-N vs rest Mann-Whitney |z| clears Bonferroni over all features
screened, at both N=10 and N=20, **and** the days it flags lose with t ≤ −2.5. Only then: a default-off flag on MetaCentrum
with the AGENTS.md ship gate. Otherwise there is no candidate and no run.

## Result: no candidate
- **The loss pattern is a direction miss on big-move days.** Quartiles by |full-buy PnL|: Q3 (big moves) +154k at a
  0.61 side hit rate; Q4 (biggest, median 77k) −172k at a **0.40** hit rate. All 10 worst days are one-sided or wind/residual
  days where we sat at full cap on the wrong side.
- **The whole field lost on the same days.** On 8 of the 10 worst days the field median is negative, with 10–18 of 20 teams
  losing. corr(our daily PnL, field median) = 0.77. These are consensus-wrong surprises, not something only we missed.
- **No gate-known feature separates them.** 23 aggregate features (provider wind/solar/load levels, disagreement sd and range,
  thermal announced, residual load, D-1 → D brief changes, D-2 DA and spread, day of week) and 12 per-provider outlier
  features. The best are load_dis_rel z −2.27 (N=10) and wind_p1_dev z +2.33, against bars of 3.07 and 2.87. wind_p1_dev
  falls to z 1.66 at N=20. Every |Spearman ρ| with PnL is ≤ 0.09 (`out_sep10.txt`, `out_provider_crowd.txt`).
- The best candidate in-sample, bottom-quartile load disagreement, loses −2.65k/day on its flagged days at **t −0.50**
  (`out_loaddis.txt`), far from −2.5.
- Book concentration (|net|/gross, gate-known because we choose it) also fails as a veto: the full one-way days are
  net **positive** (+417k over 57 days).

Earlier killed calendar and side rules agree: sf_weekend (Sunday/weekend), sell-haircut, night-flat.

## Reproduce
```
curl -fsS 'https://sf.krejzac.cz/api/agent/v1/teams?days=all' > /tmp/teams.json
python3 -I research/loss_veto/features.py /tmp/teams.json /tmp/feat.csv
uv run --no-sync python research/loss_veto/separate.py /tmp/feat.csv 10      # and 20
uv run --no-sync python research/loss_veto/provider_crowd.py /tmp/teams.json /tmp/feat.csv 10
```
