"""One-call flag ablation on search -> gain table vs a shared base run.

Modes:
  add  (default): base = flags off; each row turns ONE flag on (+ ALL on).   Δ>0 => flag helps.
  drop          : base = flags on (champion); each row turns ONE flag off.  Δ<0 => flag was carrying weight.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.core import ORACLE_SIGNAL, Problem, SplitZone, Strategy, resolve_params
from src.evaluator import run_evaluation


def run_ablation(
    problem: Problem,
    strategy: Strategy,
    *,
    zone: SplitZone = "search",
    base_params: dict[str, Any] | None = None,
    flags: list[str] | None = None,
    drop: bool = False,
    runs_dir: Path | None = None,
) -> str:
    """Every row is a logged eval run, so it counts toward `tried #N` (winner's-curse shrink)."""
    if zone != "search":
        raise ValueError("ablate runs on --zone search only (select/holdout budgets are for promotion).")
    params = resolve_params(strategy, base_params)
    bool_keys = [k for k, v in params.items() if isinstance(v, bool) and k != ORACLE_SIGNAL]
    if flags is None:
        flags = [k for k in bool_keys if params[k] is drop]  # drop: flags ON in champion; add: OFF
    unknown = sorted(set(flags) - set(bool_keys))
    if unknown:
        raise ValueError(f"Not boolean flags of '{strategy.name}': {unknown}")
    if not flags:
        return "No boolean flags to ablate."

    base = {**params, **{f: drop for f in flags}}  # drop: all on; add: all off
    base_sum, _ = run_evaluation(problem, strategy, zone=zone, params=base, note="ablate:base", runs_dir=runs_dir)

    variants = [(f, {**base, f: not drop}) for f in flags]
    if len(flags) > 1 and not drop:
        variants.append(("ALL", {**base, **{f: True for f in flags}}))
    rows = []
    for label, p in variants:
        s, _ = run_evaluation(
            problem, strategy, zone=zone, params=p, baseline_run_id=base_sum.run_id,
            note=f"ablate:{'-' if drop else '+'}{label}", runs_dir=runs_dir,
        )
        rows.append((label, s))

    mode = "DROP (row = flag removed; Δ<0 => flag helps)" if drop else "ADD (row = flag added; Δ>0 => flag helps)"
    lines = [
        f"=== ABLATE {mode} | {strategy.name} on {problem.name} [{zone}] | base {base_sum.run_id} "
        f"{base_sum.metric_name}={base_sum.mean_score:.4f} ===",
        f"  {'flag':22s} {'Δ':>9s} {'t':>6s} {'shrink_Δ':>9s} {'MDE':>8s} {'boot_p5':>9s} {'tail_Δ':>8s}  run_id",
    ]
    for label, s in sorted(rows, key=lambda r: -r[1].gate["raw_delta"]):
        g = s.gate
        # shrink_Δ discounts a best-of-N *gain*; in DROP a helpful flag has Δ<0, so it does not apply.
        shrink = "      n/a" if drop else f"{g['shrink_delta']:+9.4f}"
        lines.append(
            f"  {label:22s} {g['raw_delta']:+9.4f} {g['t_stat']:6.2f} {shrink} "
            f"{g['mde']:8.4f} {g['bootstrap_p5']:+9.4f} {g['paired_tail_gain']:+8.4f}  {s.run_id}"
        )
    all_row = next((s for label, s in rows if label == "ALL"), None)
    if all_row is not None:
        single = sum(s.gate["raw_delta"] for label, s in rows if label != "ALL")
        lines.append(
            f"  interaction: ALL Δ={all_row.gate['raw_delta']:+.4f} vs sum-of-singles {single:+.4f} "
            f"({'synergy' if all_row.gate['raw_delta'] > single else 'overlap/conflict'})"
        )
    if drop:
        lines.append("  t < -1 = flag carries weight, keep it; t > -1 = removing it does not hurt, drop it.")
    else:
        lines.append("  t < 1.65 = noise; shrink_Δ <= 0 = could be winner's curse at this trial count.")
    return "\n".join(lines)
