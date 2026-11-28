"""One-call flag ablation on dev -> gain table vs a shared base run.

Modes:
  add  (default): base = flags off; each row turns ONE flag on (+ ALL on).   Δ>0 => flag helps.
  drop          : base = flags on (champion); each row turns ONE flag off.  Δ<0 => flag was carrying weight.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sf_harness.core import ORACLE_SIGNAL, Problem, Strategy, resolve_params
from sf_harness.evaluator import CausalityViolationError, run_evaluation
from sf_harness.stats import verdict_tag


def run_ablation(
    problem: Problem,
    strategy: Strategy,
    *,
    base_params: dict[str, Any] | None = None,
    flags: list[str] | None = None,
    drop: bool = False,
    runs_dir: Path | None = None,
) -> str:
    """Every row is a logged eval run, so it counts toward `tried #N` (winner's-curse shrink)."""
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
    base_sum, _ = run_evaluation(problem, strategy, zone="dev", params=base, note="ablate:base", runs_dir=runs_dir)

    variants = [(f, {**base, f: not drop}) for f in flags]
    if len(flags) > 1 and not drop:
        variants.append(("ALL", {**base, **{f: True for f in flags}}))
    rows, leaks = [], []
    for label, p in variants:
        try:
            s, _ = run_evaluation(
                problem, strategy, zone="dev", params=p, baseline_run_id=base_sum.run_id,
                note=f"ablate:{'-' if drop else '+'}{label}", runs_dir=runs_dir,
            )
        except CausalityViolationError as exc:  # one leaky flag must not hide the other rows
            leaks.append(f"  {label:22s} LEAK: {exc}")
            continue
        rows.append((label, s))

    mode = "DROP (row = flag removed; Δ<0 => flag helps)" if drop else "ADD (row = flag added; Δ>0 => flag helps)"
    lines = [
        f"=== ABLATE {mode} | {strategy.name} on {problem.name} [dev] | base {base_sum.run_id} "
        f"{base_sum.metric_name}={base_sum.mean_score:.4f} ===",
        f"  {'flag':22s} {'Δ':>9s} {'t':>6s} {'shrink_Δ':>9s} {'MDE':>8s} {'boot_p5':>9s} {'tail_Δ':>8s}  "
        f"{'tag':22s} run_id",
    ]
    for label, s in sorted(rows, key=lambda r: -r[1].gate["raw_delta"]):
        g = s.gate
        # shrink_Δ discounts a best-of-N *gain*; in DROP a helpful flag has Δ<0, so it does not apply.
        shrink = "      n/a" if drop else f"{g['shrink_delta']:+9.4f}"
        tag = verdict_tag(g)
        if drop and tag in ("WORSE", "NOISE", "LIKELY WINNER'S CURSE"):
            tag = "CARRIES WEIGHT" if g["t_stat"] <= -g["z_required"] else ""
        lines.append(
            f"  {label:22s} {g['raw_delta']:+9.4f} {g['t_stat']:6.2f} {shrink} "
            f"{g['mde']:8.4f} {g['bootstrap_p5']:+9.4f} {g['paired_tail_gain']:+8.4f}  {tag:22s} {s.run_id}"
        )
    lines += leaks
    all_row = next((s for label, s in rows if label == "ALL"), None)
    if all_row is not None:
        single = sum(s.gate["raw_delta"] for label, s in rows if label != "ALL")
        lines.append(
            f"  interaction: ALL Δ={all_row.gate['raw_delta']:+.4f} vs sum-of-singles {single:+.4f} "
            f"({'synergy' if all_row.gate['raw_delta'] > single else 'overlap/conflict'})"
        )
    z = rows[0][1].gate["z_required"] if rows else float("nan")
    if drop:
        lines.append(f"  t <= -{z:.2f} = flag carries weight, keep it; otherwise removing it does not hurt "
                     "measurably: drop it.")
    else:
        lines.append(f"  t < {z:.2f} = noise; shrink_Δ <= 0 = could be winner's curse at this trial count. "
                     "IDENTICAL = the flag changes nothing.")
    return "\n".join(lines)
