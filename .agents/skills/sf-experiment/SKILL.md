---
name: sf-experiment
description: "Run one hypothesis behind one flag through one gated run, then decide KEEP / KILL / INCUBATE from the `GATE(info)` and `SIGNAL:` lines. Use for every change to a strategy and after every gated `eval` or `ablate`."
---

# sf-experiment

One change, one measurement, one decision. The harness keeps the numbers honest; this loop keeps the *choices* honest.

1. **Hypothesis.** Take an open hypothesis from FINDINGS (your line's last *next* first), or append a new `HYPOTHESIS` entry: `mechanism · expected Δ (in MDEs) · regime it wins in`. It exists **before** the run. Neither a regime nor a structural change (loss, calibration, model family) = micro-tweak; pick a structural idea instead. Plausible effect < MDE → unmeasurable here; make the change bigger.
   Exit: the `HYPOTHESIS` entry is in FINDINGS.
2. **One flag.** The mechanic goes behind one boolean in `DEFAULTS` whose default reproduces the base. All flags off must print `[IDENTICAL]`.
   Exit: `[IDENTICAL]` seen once for this strategy file.
3. **Run.** One flag → `eval --zone search --baseline <base_id>`. Several flags → one `ablate`, never N hand evals. An `ablate` row is a screen (no trimmed_Δ / risk_adj_Δ): confirm its winner with one `eval --baseline` before KEEP.
   Exit: `GATE(info):` + `SIGNAL:` lines from an `eval` exist for the flag.
4. **Read** `GATE(info): PASS|FAIL … trimmed_Δ … boot_p5 … risk_adj_Δ` and `SIGNAL: t=… vs req=… | shrink_Δ=… (tried #N) | MDE=…`; top row that matches wins:

   | Output says | Decision |
   |---|---|
   | `[Δ=0 NOT IDENTICAL]` or result you did not expect | stop → `sf-debug` |
   | `WORSE` (t ≤ −req) | **KILL**. If you expected a win, the mechanic is wrong → `sf-debug` |
   | `NOISE` (t < req) | **KILL**, or one structurally different variant. No ±param fiddling |
   | `LIKELY WINNER'S CURSE` (shrink_Δ ≤ 0) | **KILL** unless it is a new paradigm → **INCUBATE** |
   | `risk_adj_Δ < 0 < Δ` | gain bought with variance: size down or **KILL** |
   | `GATE(info): FAIL` (trimmed_Δ or boot_p5 ≤ 0) | a few periods carry it → `sf-debug` step 2 or **KILL** |
   | `GATE(info): PASS`, no verdict tag | **KEEP**: flag on in the Champion, new base id |

   Only 3 levers raise `t`: fewer tries (N), less noise (paired Δ, more periods), bigger true Δ (structural, ≥ 2× MDE). Param fiddling pulls none of them.
   Exit: one decision word.
5. **Record.** Append the decision entry with the same slug: *Got* and *Why / next*. Go to 1.
   Exit: the decision entry is appended.

**Stop the line** (AGENTS.md *Incumbent trap*): 2–3 oracle-backed hypotheses in a row come back `NOISE` on the Champion → stop patching it and move to the Incubator.

**Select candidate** (lead only, see `sf-robustness`): `GATE(info): PASS` on search with no verdict tag, `sf-robustness` steps 1–3 clean. Select req is Bonferroni over the select queries spent, this one included.

**Reply:** hypothesis · `GATE(info):` + `SIGNAL:` lines verbatim · decision · next hypothesis.
