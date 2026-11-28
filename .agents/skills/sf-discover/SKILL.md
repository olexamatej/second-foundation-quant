---
name: sf-discover
description: "Profile a new dataset: as-of audit, regimes, generator reverse-engineering, three hypotheses. Use when data arrives or a column's meaning or availability is unclear."
---

# sf-discover

Before anyone models, establish what is in the data, when each column is known, and where the structure is. Output is hypotheses, never a run claim.

1. **Profile.** Run `discover --problem <p>` to write `runs/discovery/<p>/DISCOVERY.md` (train + dev only). Note the spike and negative share, ACF at period and week (strong ACF means `naive` is hard to beat; lag 1 alone does not), and features with |corr| > 0.3 (linear only, so check the scatter for hinges and thresholds).
   For deeper forensics, run `docs/PROMPTS.md` Prompt 1 on parallel subagents, one specialist each, with `docs/ANALYSIS_TEMPLATE.md` Part A as the checklist.
   Exit: those numbers copied into your reply.
2. **As-of audit.** Write one row per column: `column | known at (vs gate closure) | usable lag`. Forecasts published before gate closure for period `t` are usable; actuals only up to `t−1`. A column you cannot date is a leak until proven otherwise; lag it one period.
   At the same time, spawn one subagent with the data and the organisers' column docs, never your table. It writes its own table. Check every row where the two tables disagree against the docs; when that does not settle it, take the later time.
   Exit: every column has a row, and every disagreement with the blind table is settled.
3. **Regimes.** Look for breaks the scorer should know about: weekday / weekend, holidays, DST (23/25-row days, so check `rows_per_period`), level shifts, missing blocks, price caps. Each one either becomes a `regimes` label in the adapter's `score` (one label per period, a few coarse buckets rather than every combination) or is written down as absent.
   Exit: regime list, each marked *labelled* or *absent*.
4. **Generator** (synthetic data only, hard time box ≈ 10% of the total time). Guess the period, the regime switch, the noise distribution, and how the target depends on features. Write the guess as a formula; a correct guess is the largest lever there is. It becomes the first `HYPOTHESIS` entry, tested through `sf-experiment` once the adapter passes `selfcheck`.
   Exit: formula, or "box hit" with what was ruled out.
5. **Hypotheses.** Append three `HYPOTHESIS` entries to FINDINGS, each `mechanism · expected Δ (in MDEs once sf-setup has one, else rough size) · regime it wins in, or "global" for a structural change`. If it is neither a regime nor a structural change, it is a micro-tweak; replace it. Draw mechanisms from the matching archetype in `docs/IDEA_MENU.md`.
   Exit: three `HYPOTHESIS` entries appended.

**Reply:** profile numbers · as-of leaks found · regimes · generator formula or ruled-out list · the three hypotheses.
