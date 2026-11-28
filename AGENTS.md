# AGENTS.md — hard rules

Terms (zones, gate, VERDICT, tried #N, lines, decisions): `GLOSSARY.md`. Zones: `dev` (free) · `select` (10 queries/problem) · `holdout` (2, locked; optional).

1. **Holdout is locked.** Read, slice, plot or run `--zone holdout` only with explicit user approval in the current turn.
2. **Single source of truth.** Every reported number comes from `sf-harness eval|ablate`. The causality probe and the budgets are automatic; the adapter's `feature_cols` must list every column known at gate closure, and `--no-causality-check` works on dev only.
3. **One mechanic = one flag** in `strategy.DEFAULTS`; defaults reproduce the base, so all flags off prints `[IDENTICAL]`.
4. **The gate decides.** KEEP needs `GATE[dev]: PASS` with no VERDICT tag; PROMOTE needs select `GATE: PASS` against the current champion `*` (the free baseline only before the first PASS). `ablate`/`perturb` run on dev only.
5. **FINDINGS.md is an append-only log**: a `HYPOTHESIS` entry before a run, a decision entry (`KEEP` / `KILL` / `PROMOTE`) after it, linked by slug. Append at the end only; parallel appends merge without conflicts. The ledger already holds every run.
6. **Own path, no worktrees by default.** Parallel agents share the main checkout; each writes only its own new file (`sf_harness/strategies/<idea>.py`) or nothing, and only the lead commits. A worktree only when an agent must edit shared code, through `sf-swarm`, ≤ 3 open; worktrees share the main checkout's `runs/` and `data/`. Only the Eval line, in the main checkout of **one machine**, runs select or holdout: budgets count local `runs/summary/`, so 4 laptops would each get their own 10.
7. **Skills** (`.agents/skills/`): `sf-discover` when data arrives · `sf-setup` on a new problem (first ~2 h) · `sf-experiment` for every change and after every gated run · `sf-debug` when a result surprises you · `sf-swarm` only when the user asks for it · `sf-robustness` before any select query and from 9:00.
8. **Tests are temporary.** Verify a change with a throwaway check (a script in `/tmp`, a CLI run), then delete it; never commit a test. `selfcheck --problem <p>` is the only standing check.
9. **Conventional Commits:** `type(scope): imperative summary`, one logical change per commit. Types: `feat` `fix` `perf` `refactor` `docs` `chore`. Scope = the strategy, problem or module (`feat(ridge): add hour-of-day flag`). A kept experiment puts its evidence in the body: run id, `VERDICT:` line.

## Clock (12 h, 4 lines)
Lines are hats, not people (`GLOSSARY.md`): **Eval** · **Data** · **Exploit** · **Explore**.

| Time | Phase | Exit |
|---|---|---|
| 0:00–2:00 | `sf-discover` ∥ `sf-setup` | cent parity, valid submit, ceiling, 3+ open hypotheses |
| 2:00–9:00 | Exploit ∥ Explore, `sf-experiment` loop | ≤ 3 select queries spent |
| 9:00–12:00 | `sf-robustness` | freeze parity, select PASS, holdout 1× (if there is one) |

## Incumbent trap
- Explore is gated against Exploit's clean core (no overlays), time box ≥ 2 h.
- **Stall trigger:** 2–3 oracle-backed hypotheses in a row on Exploit come back `NOISE` → stop patching; that hat moves to Explore.
- **Blend at 7:00** (Eval): 50/50, gated against each; beats both at t ≥ req → new best. Correlation doesn't predict it (0.945, blend still won at t=2.29).
- ~80% of pre-freeze time goes to structural leaps, not flags.
