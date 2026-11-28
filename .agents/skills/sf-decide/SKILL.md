---
name: sf-decide
description: "Turn an sf-harness `SIGNAL:` / `GATE` line into keep, kill or the next run, and hold the 12 h team clock and incumbent-trap rules. Use after every gated `eval` or `ablate`, and before spending a select query."
---

# sf-decide

`SIGNAL: t=… vs req=… | shrink_Δ=… (tried #N) | MDE=…`, read in order:

| Line says | Action |
|---|---|
| `WORSE` (t ≤ −req) | Real loss. Expected a win → mechanic is wrong → `sf-debug`. |
| `NOISE` (t < req) | Kill, or one structurally different variant. No ±param fiddling. |
| `LIKELY WINNER'S CURSE` (shrink_Δ ≤ 0) | Best of N noise configs. Expect it to shrink on select. |
| plausible effect < `MDE` | Unmeasurable here. Bigger structural change, not a run. |
| `risk_adj_Δ < 0 < Δ` | Gain bought with variance. Size down or reject. |

Only 3 levers raise `t`: fewer tries (N), less noise (paired Δ, more periods), bigger true Δ (structural, ≥ 2× MDE). Param fiddling pulls none of them.

Search req ≈ 1.65; select req is Bonferroni over select queries spent. Several flags → one `ablate`, never N hand evals. Before a run, write the expected Δ and the regime it wins in; no regime = micro-tweak.

**Select candidate**: t ≥ req, shrink_Δ > 0, `sf-robustness` steps 1–3 clean.

## Incumbent trap
- **Champion** = flags on the current best. **Incubator** = different paradigm as a clean core, gated vs the Champion's clean core (no overlays), box ≥ 2 h.
- **Stall trigger:** if 2–3 oracle-backed hypotheses in a row on the Champion come back `NOISE`, stop patching it and move that person to the Incubator.
- **Blend at 7:00**: 50/50 gated vs each; beats both at t ≥ req → new Champion. Correlation doesn't predict it (0.945, blend still won at t=2.29).
- ~80% of pre-freeze time on structural leaps, not flags.

## Clock (12 h, 4 people: Infra/Eval, Data Detective, Champion, Incubator)
| Time | Phase | Exit |
|---|---|---|
| 0:00–2:00 | `sf-explore` | cent parity, valid submit, ceiling, levers |
| 2:00–9:00 | Champion ∥ Incubator, `sf-debug` on every surprise | ≤ 3 select queries spent |
| 9:00–12:00 | `sf-robustness` | freeze parity, select PASS, holdout 1× |

Budgets: select 10/problem, holdout 2. A built-in strategy at defaults without `--baseline` is a **free reference**: gate select/holdout against it.
