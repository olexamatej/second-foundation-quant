---
name: sf-discover
description: "Data Detective pass on a new dataset (0:00–1:30): profile, as-of audit, regimes, generator reverse-engineering, three hypotheses. Use when data arrives or a column's meaning is unclear."
---

# sf-discover

Goal: know **what is in the data, when each column is known, and where the structure lives** before anyone models. Output feeds the Queue, never a run claim.

1. **Profile.** `discover --problem <p>` → `runs/discovery/<p>/DISCOVERY.md` (train + search only). Note spike / negative share, ACF at 1 / period / week (strong → `naive` is hard to beat), features with |corr| > 0.3.
   Exit: those numbers copied into your reply.
2. **As-of audit**, one row per column: `column | known at (vs gate closure) | usable lag`. Forecasts for `d` are usable; actuals only up to `d-1`. A column you cannot date is a leak until proven otherwise: lag it one period.
   Exit: every column has a row.
3. **Regimes.** Look for breaks the scorer should know about: weekday / weekend, holidays, DST (23/25-row days → check `rows_per_period`), level shifts, missing blocks, price caps. Each one either becomes a `regimes` label in the adapter's `score` or is written down as absent.
   Exit: regime list, each marked *labelled* or *absent*.
4. **Generator** (synthetic data only, hard box 90 min): guess the period, the regime switch, the noise distribution and how the target depends on features. Write the guess as a formula and test it as a strategy flag; a correct guess is the largest lever there is.
   Exit: formula + one `eval` row, or "box hit" with what was ruled out.
5. **Hypotheses.** Three, each `mechanism · expected Δ (in MDEs) · regime it wins in`, into the FINDINGS Queue. No regime = micro-tweak; replace it.
   Exit: three Queue rows.

**Reply:** profile numbers · as-of leaks found · regimes · generator formula or ruled-out list · the three Queue rows.
