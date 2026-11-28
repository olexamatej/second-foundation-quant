"""±15% parameter perturbation & robustness check (dev only, runs not saved)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from sf_harness.core import Problem, Strategy, resolve_params
from sf_harness.evaluator import run_evaluation


def run_perturbation_check(
    problem: Problem,
    strategy: Strategy,
    *,
    base_params: dict[str, Any] | None = None,
    jitter: float = 0.15,
    runs_dir: Path | None = None,
) -> str:
    """Jitter every non-zero numeric param in strategy.DEFAULTS + overrides by ±jitter.

    Dev only: 1 + 2K evals would burn the select/holdout budget in one command.
    """
    params = resolve_params(strategy, base_params)
    base_summary, base_out = run_evaluation(
        problem,
        strategy,
        zone="dev",
        params=params,
        kind="perturb",
        check_causality=False,
        runs_dir=runs_dir,
        save=False,
    )
    base_score = base_summary.mean_score
    base_std = max(float(np.std(base_out.period_scores)), 1e-6)
    hib = base_summary.higher_is_better

    lines = [
        f"=== PERTURBATION CHECK (±{int(jitter * 100)}%) ===",
        f"Problem: {problem.name} | Strategy: {strategy.name} | Zone: dev",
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

    worst_degradation, n_tested = 0.0, 0
    for key in numeric_keys:
        orig = params[key]
        for sign in (-1, 1):
            p_mut = dict(params)
            if isinstance(orig, int):  # step >= 1, else a small int (2 * 0.85 -> 2) never moves
                val = orig + sign * max(1, round(abs(orig) * jitter))
                p_mut[key] = max(1, val) if orig > 0 else val
            else:
                p_mut[key] = float(orig * (1.0 + sign * jitter))
            if p_mut[key] == orig:
                lines.append(f"  {key}={orig!r:12s} ({sign * jitter:+.0%}): not tested, the value cannot move")
                continue
            res, _ = run_evaluation(
                problem,
                strategy,
                zone="dev",
                params=p_mut,
                kind="perturb",
                check_causality=False,
                runs_dir=runs_dir,
                save=False,
            )
            n_tested += 1
            delta = (res.mean_score - base_score) if hib else (base_score - res.mean_score)
            degradation = max(0.0, -delta)
            worst_degradation = max(worst_degradation, degradation)
            lines.append(
                f"  {key}={p_mut[key]!r:12s} ({p_mut[key] / orig - 1.0:+.0%}): "
                f"mean={res.mean_score:.4f} (gain={delta:+.4f}) | cvar10={res.cvar_10:.4f}"
            )

    if not n_tested:
        lines.append("\nNo parameter could move: nothing tested, no verdict.")
        return "\n".join(lines)
    std_ratio = worst_degradation / base_std
    verdict = "STABLE" if std_ratio <= 0.10 else f"FRAGILE (>0.10*std drop under ±{jitter:.0%} jitter)"
    lines.append(
        f"\nWorst degradation: {worst_degradation:.4f} ({std_ratio:.3f}x std) -> {verdict}"
    )
    return "\n".join(lines)
