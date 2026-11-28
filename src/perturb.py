"""±15% parameter perturbation & robustness check (logged against zone budgets)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from src.core import Problem, SplitZone, Strategy, resolve_params
from src.evaluator import run_evaluation


def run_perturbation_check(
    problem: Problem,
    strategy: Strategy,
    *,
    zone: SplitZone = "search",
    base_params: dict[str, Any] | None = None,
    jitter: float = 0.15,
    unlock_holdout: bool = False,
    runs_dir: Path | None = None,
) -> str:
    """Jitter every non-zero numeric param in strategy.DEFAULTS + overrides by ±jitter.

    Search only: 1 + 2K evals would burn the select/holdout budget in one command.
    """
    if zone != "search":
        raise ValueError("perturb runs on search only; plateau checks are exploration, not selection.")
    params = resolve_params(strategy, base_params)
    log_runs = zone in ("select", "holdout")
    base_summary, base_out = run_evaluation(
        problem,
        strategy,
        zone=zone,
        params=params,
        kind="perturb",
        unlock_holdout=unlock_holdout,
        check_causality=False,
        runs_dir=runs_dir,
        save=log_runs,
    )
    base_score = base_summary.mean_score
    base_std = max(float(np.std(base_out.period_scores)), 1e-6)
    hib = base_summary.higher_is_better

    lines = [
        f"=== PERTURBATION CHECK (±{int(jitter * 100)}%) ===",
        f"Problem: {problem.name} | Strategy: {strategy.name} | Zone: {zone}",
        f"Nominal ({params}): mean={base_score:.4f} | std={base_std:.4f} | cvar10={base_summary.cvar_10:.4f}",
        "",
    ]

    numeric_keys = [
        k
        for k, v in params.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v != 0
    ]
    if not numeric_keys:
        lines.append("No non-zero numeric parameters in strategy defaults/params to perturb.")
        return "\n".join(lines)

    worst_degradation = 0.0
    for key in numeric_keys:
        orig = params[key]
        for mult in (1.0 - jitter, 1.0 + jitter):
            p_mut = dict(params)
            val = orig * mult
            p_mut[key] = max(1, int(round(val))) if isinstance(orig, int) else float(val)
            res, _ = run_evaluation(
                problem,
                strategy,
                zone=zone,
                params=p_mut,
                kind="perturb",
                unlock_holdout=unlock_holdout,
                check_causality=False,
                runs_dir=runs_dir,
                save=log_runs,
            )
            delta = (res.mean_score - base_score) if hib else (base_score - res.mean_score)
            degradation = max(0.0, -delta)
            worst_degradation = max(worst_degradation, degradation)
            lines.append(
                f"  {key}={p_mut[key]!r:12s} ({mult - 1.0:+.0%}): "
                f"mean={res.mean_score:.4f} (gain={delta:+.4f}) | cvar10={res.cvar_10:.4f}"
            )

    std_ratio = worst_degradation / base_std
    verdict = "STABLE" if std_ratio <= 0.10 else "FRAGILE (>0.10*std drop under ±15% jitter)"
    lines.append(
        f"\nWorst degradation: {worst_degradation:.4f} ({std_ratio:.3f}x std) -> {verdict}"
    )
    return "\n".join(lines)
