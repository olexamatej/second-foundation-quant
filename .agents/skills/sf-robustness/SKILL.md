---
name: sf-robustness
description: "Make the select candidate survivable: freeze parity, stress, plateau check, select, holdout, live rounds. Use before any select query and in the last quarter of the time."
---

# sf-robustness

No new mechanics; only make the candidate survivable. Order = cheapest catastrophe first. Run from the main checkout: select and holdout belong to the Eval line.

1. **`freeze <run_id>`** on the dev best → `parity_ok: true` (clean-subprocess replay). FAIL = hidden state or a non-copied module; fix before anything else.
2. **`stress --problem <p> --strategy <s> --params …`**: NaN target/features, ×50 sd outlier, zeroed features, partial last day, unlabelled test (the submission split) → all OK. FAIL → start `fit_predict` with `causal_fill(split)` (`sf_harness/strategies/robust.py`), always return `len(test_df)` predictions, then clip or fall back to `naive`.
3. **Plateau vs needle** (time box ≈ 5% of the total time):
   - `ablate --from <run_id>` (drop mode): remove every flag with t > −1; fewer flags = less overfit selection. Dropping several: one `eval` of the pruned config `--baseline <run_id>` must not be `WORSE` (two redundant flags each look droppable alone).
   - `perturb` (±15% on every non-zero numeric param in `DEFAULTS`/`--params`; a constant hard-coded in `fit_predict` is never tested, so expose tuned thresholds and windows in `DEFAULTS`) → STABLE. FRAGILE → move to the centre of the plateau; no plateau → it was a needle, revert.
   - `diagnose` Half-split not `UNSTABLE`, Drop-top-5 not `FRAGILE`.
   - Simulator: worsen the environment, not only the params (+latency, worse slippage or queue position, input noise). Δ must keep its sign.
   - Seeds (3) only if the model is stochastic (GBM subsample, NN). Spread across seeds > Δ → not real.
4. **Select:** `eval --zone select --baseline <ref>` → GATE PASS. `<ref>` = the free baseline on the first query, then the current champion `*`: `*` is the latest select PASS, so a run gated only against the free baseline can replace a better champion. FAIL → previous champion; never tune on select.
5. **`freeze <select_run_id>`** → `final/<run_id>/` (copy of `sf_harness/`, replay parity) + `submission.<ext>`, refit on every labelled row through the adapter's `load_submission_split` (holdout rows only with `--unlock-holdout`, after step 6). The output must say `refit on all labelled data`; check the file's rows and columns against the organisers' spec.
6. **Holdout** (if the adapter has one; explicit user approval): the baseline must be a holdout run, so first the free baseline `eval --zone holdout --unlock-holdout --strategy naive` (no budget), then the champion with `--unlock-holdout --baseline <that run id>`. A big drop vs select = overfit selection: report it, never fix it.

Exit: steps 1–5 green, or the step that failed and the champion you fell back to.

## Live rounds
Offline zones stay frozen. Live data feeds only the monitor (sim vs server PnL, drift, fill rate). Refit the frozen recipe on all data (`freeze` again once the new rows are in the adapter); never choose a new one. Sim vs server off beyond noise → `sf-setup` step 1.

**Reply:** freeze parity · stress · plateau verdict (flags dropped, perturb, half-split) · select GATE line · frozen id · select budget left.
