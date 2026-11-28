"""Correlation-robust statistics: moving-block bootstrap, Newey-West DM, CVaR, 4-point Promote Gate."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats

from sf_harness.core import DEFAULT_GATE_CHECKS, GateResult


def cvar_tail(scores: np.ndarray, higher_is_better: bool, alpha: float = 0.10) -> float:
    """Worst-alpha% tail mean (CVaR)."""
    arr = np.asarray(scores, dtype=float)
    n = max(1, int(np.ceil(len(arr) * alpha)))
    if higher_is_better:
        return float(np.mean(np.sort(arr)[:n]))
    return float(np.mean(np.sort(arr)[-n:]))


def _newey_west_lag(n: int, h: int = 1) -> int:
    """Automatic Bartlett bandwidth floor(4 * (n/100)^(2/9)), bounded by n - 1."""
    if n <= 2:
        return 0
    nw = int(np.floor(4.0 * ((n / 100.0) ** (2.0 / 9.0))))
    return min(max(h - 1, nw, 1), n - 1)


def newey_west_var(gain: np.ndarray, h: int = 1) -> tuple[float, int]:
    """Bartlett-weighted long-run variance of a gain series (correlation-robust)."""
    d = np.asarray(gain, dtype=float)
    n = len(d)
    d_c = d - float(np.mean(d))
    gamma0 = float(np.dot(d_c, d_c) / n)
    max_lag = _newey_west_lag(n, h=h)
    var = gamma0
    for lag in range(1, max_lag + 1):
        weight = 1.0 - lag / (max_lag + 1.0)
        var += 2.0 * weight * float(np.dot(d_c[lag:], d_c[:-lag]) / n)
    return (var if var > 1e-18 else gamma0), max_lag


def diebold_mariano_gain(
    gain: np.ndarray,
    h: int = 1,
) -> tuple[float, float, int]:
    """Two-sided Newey-West / HLN Diebold-Mariano test on a paired gain series (gain > 0 = better)."""
    d = np.asarray(gain, dtype=float)
    n = len(d)
    if n < 5 or np.allclose(d, 0.0):
        return 0.0, 1.0, 0
    var, max_lag = newey_west_var(d, h=h)
    if var <= 1e-18:
        return 0.0, 1.0, max_lag
    dm_stat = float(np.mean(d)) / np.sqrt(var / n)
    hln = np.sqrt((n + 1 - 2 * h + (h * (h - 1)) / n) / n) if n > 2 * h else 1.0
    dm_adj = float(dm_stat * hln)
    p_val = float(2.0 * stats.t.sf(abs(dm_adj), df=n - 1))
    return dm_adj, p_val, max_lag


def required_t(n_trials: int, n: int, alpha: float = 0.05) -> float:
    """One-sided Student-t quantile after Bonferroni deflation for `n_trials` competing configs."""
    return float(stats.t.ppf(1.0 - alpha / max(1, n_trials), df=max(1, n - 1)))


def _moving_block_bootstrap_p5(
    gain: np.ndarray,
    n_bootstrap: int = 2000,
    seed: int = 42,
    block_len: int | None = None,
    alpha: float = 0.05,
) -> float:
    """`alpha` percentile (p5 at the default) of moving-block bootstrap mean gain (respects serial
    correlation)."""
    n = len(gain)
    if n == 0:
        raise ValueError("Cannot bootstrap empty score array.")
    if n < 3 or np.allclose(gain, 0.0):
        return float(np.mean(gain))

    b = block_len if block_len is not None else min(7, max(2, int(np.ceil(n ** (1.0 / 3.0)))))
    b = min(b, n)
    n_blocks = int(np.ceil(n / b))
    max_start = n - b + 1

    rng = np.random.default_rng(seed)
    starts = rng.integers(0, max_start, size=(n_bootstrap, n_blocks))
    offsets = np.arange(b)[None, None, :]
    idx = (starts[:, :, None] + offsets).reshape(n_bootstrap, -1)[:, :n]
    boot_means = gain[idx].mean(axis=1)
    return float(np.percentile(boot_means, 100.0 * alpha))


def evaluate_promote_gate(
    base_scores: np.ndarray,
    cand_scores: np.ndarray,
    higher_is_better: bool,
    baseline_run_id: str,
    *,
    n_bootstrap: int = 2000,
    seed: int = 42,
    cvar_std_tol: float = 0.05,
    n_trials: int = 1,
    n_tried: int = 1,
    risk_penalty: float = 0.5,
    alpha: float = 0.05,
    binding_checks: tuple[str, ...] = DEFAULT_GATE_CHECKS,
) -> GateResult:
    """4-point correlation-robust Promote Gate.

    Checks: trimmed gain > 0, block-bootstrap p5 (the `alpha` percentile) > 0, risk-adjusted score
    (mean -/+ risk_penalty*sd,
    the objective prior winners optimised) not worse than the baseline's, and the HLN-adjusted
    Newey-West DM t-stat >= `z_required` (one-sided at `alpha`, Bonferroni over `n_trials` competing
    configs; callers pass 1 on dev and the number of select queries spent on select). Only
    `binding_checks` decide `passed`; the others are still computed and reported.

    Informational: CVaR10 of both arms, `paired_tail_gain` (mean gain on the baseline's worst
    10% periods) and `cvar_ok`. Not a check: vs an abstaining `zero` baseline (CVaR 0) any
    trading strategy would fail it. `mde` = (z_req + 0.84) * SE is the true gain this pair of runs
    detects with 80% power; a smaller true gain mostly reads as NOISE (SE, and so MDE, is specific
    to this candidate/baseline pair). `shrink_delta` = raw_delta minus sqrt(2 ln N) * SE, a
    conservative (upper-bound) estimate of the best-of-`n_tried` noise inflation: it over-discounts
    at small N (at N = 5 the expected maximum of 5 iid normals is 1.16, sqrt(2 ln 5) = 1.79).
    """
    base = np.asarray(base_scores, dtype=float)
    cand = np.asarray(cand_scores, dtype=float)
    if base.size == 0 or cand.size == 0:
        raise ValueError("Score arrays must be non-empty.")
    if base.shape != cand.shape:
        raise ValueError(
            f"Baseline ({base.shape}) and candidate ({cand.shape}) period counts differ."
        )

    identical = bool(np.array_equal(base, cand))
    gain = (cand - base) if higher_is_better else (base - cand)
    raw_delta = float(np.mean(gain))
    trimmed_delta = float(stats.trim_mean(gain, proportiontocut=0.10))
    bootstrap_p5 = _moving_block_bootstrap_p5(gain, n_bootstrap=n_bootstrap, seed=seed, alpha=alpha)
    dm_stat, dm_p, dm_lag = diebold_mariano_gain(gain, h=1)
    n = len(gain)
    nw_var, _ = newey_west_var(gain) if n >= 2 else (0.0, 0)
    se = float(np.sqrt(max(nw_var, 0.0) / n))
    z_req = required_t(n_trials, n, alpha)
    t_stat = dm_stat  # one Newey-West statistic everywhere (0.0 when degenerate)
    mde = (z_req + 0.84) * se
    shrink_delta = raw_delta - float(np.sqrt(2.0 * np.log(max(1, n_tried)))) * se

    cvar_base = cvar_tail(base, higher_is_better, alpha=0.10)
    cvar_cand = cvar_tail(cand, higher_is_better, alpha=0.10)
    n_tail = max(1, int(np.ceil(len(base) * 0.10)))
    worst_idx = np.argsort(base)[:n_tail] if higher_is_better else np.argsort(base)[-n_tail:]
    paired_tail_gain = float(np.mean(gain[worst_idx]))

    tol = cvar_std_tol * max(float(np.std(base)), 1e-6)
    cvar_ok = (cvar_cand >= cvar_base - tol) if higher_is_better else (cvar_cand <= cvar_base + tol)

    sign = 1.0 if higher_is_better else -1.0
    risk_adj_gain = float(
        (np.mean(cand) - sign * risk_penalty * np.std(cand))
        - (np.mean(base) - sign * risk_penalty * np.std(base))
    ) * sign

    checks = {
        "trimmed_gain_positive": trimmed_delta > 0.0 and raw_delta > 0.0,
        "block_bootstrap_p5_positive": bootstrap_p5 > 0.0,
        "risk_adj_not_worse": risk_adj_gain >= 0.0,
        "t_clears_required": bool(t_stat >= z_req),
    }

    return GateResult(
        passed=all(checks[c] for c in binding_checks),
        baseline_run_id=baseline_run_id,
        identical=identical,
        raw_delta=raw_delta,
        trimmed_delta=trimmed_delta,
        bootstrap_p5=bootstrap_p5,
        dm_stat=dm_stat,
        dm_p=dm_p,
        dm_lag=dm_lag,
        cvar_baseline=cvar_base,
        cvar_candidate=cvar_cand,
        paired_tail_gain=paired_tail_gain,
        cvar_ok=bool(cvar_ok),
        checks=checks,
        se=se,
        t_stat=float(t_stat),
        n_trials=int(n_trials),
        z_required=z_req,
        mde=mde,
        n_tried=int(n_tried),
        shrink_delta=shrink_delta,
        risk_adj_gain=risk_adj_gain,
        risk_penalty=float(risk_penalty),
        alpha=float(alpha),
        binding_checks=list(binding_checks),
    )


def verdict_tag(gate: dict[str, Any]) -> str:
    """The one tag of a gate dict, first match wins; "" when none applies."""
    if gate["identical"]:
        return "IDENTICAL"
    if gate["raw_delta"] == 0.0:
        return "Δ=0 NOT IDENTICAL"
    if gate["t_stat"] <= -gate["z_required"]:
        return "WORSE"
    if gate["t_stat"] < gate["z_required"]:
        return "NOISE"
    if gate["shrink_delta"] <= 0:
        return "LIKELY WINNER'S CURSE"
    return ""
