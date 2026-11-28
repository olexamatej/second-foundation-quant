---
name: sf-robustness
description: "Make the select candidate survivable: freeze parity, stress, plateau check, select, holdout, live rounds. Use before any select query and in the last quarter of the time."
---

# sf-robustness

No new mechanics; only make the candidate survivable. Run checks in order of cheapest failure first. Run from the main checkout, because select and holdout belong to the Eval line.

1. **`freeze <run_id>`** on the dev best must return `parity_ok: true` (clean-subprocess replay). A FAIL means hidden state or a non-copied module; fix it before anything else.
2. **`stress --problem <p> --strategy <s> --params …`** tests NaN target/features, ×50 sd outlier, zeroed features, partial last day, and unlabelled test (the submission split); all must return OK. On FAIL, start `fit_predict` with `causal_fill(split)` (`sf_harness/strategies/robust.py`), always return `len(test_df)` predictions, and clip or fall back to `naive`.
3. **Plateau vs needle** (time box ≈ 10% of the total time):
   - Run `ablate --from <run_id>` (drop mode) and remove every flag with t > −1.5 (it adds less than t = 1.5); fewer flags mean less overfit selection. When dropping several flags, run one `eval` of the pruned config with `--baseline <run_id>` and confirm it is not `WORSE` (two redundant flags each look droppable alone).
   - **One joint sweep**, the only fine tuning. Pick the 4–6 parameters that matter most among the remaining flags and params and declare their ranges before the first run. Evaluate at most 30 random points on dev with `eval --params … --baseline <run_id>` in a shell loop. Take the centre of the region where neighbouring points score close to the best, not the best point itself. Every point raises `tried #N`.
   - Run `perturb` (±15% on every non-zero numeric param in `DEFAULTS`/`--params`; a constant hard-coded in `fit_predict` is never tested, so expose tuned thresholds and windows in `DEFAULTS`) and confirm STABLE. On FRAGILE, move to the centre of the plateau; if there is no plateau, it was a needle and you should revert.
   - `diagnose` Half-split not `UNSTABLE`, Drop-top-5 not `FRAGILE`.
   - **Placebo.** Behind a dev-only flag (default off), flip the sign of the new signal and run a dev eval with `--baseline <candidate_run_id>`; it must say `WORSE`. Delay it by 2–5× its horizon; Δ must turn negative (`WORSE` or `NOISE`). Otherwise the gain does not come from the signal.
   - In a simulator, worsen the environment, not only the params (+latency, worse slippage or queue position, input noise). Δ must keep its sign.
   - Run 3 seeds only if the model is stochastic (GBM subsample, NN). If spread across seeds exceeds Δ, the gain is not real.
4. **Select.** Before each query, spawn one subagent with only the strategy diff against `<ref>` and the claim (Δ, regime). It looks for a leak, look-ahead or a gain carried by 2–3 periods (`diagnose` worst and best periods) and reports each finding with the line that shows it. Fix or drop what it finds before you spend the query. Then run `eval --zone select --baseline <ref>` and require GATE PASS. `<ref>` is the free baseline on the first query, then the current champion `*`, because only a PASS against the current champion takes over `*` (GLOSSARY.md). On FAIL, keep the previous champion and never tune on select.
5. **`freeze <select_run_id>`** writes `final/<run_id>/` (copy of `sf_harness/`, replay parity) and `submission.<ext>`, refit on every labelled row through the adapter's `load_submission_split` (holdout rows only with `--unlock-holdout`, after step 6). The output must say `refit on all labelled data`; check the file's rows and columns against the organisers' spec.
6. **Holdout** (if the adapter has one, with explicit user approval). The baseline must be a holdout run, so run the free baseline `eval --zone holdout --unlock-holdout --strategy naive` (no budget) first, then the champion with `--unlock-holdout --baseline <that run id>`. A big drop vs select means overfit selection; report it and never fix it.

Exit: steps 1–5 green (and 6 if there is a holdout), or the step that failed and the champion you fell back to.

## Live rounds
A live market bot follows `sf-live`; there a candidate that passes the dev gate replaces the running strategy. For scored submission rounds: offline zones stay frozen. Live data feeds only the monitor (sim vs server PnL, drift, fill rate). Refit the frozen recipe on all data (`freeze` again once the new rows are in the adapter); never choose a new one. If sim vs server diverges beyond noise, return to `sf-setup` step 1.

**Reply:** freeze parity · stress · plateau verdict (flags dropped, perturb, half-split) · select GATE line · frozen id · select budget left.
