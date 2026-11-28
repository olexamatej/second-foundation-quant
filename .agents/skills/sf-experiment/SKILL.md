---
name: sf-experiment
description: "Run one hypothesis behind one flag through one gated run, then decide KEEP / HOLD / KILL from the `GATE[dev]` and `VERDICT:` lines. Use for every change to a strategy and after every gated `eval` or `ablate`."
---

# sf-experiment

One change, one measurement, one decision. The harness keeps the numbers honest; this loop keeps the *choices* honest.

1. **Hypothesis.** Take an open hypothesis from FINDINGS (your line's last *next* first), or append a new `HYPOTHESIS` entry: `mechanism · expected Δ (in MDEs) · regime it wins in`. It exists **before** the run. An idea that is neither a regime nor a structural change (loss, calibration, model family) is a micro-tweak; pick a structural idea instead (`docs/IDEA_MENU.md`, the section for this problem's archetype). A plausible effect below MDE usually reads as NOISE; make the change bigger. A hypothesis that predicts something (a regime, a spike, a true input) gets its ceiling first: `sf-harness waterfall --from <baseline> --aspect <module:Class>` with an `ORACLE = True` copy that knows it; `BAN` → drop the hypothesis, since perfect knowledge would not pay either.
   Exit: the `HYPOTHESIS` entry is in FINDINGS.
2. **One flag.** The mechanic goes behind one boolean in `DEFAULTS` whose default reproduces the base. All flags off must print `[IDENTICAL]`.
   Exit: `[IDENTICAL]` seen once for this strategy file.
3. **Run.** For one flag, run `eval --zone dev --baseline <baseline> --note <slug>`; `leaderboard` and `ledger` show the slug next to the run. `<baseline>` is the run id of your line's latest `KEEP` in FINDINGS, not the top of `leaderboard`, which sorts by mean and includes ungated runs. For several flags, run one `ablate`, never N hand evals. An `ablate` row is only a screen (no trimmed_Δ or risk_adj_Δ); confirm its winner with one `eval --baseline` before KEEP.
   Exit: `GATE[dev]:` + `VERDICT:` lines from an `eval` exist for the flag.
4. **Read** `GATE[dev]: PASS|FAIL … trimmed_Δ … boot_p5 … risk_adj_Δ` and `VERDICT: t=… vs req=… | shrink_Δ=… (tried #N) | MDE=…`; top row that matches wins:

   | Output says | Decision |
   |---|---|
   | `[Δ=0 NOT IDENTICAL]` or result you did not expect | stop → `sf-debug` |
   | `WORSE` (t ≤ −req) | **KILL**. If you expected a win, the mechanic is wrong → `sf-debug` |
   | `NOISE` (t < req) | **KILL**, or one structurally different variant. No ±param fiddling |
   | `LIKELY WINNER'S CURSE` (shrink_Δ ≤ 0) | **KILL**; a new model family worth more time → a `HYPOTHESIS` for Explore |
   | `risk_adj_Δ < 0 < Δ` | gain bought with variance; size down or **KILL** |
   | `GATE[dev]: FAIL` (trimmed_Δ or boot_p5 ≤ 0) | a few periods carry it → `sf-debug` step 2 or **KILL** |
   | `GATE[dev]: PASS`, but `diagnose <baseline> <run>` (By Regime) puts the gain outside the predicted regime, or in one regime for a "global" hypothesis | **HOLD**; the mechanism is unproven → `sf-debug` step 2 |
   | `GATE[dev]: PASS`, no verdict tag, gain where the hypothesis said | **KEEP**; flag on in Exploit's best, new baseline |

   Only 2 levers raise `t`: less noise (paired Δ, more periods) and a bigger true Δ (structural, ≥ 2× MDE). Fewer tries (N) lower select req and the shrink penalty instead. Param fiddling pulls none of them.
   Exit: one decision word.
5. **Record.** Append the decision entry with the same slug: *Got* and *Why / next*. A KILL states its scope (`failed with parent X, trigger Y`), never a blanket ban on the mechanism. Go to 1.
   Exit: the decision entry is appended.

**Stop the line** (AGENTS.md *Exploit trap*). If 2–3 oracle-backed hypotheses in a row come back `NOISE` on Exploit, stop patching it and take the Explore hat; a clean-slate candidate starts from `docs/PROMPTS.md` Prompt 4B.

**Tuning.** During Experiment a new parameter gets a coarse grid of 3–5 log-spaced points (for example 0.1, 0.3, 1, 3, 10), one gated dev eval each. Fine tuning waits for the one joint sweep in `sf-robustness` step 3, after the architecture is locked. A parameter the strategy can choose itself (ridge alpha, window length) may instead be tuned inside `fit_predict` by walk-forward on train only; dev then sees one recipe and `tried #N` does not grow.

**Select candidate** (Eval line only, see `sf-robustness`). Requires `GATE[dev]: PASS` on dev with no verdict tag and `sf-robustness` steps 1–3 clean. Select req is Bonferroni over the select queries spent, this one included.

**Reply:** hypothesis · `GATE[dev]:` + `VERDICT:` lines verbatim · regime the gain came from · decision · next hypothesis.
