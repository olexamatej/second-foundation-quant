"""Oracle waterfall on dev: where the missing score lives, ranked, before any tuning.

One base run (L0) and oracle rows gated against it:
  L1        truth as the signal, our `act`            L1 − L0 = signal loss
  L1+noise  truth degraded to our signal RMSE         best forecast at our accuracy (oracle.truth)
  level     truth + one level shift per period        ≈ L1: level error is free, loss is in the shape
  L2        adapter extra `oracle_PnL` (perfect actions)  L2 − L1 = execution loss
  aspect    any `ORACLE = True` copy of the strategy that swaps ONE input for the truth
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from sf_harness.core import ORACLE_SIGNAL, Problem, RunSummary, Strategy, resolve_params
from sf_harness.evaluator import is_oracle_run, run_evaluation
from sf_harness.strategies import get_strategy, is_builtin
from sf_harness.strategies.robust import causal_fill

BAN_SHARE = 0.05  # headroom below 5% of the ceiling: stop working there


def _z(x: float) -> float:
    """Round-off to an honest 0: no "-0.0000"."""
    return 0.0 if abs(x) < 5e-5 else x


@dataclass
class Row:
    label: str
    mean: float
    delta: float
    t: float | None = None  # None: not a gated run (L2 comes from an adapter extra)
    z_req: float | None = None
    run_id: str = ""
    target: bool = False  # a work target (L1, aspects): eligible for BAN


def signal_rmse(problem: Problem, strategy: Strategy, params: dict[str, Any]) -> float | None:
    """RMSE of the strategy's own `signal` vs the dev target, as `fit_predict` would compute it."""
    if not hasattr(strategy, "signal"):
        return None
    split = problem.load_split("dev")
    y = split.test_df[split.target_col].to_numpy(dtype=float)
    sig = np.asarray(strategy.signal(causal_fill(split), params), dtype=float)
    return float(np.sqrt(np.nanmean((sig - y) ** 2)))


def _row(label: str, s: RunSummary, target: bool = False) -> Row:
    g = s.gate
    return Row(label, s.mean_score, g["raw_delta"], g["t_stat"], g["z_required"], s.run_id, target)


def format_waterfall(title: str, l0: RunSummary, rows: list[Row], notes: list[str]) -> str:
    """Pure: the ranked table plus the signal / execution / level-shape reading."""
    ceiling = max([r.delta for r in rows] + [0.0])
    by = {r.label.split(" ")[0]: r for r in rows}
    lines = [
        title,
        f"  {'level':34s} {'mean':>10s} {'Δ vs L0':>10s} {'t':>6s} {'share':>6s}  flag   run_id",
        f"  {'L0 ours':34s} {l0.mean_score:10.4f} {'':>10s} {'':>6s} {'':>6s}         {l0.run_id}",
    ]
    ladder = [r for r in rows if not r.label.startswith("aspect")]
    aspects = sorted((r for r in rows if r.label.startswith("aspect")), key=lambda r: -r.delta)
    for r in ladder + aspects:
        share = r.delta / ceiling if ceiling > 0 else float("nan")
        flag = ""
        if r.target and not share >= BAN_SHARE:
            flag = "BAN"
        elif r.t is not None and r.t <= -r.z_req:
            flag = "worse"
        elif r.t is not None and r.t < r.z_req:
            flag = "noise"
        t_s = f"{r.t:6.2f}" if r.t is not None else f"{'n/a':>6s}"
        share_s = f"{share:6.0%}" if np.isfinite(share) else f"{'n/a':>6s}"
        lines.append(f"  {r.label:34s} {r.mean:10.4f} {_z(r.delta):+10.4f} {t_s} {share_s}  {flag:5s}  {r.run_id}")

    l1, l2 = by.get("L1"), by.get("L2")
    if l1 is not None and l2 is not None:
        sig, exe = _z(l1.delta), _z(l2.delta - l1.delta)
        where = "signal (work on the forecast)" if sig >= exe else "execution (bidding, sizing, abstain)"
        lines.append(f"  signal loss L1−L0 = {sig:+.4f} | execution loss L2−L1 = {exe:+.4f} -> loss is mostly in {where}")
    if l1 is not None and l1.t is not None and l1.t <= -l1.z_req:
        lines.append("  L1 < L0: the perfect signal scores worse through our `act` -> fix execution before the forecast")
    if l1 is not None and l1.delta > 0:
        noisy, level = by.get("L1+noise"), by.get("level")
        if noisy is not None:
            lines.append(
                f"  L1+noise keeps {noisy.delta / l1.delta:.0%} of the signal headroom: the best forecast at our RMSE "
                "(≈0% -> only a lower RMSE pays; well above 0% -> same accuracy, better shaped errors pay: "
                "bias, calibration, which hours/periods carry the error)"
            )
        if level is not None:
            keep = level.delta / l1.delta
            where = "within-period shape (level error is cheap)" if keep >= 0.5 else "period level"
            lines.append(f"  level vs shape keeps {keep:.0%} of the signal headroom -> loss is mostly in the {where}")
    lines += [f"  note: {n}" for n in notes]
    lines.append(
        f"  share = Δ / largest Δ. BAN = work target with share < {BAN_SHARE:.0%}: stop work there. "
        "noise = t < req. Oracle rows are dev only, off the leaderboard and tried #N."
    )
    return "\n".join(lines)


