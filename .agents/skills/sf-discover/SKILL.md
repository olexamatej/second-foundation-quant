---
name: sf-discover
description: "Profile a new dataset: as-of audit, regimes, generator reverse-engineering, three hypotheses. Use when data arrives or a column's meaning or availability is unclear."
---

# sf-discover

Goal: know **what is in the data, when each column is known, and where the structure lives** before anyone models. Output is hypotheses, never a run claim.

1. **Profile.** `discover --problem <p>` → `runs/discovery/<p>/DISCOVERY.md` (train + dev only). Note spike / negative share, ACF at period / week (strong → `naive` is hard to beat; lag 1 alone is not), features with |corr| > 0.3 (linear only: check the scatter for hinges and thresholds).
   Exit: those numbers copied into your reply.
2. **As-of audit**, one row per column: `column | known at (vs gate closure) | usable lag`. Forecasts published before gate closure for period `t` are usable; actuals only up to `t−1`. A column you cannot date is a leak until proven otherwise: lag it one period.
   Exit: every column has a row.
3. **Regimes.** Look for breaks the scorer should know about: weekday / weekend, holidays, DST (23/25-row days → check `rows_per_period`), level shifts, missing blocks, price caps. Each one either becomes a `regimes` label in the adapter's `score` (one label per period, a few coarse buckets rather than every combination) or is written down as absent.
   Exit: regime list, each marked *labelled* or *absent*.
4. **Generator** (synthetic data only, hard box ≈ 10% of the total time): guess the period, the regime switch, the noise distribution and how the target depends on features. Write the guess as a formula; a correct guess is the largest lever there is. It becomes the first `HYPOTHESIS` entry, tested through `sf-experiment` once the adapter passes `selfcheck`.
   Exit: formula, or "box hit" with what was ruled out.
5. **Hypotheses.** Append three `HYPOTHESIS` entries to FINDINGS, each `mechanism · expected Δ (in MDEs once sf-setup has one, else rough size) · regime it wins in, or "global" for a structural change`. Neither = micro-tweak; replace it.
   Exit: three `HYPOTHESIS` entries appended.

**Reply:** profile numbers · as-of leaks found · regimes · generator formula or ruled-out list · the three hypotheses.
