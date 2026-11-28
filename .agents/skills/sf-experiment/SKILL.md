---
name: sf-experiment
description: "The research loop: one hypothesis, one flag, one gated run, then KEEP / KILL / INCUBATE from the `SIGNAL:` line. Use for every change to a strategy and after every gated `eval` or `ablate`."
---

# sf-experiment

One change, one measurement, one decision. The harness keeps the numbers honest; this loop keeps the *choices* honest.

1. **Hypothesis.** Take the top Queue row, or write one: `mechanism · expected Δ (in MDEs) · regime it wins in`. Write it in FINDINGS **before** the run. No regime = micro-tweak; pick a structural idea instead. Plausible effect < MDE → unmeasurable here; make the change bigger.
   Exit: the FINDINGS entry has *Expected* filled.
2. **One flag.** The mechanic goes behind one boolean in `DEFAULTS` whose default reproduces the base. All flags off must print `[IDENTICAL]`.
   Exit: `[IDENTICAL]` seen once for this strategy file.
3. **Run.** One flag → `eval --zone search --baseline <base_id>`. Several flags → one `ablate`, never N hand evals.
   Exit: a `SIGNAL:` line exists for the flag.
4. **Read** `SIGNAL: t=… vs req=… | shrink_Δ=… (tried #N) | MDE=…`, top row that matches wins:

   | Line says | Decision |
   |---|---|
   | `[Δ=0 NOT IDENTICAL]` or result you did not expect | stop → `sf-debug` |
   | `WORSE` (t ≤ −req) | **KILL**. If you expected a win, the mechanic is wrong → `sf-debug` |
   | `NOISE` (t < req) | **KILL**, or one structurally different variant. No ±param fiddling |
   | `LIKELY WINNER'S CURSE` (shrink_Δ ≤ 0) | **KILL** unless it is a new paradigm → **INCUBATE** |
   | `risk_adj_Δ < 0 < Δ` | gain bought with variance: size down or **KILL** |
   | t ≥ req, shrink_Δ > 0 | **KEEP**: flag on in the Champion, new base id |

   Only 3 levers raise `t`: fewer tries (N), less noise (paired Δ, more periods), bigger true Δ (structural, ≥ 2× MDE). Param fiddling pulls none of them.
   Exit: one decision word.
5. **Record.** Fill *Got* and *Why / next* in the FINDINGS entry, re-rank the Queue, go to 1.
   Exit: entry complete; Queue has ≤ 5 rows.

**Stop the line** (AGENTS.md *Incumbent trap*): 2–3 oracle-backed hypotheses in a row come back `NOISE` on the Champion → stop patching it and move to the Incubator.

**Select candidate** (lead only, see `sf-robustness`): t ≥ req on search, shrink_Δ > 0, `sf-robustness` steps 1–3 clean. Select req is Bonferroni over the select queries already spent.

**Reply:** hypothesis · `SIGNAL:` line verbatim · decision · next Queue row.
