"""Conflict-free run storage + append-only crash/timeout ledger anchored to harness_home()."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sf_harness.core import EvaluationOutput, RunSummary, harness_home


def default_runs_dir(root: Path | None = None) -> Path:
    base = root if root is not None else harness_home()
    return base / "runs"


def make_run_id(zone: str, strategy: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short = uuid.uuid4().hex[:6]
    safe_strat = strategy.replace("/", "_").replace(":", "_").replace(".", "_")
    return f"{ts}_{zone}_{safe_strat}_{short}"


def append_ledger(record: dict[str, Any], runs_dir: Path | None = None) -> Path:
    """Append one JSONL status row (ok / crash / timeout / causality_fail) to runs/ledger.jsonl."""
    rdir = runs_dir or default_runs_dir()
    rdir.mkdir(parents=True, exist_ok=True)
    path = rdir / "ledger.jsonl"
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return path


def read_ledger(runs_dir: Path | None = None, limit: int | None = 20) -> list[dict[str, Any]]:
    rdir = runs_dir or default_runs_dir()
    path = rdir / "ledger.jsonl"
    if not path.exists():
        return []
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows if limit is None else rows[-limit:]


def save_run(
    summary: RunSummary,
    eval_output: EvaluationOutput,
    runs_dir: Path | None = None,
) -> tuple[Path, Path]:
    rdir = runs_dir or default_runs_dir()
    summary_dir = rdir / "summary"
    artifact_dir = rdir / "artifacts"
    summary_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir.mkdir(parents=True, exist_ok=True)

    summary_path = summary_dir / f"{summary.run_id}.json"
    summary_path.write_text(json.dumps(asdict(summary), indent=2) + "\n", encoding="utf-8")

    artifact_payload: dict[str, Any] = {
        "run_id": summary.run_id,
        "problem": summary.problem,
        "strategy": summary.strategy,
        "zone": summary.zone,
        "data_fingerprint": summary.data_fingerprint,
        "metric_name": eval_output.metric_name,
        "higher_is_better": eval_output.higher_is_better,
        "period_ids": eval_output.period_ids,
        "period_scores": np.asarray(eval_output.period_scores, dtype=float).tolist(),
        "regimes": eval_output.regimes,
    }
    if eval_output.y_true is not None and eval_output.y_pred is not None:
        artifact_payload["y_true"] = np.asarray(eval_output.y_true, dtype=float).tolist()
        artifact_payload["y_pred"] = np.asarray(eval_output.y_pred, dtype=float).tolist()
    if eval_output.timestamps is not None:
        artifact_payload["timestamps"] = eval_output.timestamps
    if eval_output.hourly_results is not None:
        artifact_payload["hourly_results"] = eval_output.hourly_results

    artifact_path = artifact_dir / f"{summary.run_id}.json"
    artifact_path.write_text(json.dumps(artifact_payload), encoding="utf-8")
    return summary_path, artifact_path


def _resolve_json(folder: Path, run_id: str, label: str) -> dict[str, Any]:
    path = folder / f"{run_id}.json"
    if not path.exists():
        matches = sorted(folder.glob(f"*{run_id}*.json")) if folder.exists() else []
        if len(matches) > 1:
            names = ", ".join(m.stem for m in matches[:5])
            raise FileNotFoundError(f"'{run_id}' matches {len(matches)} runs ({names}, ...): give more of the id")
        if not matches:
            raise FileNotFoundError(f"Run {label} not found for '{run_id}' in {folder}")
        path = matches[0]
    return json.loads(path.read_text(encoding="utf-8"))


def load_summary(run_id: str, runs_dir: Path | None = None) -> dict[str, Any]:
    rdir = runs_dir or default_runs_dir()
    return _resolve_json(rdir / "summary", run_id, "summary")


def load_artifact(run_id: str, runs_dir: Path | None = None) -> dict[str, Any]:
    rdir = runs_dir or default_runs_dir()
    return _resolve_json(rdir / "artifacts", run_id, "artifact")


def list_summaries(runs_dir: Path | None = None) -> list[dict[str, Any]]:
    rdir = runs_dir or default_runs_dir()
    sdir = rdir / "summary"
    if not sdir.exists():
        return []
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(sdir.glob("*.json"))]


FAILED_STATUSES = ("crash", "timeout", "causality_fail")


def count_zone_runs(
    problem: str,
    zone: str,
    runs_dir: Path | None = None,
) -> int:
    """Budget-consuming queries for (problem, zone): saved runs minus free baselines, plus failed runs.

    A crash, timeout or failed probe saw the zone's data too (a strategy could print its score and
    raise), so it costs a query like a finished run.
    """
    saved = sum(
        1
        for r in list_summaries(runs_dir=runs_dir)
        if r.get("problem") == problem and r.get("zone") == zone and consumes_budget(r)
    )
    failed = sum(
        1
        for r in read_ledger(runs_dir=runs_dir, limit=None)
        if r.get("problem") == problem and r.get("zone") == zone
        and r.get("status") in FAILED_STATUSES and consumes_budget(r)
    )
    return saved + failed


def has_verified_causality(
    problem: str,
    code_sha256: str,
    params: dict[str, Any] | None = None,
    runs_dir: Path | None = None,
) -> bool:
    """True if exactly this code (`core.get_code_sha256`) with exactly these params already passed
    the probe on this problem. Any edit or any param change re-probes: `lag=24 -> 1` can look ahead."""
    if not code_sha256:
        return False
    pkey = _params_key(params)
    return any(
        r.get("problem") == problem
        and r.get("code_sha256") == code_sha256
        and _params_key(r.get("params")) == pkey
        and r.get("causality_checked") is True
        for r in list_summaries(runs_dir=runs_dir)
    )


def _params_key(params: dict[str, Any] | None) -> str:
    """Canonical params: `{"thr": 0}` and `{"thr": 0.0}` are one config."""
    def norm(v: Any) -> Any:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return float(v)
        return v

    return json.dumps({k: norm(v) for k, v in (params or {}).items()}, sort_keys=True, default=str)


def is_oracle_summary(r: dict[str, Any]) -> bool:
    """Read the test truth. Summaries written before the `oracle` field: every no-probe run."""
    return bool(r.get("oracle", r.get("causality_disabled", False)))


def is_research_run(r: dict[str, Any]) -> bool:
    """An eval that competes: not an oracle run. A `--no-causality-check` run competes too."""
    return r.get("kind", "eval") == "eval" and not is_oracle_summary(r)


def consumes_budget(r: dict[str, Any]) -> bool:
    """Reference runs (built-in strategy at its defaults, no gate) are free baselines, not queries."""
    return not r.get("reference", False)


def count_trials(
    problem: str,
    zone: str,
    runs_dir: Path | None = None,
    including: tuple[str, dict[str, Any]] | None = None,
) -> int:
    """Distinct candidate configs (evals gated vs a baseline) on (problem, zone).

    `including=(strategy_sha256, params)` adds the current config unless it was already tried.
    """
    def key(sha: Any, params: Any) -> tuple[Any, str]:
        return (sha, _params_key(params))

    seen = {
        key(r.get("strategy_sha256"), r.get("params"))
        for r in list_summaries(runs_dir=runs_dir)
        if r.get("problem") == problem
        and r.get("zone") == zone
        and is_research_run(r)
        and r.get("gate") is not None
    }
    if including is not None:
        seen.add(key(*including))
    return len(seen)
