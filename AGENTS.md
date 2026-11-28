# AGENTS.md — hard rules

Zones: `search` = train/walk-forward (free) · `select` = validation (10 queries/problem) · `holdout` = test (2, locked).

1. **Holdout is locked.** Read, slice, plot or run `--zone holdout` only with explicit user approval in the current turn.
2. **Single source of truth.** Every reported number comes from `sf-harness eval|ablate`. The causality probe and the budgets are automatic.
3. **One mechanic = one flag** in `strategy.DEFAULTS`; defaults reproduce the base, so all flags off prints `[IDENTICAL]`.
4. **Gate** (4 checks): trimmed Δ > 0, block-bootstrap p5 > 0, `mean − 0.5·sd` not worse, Newey-West t ≥ req. Champion `*` = latest select GATE PASS. `ablate`/`perturb` run on search only.
5. **FINDINGS.md holds decisions** (kill / promote / switch line) in its template, plus the top-5 idea queue. The ledger already holds every run.
6. **Skills** (`.agents/skills/`): `sf-decide` after every gated `eval` or `ablate` · `sf-explore` on new data (first ~2 h) · `sf-debug` when a result surprises you · `sf-robustness` before any select query and from 9:00.
