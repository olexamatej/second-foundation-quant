"""Terminal leaderboard grouped by (problem, zone) with derived champion status + zone budgets."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from sf_harness.evaluator import HOLDOUT_BUDGET, SELECT_BUDGET
from sf_harness.store import consumes_budget, is_research_run, list_summaries


def _derive_champion_id(runs: list[dict[str, Any]]) -> str | None:
    """Champion = latest research `select` run with GATE: PASS; none until one passes."""
    passed = [
        r for r in runs
        if r["zone"] == "select" and is_research_run(r) and (r.get("gate") or {}).get("passed")
    ]
    return passed[-1]["run_id"] if passed else None


def format_leaderboard(
    problem: str | None = None,
    zone: str | None = None,
    runs_dir: Path | None = None,
) -> str:
    """Render a compact leaderboard grouped cleanly by (problem, zone)."""
    runs = list_summaries(runs_dir=runs_dir)
    if problem:
        runs = [r for r in runs if r["problem"] == problem]
    if not runs:
        return "No runs recorded yet. Run `sf-harness eval ...` first."

    by_problem: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in runs:
        by_problem[r["problem"]].append(r)

    lines: list[str] = ["=== LEADERBOARD ==="]

    for prob_name in sorted(by_problem):
        prob_runs = by_problem[prob_name]
        champ_id = _derive_champion_id(prob_runs)
        n_dev = sum(1 for r in prob_runs if r["zone"] == "dev")
        n_select = sum(1 for r in prob_runs if r["zone"] == "select" and consumes_budget(r))
        n_holdout = sum(1 for r in prob_runs if r["zone"] == "holdout" and consumes_budget(r))
        lines.append(
            f"\n## {prob_name} | budget: dev={n_dev} | "
            f"select={n_select}/{SELECT_BUDGET} | holdout={n_holdout}/{HOLDOUT_BUDGET}"
        )

        zones_present = [z for z in ("select", "dev", "holdout") if (zone is None or z == zone)]
        for z in zones_present:
            z_runs = [r for r in prob_runs if r["zone"] == z and is_research_run(r)]
            if not z_runs:
                continue
            hib = bool(z_runs[0]["higher_is_better"])
            z_runs.sort(key=lambda r: r["mean_score"], reverse=hib)
            direction = "↑" if hib else "↓"
            lines.append(f"  [{z}] ({z_runs[0]['metric_name']} {direction})")
            shown = z_runs[:15]
            w_id = max(36, *(len(r["run_id"]) for r in shown))
            w_st = max(14, *(len(r["strategy"]) for r in shown))
            lines.append(
                f"  {'':2s}{'run_id':{w_id}s} {'strategy':{w_st}s} {'mean':>9s} "
                f"{'cvar10':>9s} {'risk_adj':>9s} {'gate':>6s} {'sha':>8s}"
            )
            for r in shown:
                star = "*" if r["run_id"] == champ_id else " "
                gate_str = "-"
                if r.get("gate") is not None:
                    gate_str = "PASS" if r["gate"]["passed"] else "FAIL"
                lines.append(
                    f"  {star} {r['run_id']:{w_id}s} {r['strategy']:{w_st}s} "
                    f"{r['mean_score']:9.4f} {r['cvar_10']:9.4f} {r.get('risk_adj', float('nan')):9.4f} {gate_str:>6s} "
                    f"{r['git_sha'][:8]:>8s}  {r.get('note', '')}"
                )

    return "\n".join(lines)