def run_waterfall(
    problem: Problem,
    strategy: Strategy,
    *,
    base_params: dict[str, Any] | None = None,
    aspects: list[str] | None = None,
    noise_sd: float | None = None,
    runs_dir: Path | None = None,
) -> str:
    """Every row is a logged dev run. L0 is ungated (on the leaderboard, not a trial); oracle rows
    are off the leaderboard and `tried #N`."""
    if is_oracle_run(strategy, base_params):
        raise ValueError("L0 must be our causal strategy: drop `oracle_signal` / use a non-oracle strategy.")
    oracles = [(spec, get_strategy(spec)) for spec in aspects or []]
    for spec, s in oracles:  # fail before any run is spent
        if not getattr(s, "ORACLE", False):
            raise ValueError(f"Aspect '{spec}' reads the truth, so its class must set ORACLE = True.")
        if is_builtin(s):
            raise ValueError(f"Aspect '{spec}' is the built-in oracle, which is already L2; pass a copy of "
                             "the strategy that swaps one input for the truth.")
        try:
            resolve_params(s, base_params)
        except ValueError as e:
            raise ValueError(f"Aspect '{spec}' runs with the L0 params, so it must be a copy of the strategy "
                             f"(the built-in `oracle` is already L2): {e}") from None
    params = resolve_params(strategy, base_params)
    defaults = getattr(strategy, "DEFAULTS", {})

    def run(label: str, strat: Strategy, p: dict[str, Any] | None, baseline: str | None = None) -> RunSummary:
        s, _ = run_evaluation(problem, strat, zone="dev", params=p, baseline_run_id=baseline,
                              note=f"waterfall:{label}", runs_dir=runs_dir)
        return s

    l0 = run("L0", strategy, params)
    rows: list[Row] = []
    notes: list[str] = []
    if ORACLE_SIGNAL in defaults:
        clean = {k: 0.0 for k in ("noise_sd", "day_shift_sd") if k in defaults}
        truth = {**params, **clean, ORACLE_SIGNAL: True}
        rows.append(_row("L1 perfect signal", run("L1", strategy, truth, l0.run_id), target=True))
        sd = noise_sd if noise_sd is not None else signal_rmse(problem, strategy, params)
        for key, label in (("noise_sd", "L1+noise"), ("day_shift_sd", "level vs shape")):
            if key not in defaults:
                notes.append(f"{label} skipped: add `{key}: 0.0` to DEFAULTS (strategies/template.py)")
            elif sd is None:
                notes.append(f"{label} skipped: no `signal` method, pass --noise-sd <our RMSE>")
            else:
                s = run(label, strategy, {**truth, key: sd}, l0.run_id)
                rows.append(_row(f"{label} (sd={sd:.3g})", s))
    else:
        notes.append(f"no `{ORACLE_SIGNAL}` param: split the strategy into signal + act "
                     "(strategies/template.py) for L1, L1+noise and level vs shape")

    oracle_pnl = l0.extra_metrics.get("oracle_PnL")
    if oracle_pnl is not None and l0.higher_is_better:
        l2 = oracle_pnl / l0.n_periods  # a total over periods; mean_score is per period
        rows.append(Row("L2 perfect actions (oracle_PnL)", l2, l2 - l0.mean_score))
    else:
        notes.append("no L2: the adapter's score() emits no `oracle_PnL` extra")

    for spec, s in oracles:  # the class name: an aspect copy usually inherits the strategy's `name`
        label = type(s).__name__
        rows.append(_row(f"aspect {label}", run(f"aspect:{label}", s, base_params, l0.run_id), target=True))

    title = (f"=== WATERFALL {strategy.name} on {problem.name} [dev] | L0 {l0.run_id} "
             f"{l0.metric_name}={l0.mean_score:.4f} ===")
    return format_waterfall(title, l0, rows, notes)
