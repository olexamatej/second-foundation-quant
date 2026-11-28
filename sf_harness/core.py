"""Core protocols, data models, path anchoring, and reproducibility helpers."""

from __future__ import annotations

import functools
import hashlib
import inspect
import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal, Protocol

import numpy as np
import pandas as pd

SplitZone = Literal["dev", "select", "holdout"]
RunKind = Literal["eval", "perturb"]


def harness_home() -> Path:
    """Anchor data/ and runs/ to SF_HARNESS_HOME, else the package root in the MAIN git checkout.

    Every `git worktree` of the repo resolves to the main checkout, so all agents share one
    runs/ (ledger, select/holdout budgets, `tried #N`) and one data/.
    """
    env = os.environ.get("SF_HARNESS_HOME")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    root = next((p for p in here.parents if (p / "pyproject.toml").exists()), None)
    if root is None:
        return Path.cwd()
    main = _main_checkout_root(root)
    return main if main and (main / "pyproject.toml").exists() else root


@functools.cache
def _main_checkout_root(root: Path) -> Path | None:
    """`root` mapped into the main worktree (`root` itself when already there); None without git."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir"],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
        ).split("\n")
        top, common = Path(out[0]).resolve(), Path(out[1]).resolve()
        if common.name != ".git":  # bare repo or unusual layout: stay local
            return None
        return common.parent / root.relative_to(top)
    except Exception:
        return None


def compute_data_fingerprint(
    problem_name: str,
    zone: str,
    period_ids: list[str],
    y_true: np.ndarray | None,
    config: dict[str, Any] | None = None,
) -> str:
    """Stable hash of problem config + period_ids + y_true to prevent silent miscomparisons."""
    h = hashlib.sha256()
    h.update(f"{problem_name}|{zone}|".encode())
    h.update(json.dumps(config or {}, sort_keys=True).encode())
    h.update("|".join(period_ids).encode())
    if y_true is not None:
        arr = np.round(np.asarray(y_true, dtype=np.float64), 6)
        h.update(arr.tobytes())
    return h.hexdigest()[:16]


@dataclass
class DatasetSplit:
    """Train/test split for a specific evaluation zone."""

    zone: SplitZone | Literal["submission"]  # submission = the organisers' unlabelled test, never scored
    train_df: pd.DataFrame
    test_df: pd.DataFrame
    target_col: str
    time_col: str = "Date"
    feature_cols: list[str] = field(default_factory=list)
    # Rows per decision period (one gate closure): 24 hourly, 96 for 15-min. Causality probe,
    # oracle level shifts and seasonal lags use it.
    rows_per_period: int = 24


@dataclass
class EvaluationOutput:
    """Standard per-period evaluation output produced by a Problem adapter."""

    metric_name: str
    higher_is_better: bool
    period_ids: list[str]
    period_scores: np.ndarray  # shape (n_periods,)
    data_fingerprint: str
    y_true: np.ndarray | None = None
    y_pred: np.ndarray | None = None
    timestamps: list[str] | None = None
    regimes: list[str] | None = None
    extra_metrics: dict[str, float] = field(default_factory=dict)
    hourly_results: dict[str, list[float]] | None = None


class Strategy(Protocol):
    """Any model / trading policy evaluated by the harness."""

    name: str
    DEFAULTS: dict[str, Any]

    def fit_predict(
        self,
        split: DatasetSplit,
        params: dict[str, Any],
    ) -> np.ndarray:
        """Fit on split.train_df (strictly causal) and predict for split.test_df."""
        ...


class Problem(Protocol):
    """Thin problem adapter separating domain data/scoring from generic harness stats."""

    name: str
    metric_name: str
    higher_is_better: bool

    def load_full_data(self, allow_holdout: bool = False) -> pd.DataFrame:
        """Return dataset for discovery (train+dev only unless allow_holdout=True)."""
        ...

    def load_split(self, zone: SplitZone) -> DatasetSplit:
        """Return strictly chronological (train_df, test_df) for the requested zone."""
        ...

    def score(self, split: DatasetSplit, y_pred: np.ndarray) -> EvaluationOutput:
        """Compute per-period scores, regimes, fingerprint, and optional extra metrics."""
        ...


# Param that swaps a strategy's signal for the test truth (oracle waterfall L1). Dev only.
ORACLE_SIGNAL = "oracle_signal"


def resolve_params(strategy: Strategy, raw_params: dict[str, Any] | None) -> dict[str, Any]:
    """Validate param keys against strategy.DEFAULTS and return effective merged params."""
    defaults = dict(getattr(strategy, "DEFAULTS", {}))
    provided = dict(raw_params or {})
    unknown = sorted(set(provided) - set(defaults))
    if unknown:
        raise ValueError(
            f"Unknown param(s) for strategy '{strategy.name}': {unknown}. "
            f"Allowed: {sorted(defaults)}"
        )
    merged = dict(defaults)
    merged.update(provided)
    return merged


GATE_CHECKS = (
    "trimmed_gain_positive",
    "block_bootstrap_p5_positive",
    "risk_adj_not_worse",
    "t_clears_required",
)
# Binding by default: the two significance tests. Trimmed Δ and risk_adj are metric assumptions
# (rare events, a variance penalty), so they print as info until the adapter opts in (G1, G3).
DEFAULT_GATE_CHECKS = ("block_bootstrap_p5_positive", "t_clears_required")


def gate_settings(problem: Any) -> dict[str, Any]:
    """Gate knobs a problem adapter may set as class attributes (SETUP_DECISIONS.md G1-G3).

    `risk_penalty` (k in mean -/+ k*sd), `gate_alpha` (one-sided level before Bonferroni) and
    `gate_checks` (the checks that decide PASS; the rest are printed as info). Defaults: k = 0.5 (info
    only), alpha = 0.05, DEFAULT_GATE_CHECKS.
    """
    checks = tuple(getattr(problem, "gate_checks", DEFAULT_GATE_CHECKS))
    unknown = set(checks) - set(GATE_CHECKS)
    if not checks or unknown:
        raise ValueError(f"gate_checks must be a non-empty subset of {GATE_CHECKS}; got {checks}.")
    return {
        "risk_penalty": float(getattr(problem, "risk_penalty", 0.5)),
        "alpha": float(getattr(problem, "gate_alpha", 0.05)),
        "binding_checks": checks,
    }


@dataclass
class GateResult:
    """Result of the 4-point Promote Gate (see `stats.evaluate_promote_gate`)."""

    passed: bool
    baseline_run_id: str
    identical: bool
    raw_delta: float
    trimmed_delta: float
    bootstrap_p5: float
    dm_stat: float
    dm_p: float
    dm_lag: int
    cvar_baseline: float
    cvar_candidate: float
    paired_tail_gain: float
    cvar_ok: bool
    checks: dict[str, bool]
    se: float = 0.0
    t_stat: float = 0.0
    n_trials: int = 1
    z_required: float = 0.0
    mde: float = 0.0
    n_tried: int = 1
    shrink_delta: float = 0.0
    risk_adj_gain: float = 0.0
    risk_penalty: float = 0.5
    alpha: float = 0.05
    binding_checks: list[str] = field(default_factory=lambda: list(DEFAULT_GATE_CHECKS))

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k, v in list(d.items()):
            if isinstance(v, float):
                d[k] = round(v, 6)
        return d


@dataclass
class RunSummary:
    """Compact summary saved per run in runs/summary/ (works across machines without artifacts)."""

    run_id: str
    timestamp_utc: str
    problem: str
    strategy: str
    strategy_spec: str
    zone: SplitZone
    kind: RunKind
    metric_name: str
    higher_is_better: bool
    mean_score: float
    median_score: float
    cvar_10: float
    risk_adj: float
    n_periods: int
    wall_seconds: float
    data_fingerprint: str
    period_ids: list[str]
    period_scores: list[float]
    params: dict[str, Any]
    extra_metrics: dict[str, float]
    git_sha: str
    strategy_sha256: str
    causality_checked: bool = False
    causality_disabled: bool = False
    oracle: bool = False  # read the test truth (dev only, off the leaderboard and tried #N)
    code_sha256: str = ""  # whole sf_harness/ + strategy file: key of the causality-probe cache
    risk_penalty: float = 0.5  # k in risk_adj = mean -/+ k*sd (adapter `risk_penalty`)
    reference: bool = False
    note: str = ""
    select_runs_so_far: int | None = None
    gate: dict[str, Any] | None = None


def get_git_sha(cwd: Path | None = None) -> str:
    """Return short git SHA (with -dirty suffix if modified, staged, or untracked files exist)."""
    workdir = cwd or Path(__file__).resolve().parent  # the code that ran, not the shared runs home
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=workdir,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        status = subprocess.check_output(  # the package only: new runs/summary files are not code
            ["git", "status", "--porcelain", "--", "."],
            cwd=workdir,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return f"{sha}-dirty" if status else sha
    except Exception:
        return "nogit"


def get_object_source_path(obj: Any) -> Path | None:
    """Return path to the source file defining a strategy."""
    try:
        src = inspect.getsourcefile(type(obj)) or inspect.getsourcefile(obj)
        return Path(src).resolve() if src else None
    except Exception:
        return None


def get_code_sha256(obj: Any) -> str:
    """Hash the strategy identity, every package source file, and external strategy source.

    The causality probe is cached on this, so an edit to a helper module, a problem adapter or the
    harness itself re-probes. Different strategies can use the same parameter names and values.
    `get_object_sha256` keys `tried #N`.
    """
    pkg = Path(__file__).resolve().parent
    files = sorted(pkg.rglob("*.py"))
    src = get_object_source_path(obj)
    if src is not None and src.exists() and not src.is_relative_to(pkg):
        files.append(src)
    h = hashlib.sha256()
    cls = obj if isinstance(obj, type) else type(obj)
    h.update(f"{cls.__module__}:{cls.__qualname__}".encode())
    h.update(b"\0")
    for f in files:
        h.update(f.relative_to(pkg).as_posix().encode() if f.is_relative_to(pkg) else f.name.encode())
        h.update(b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:12]


def get_object_sha256(obj: Any) -> str:
    """Hash the defining source file + class name (several strategies can share one file)."""
    src_path = get_object_source_path(obj)
    if src_path and src_path.exists():
        cls = type(obj) if not isinstance(obj, type) else obj
        ident = f"{cls.__module__}:{cls.__qualname__}".encode()
        return hashlib.sha256(src_path.read_bytes() + b"\0" + ident).hexdigest()[:12]
    return "unknown"
