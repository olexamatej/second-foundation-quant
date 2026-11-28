# GLOSSARY.md

One line per term. AGENTS.md, the skills and the CLI output use each word in exactly this sense.

## Zones
- **dev**: train + walk-forward test, free and unlimited; every experiment runs here (`eval` default).
- **select**: validation, 10 queries per problem; used to choose, never to tune.
- **holdout**: test, 2 queries, locked (`--unlock-holdout` + explicit user approval). Optional; with too little data the adapter has none, and select is the last offline check.
- **baseline**: the run id passed as `--baseline`; every Δ is candidate − baseline, paired per period.
- **free baseline**: a built-in strategy (`zero`, `naive`) at defaults without `--baseline`; costs no budget. The first baseline on select, the baseline on holdout.

## Gate output (`eval --baseline`)
- **gate**: 4 checks: trimmed Δ > 0, block-bootstrap p5 > 0, `mean − k·sd` not worse, Newey-West t ≥ req. Binding by default: bootstrap p5 and t at α = 0.05. Trimmed Δ and `mean − 0.5·sd` print as info until the adapter binds them (k, α and binding checks are adapter knobs, `SETUP_DECISIONS.md` G1–G3). `GATE` on select is binding; `GATE[dev]` / `GATE[holdout]` informs.
- **VERDICT:** the line `t vs req | shrink_Δ (tried #N) | MDE`, tagged `NOISE`, `WORSE` or `LIKELY WINNER'S CURSE` when one applies.
- **req**: the t to clear; fixed on dev, Bonferroni over every select query spent on select (failed runs included).
- **tried #N**: distinct gated configs on (problem, zone), summed over all strategies and workers.
- **shrink_Δ**: Δ discounted for best-of-N selection (conservative: it over-penalises); ≤ 0 = the gain may be luck (winner's curse); a note on dev, it blocks a select candidate.
- **MDE**: the Δ this baseline/candidate pair detects with 80% power at its noise; a smaller true gain usually reads as NOISE.
- **[IDENTICAL]**: candidate equals baseline in every period; all flags off must print it (exit 0 on dev). `[Δ=0 NOT IDENTICAL]` = a flag leaks into the base path.

## Runs and data
- **champion `*`**: a chain on select, oldest first: the first `GATE: PASS` against the free baseline, then each `GATE: PASS` against the current champion (`leaderboard`). A PASS against anything else does not take over. None until one passes.
- **flag**: one boolean in `strategy.DEFAULTS` for one mechanic; its default reproduces the base.
- **oracle ladder**: L0 ours · L1 perfect signal, our `act` · L1+noise · L2 perfect actions (`sf-setup`). Oracle runs are dev-only and count in neither the leaderboard nor tried #N.
- **regime**: a per-period label (weekday, holiday, spike, …) the adapter's `score` returns; `diagnose` splits Δ by it.
- **as-of**: when a column becomes known; `feature_cols` = exactly the columns known at gate closure.
- **gate closure**: the market's bid deadline for a period (domain term, unrelated to our gate).

## Lines of work
Lines are hats, not people. Anyone, person or agent, takes one and can hand it on.
- **Eval**: adapter, scorer parity, select and holdout, submissions, the blend.
- **Data**: `sf-discover`, then hypotheses and `sf-debug` probes for both research lines.
- **Exploit**: flags on the current best strategy.
- **Explore**: a different model family as a clean core, gated against Exploit's clean core.
- **lead**: the agent session a person talks to directly. It commits; subagents never do.

## Decisions (FINDINGS.md)
- **HYPOTHESIS**: logged before the run: mechanism · expected Δ in MDEs · regime, or "global".
- **KEEP**: `GATE[dev]: PASS` with no VERDICT tag; flag on, new baseline.
- **HOLD**: `GATE[dev]: PASS`, but the gain sits outside the predicted regime; the flag stays off until `sf-debug` explains it.
- **KILL**: the flag stays off. A new model family worth more time becomes a `HYPOTHESIS` for Explore.
- **PROMOTE**: select `GATE: PASS`; the run is the new champion `*`.
