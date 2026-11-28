"""Immutable snapshot & clean-subprocess replay parity (`sf-harness freeze <run_id>`).

final/<run_id>/ holds a copy of the whole `sf_harness/` package (plus the strategy file when it lives
outside sf_harness/), and the replay imports ONLY from that copy. Any other module that the strategy
imports and that was not copied makes freeze fail loudly.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

import sf_harness
from sf_harness.core import get_object_source_path, harness_home
from sf_harness.store import load_summary
from sf_harness.strategies import get_strategy

# Runs inside final/<run_id>/: argv = snapshot, spec, problem, zone, params.json, allow_holdout (0/1)
_REPLAY_CODE = """\
import inspect, json, sys
from pathlib import Path
import numpy as np
import sf_harness
from sf_harness.problems import get_problem
from sf_harness.strategies import get_strategy

snap = Path(sys.argv[1]).resolve()
strat = get_strategy(sys.argv[2])
loaded = {"sf_harness": sf_harness.__file__, "strategy": inspect.getsourcefile(type(strat))}
for what, f in loaded.items():
    if f is None or not Path(f).resolve().is_relative_to(snap):
        sys.exit(f"replay imported {what} from {f}, outside the snapshot {snap}")
prob = get_problem(sys.argv[3])
split = prob.load_split(sys.argv[4])
params = json.loads(Path(sys.argv[5]).read_text())
y_pred = np.asarray(strat.fit_predict(split, params), dtype=float)
out = prob.score(split, y_pred)
refit = None
if hasattr(prob, "load_submission_split"):  # refit the same recipe on all labelled data
    split = prob.load_submission_split(allow_holdout=sys.argv[6] == "1")
    y_pred = np.asarray(strat.fit_predict(split, params), dtype=float)
    if y_pred.shape != (len(split.test_df),) or not np.isfinite(y_pred).all():
        sys.exit(f"submission refit: {y_pred.shape} predictions for {len(split.test_df)} test rows, "
                 f"{int((~np.isfinite(y_pred)).sum())} non-finite; run `stress` (unlabelled_test)")
    refit = {"train_rows": len(split.train_df), "test_rows": len(split.test_df), "with_holdout": sys.argv[6] == "1"}
sub = prob.write_submission(split, y_pred, snap / "submission") if hasattr(prob, "write_submission") else None
print(json.dumps({"data_fingerprint": out.data_fingerprint,
                  "period_scores": [float(x) for x in out.period_scores],
                  "submission": Path(sub).name if sub else None,
                  "submission_refit": refit}))
"""


def snapshot_sources(strategy_src: Path, module: str, dest: Path) -> Path:
    """Copy the `sf_harness/` package and (if outside it) the strategy file into dest; return the frozen strategy path."""
    pkg = Path(sf_harness.__file__).resolve().parent
    shutil.rmtree(dest / "sf_harness", ignore_errors=True)
    shutil.copytree(pkg, dest / "sf_harness", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if strategy_src.is_relative_to(pkg):
        return dest / "sf_harness" / strategy_src.relative_to(pkg)
    frozen = dest / Path(*module.split(".")).with_suffix(".py")
    frozen.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(strategy_src, frozen)
    return frozen


def freeze_run(
    run_id: str,
    *,
    runs_dir: Path | None = None,
    final_root: Path | None = None,
    allow_holdout: bool = False,
) -> Path:
    """Snapshot sf_harness/ + strategy + params into final/<run_id>/, replay from the snapshot in a clean
    subprocess, assert exact score parity, write the submission (if the problem defines
    `write_submission`) and FINAL.json.

    With `load_submission_split` the submission comes from a refit on every labelled row (holdout rows
    only with `allow_holdout`) predicting the organisers' test file; without it, from the run's own split.
    """
    summary = load_summary(run_id, runs_dir=runs_dir)
    actual_id = summary["run_id"]
    spec = summary.get("strategy_spec") or summary["strategy"]
    strat = get_strategy(spec)
    src_path = get_object_source_path(strat)
    if src_path is None or not src_path.exists():
        raise FileNotFoundError(f"Could not locate source file for strategy '{spec}'.")

    dest = ((final_root or (harness_home() / "final")) / actual_id).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    frozen_src = snapshot_sources(src_path, type(strat).__module__, dest)
    frozen_sha = hashlib.sha256(frozen_src.read_bytes()).hexdigest()[:12]

    params_path = dest / "params.json"
    params_path.write_text(json.dumps(summary["params"], indent=2) + "\n", encoding="utf-8")

    # cwd + PYTHONPATH = snapshot only; data/ and runs/ stay anchored to the live harness home.
    env = {**os.environ, "PYTHONPATH": str(dest), "SF_HARNESS_HOME": str(harness_home())}
    proc = subprocess.run(
        [sys.executable, "-c", _REPLAY_CODE, str(dest), spec, summary["problem"], summary["zone"], str(params_path),
         "1" if allow_holdout else "0"],
        cwd=dest,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Clean-subprocess replay from {dest} failed (hidden state or a non-copied module?):\n{proc.stderr}"
        )

    replayed: dict[str, Any] = json.loads(proc.stdout.strip().splitlines()[-1])
    rec_scores = np.asarray(summary["period_scores"], dtype=float)
    rep_scores = np.asarray(replayed["period_scores"], dtype=float)
    if rec_scores.shape != rep_scores.shape:
        raise RuntimeError(f"Freeze parity FAILED for {actual_id}: {rec_scores.shape} vs {rep_scores.shape} periods")
    max_diff = float(np.max(np.abs(rec_scores - rep_scores)))
    fp_match = replayed["data_fingerprint"] == summary["data_fingerprint"]

    if not fp_match or max_diff > 1e-6:
        raise RuntimeError(
            f"Freeze parity FAILED for {actual_id}: fp_match={fp_match}, max_diff={max_diff:.6g}"
        )

    final_payload = {
        "run_id": actual_id,
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "problem": summary["problem"],
        "zone": summary["zone"],
        "strategy": summary["strategy"],
        "strategy_class": type(strat).__qualname__,
        "frozen_source": frozen_src.relative_to(dest).as_posix(),
        "frozen_source_sha256": frozen_sha,
        "recorded_strategy_sha256": summary["strategy_sha256"],
        "git_sha": summary["git_sha"],
        "data_fingerprint": summary["data_fingerprint"],
        "mean_score": summary["mean_score"],
        "cvar_10": summary["cvar_10"],
        "params": summary["params"],
        "parity_ok": True,
        "replay_max_diff": max_diff,
        "submission": replayed["submission"],
        "submission_refit": replayed["submission_refit"],
    }
    final_path = dest / "FINAL.json"
    final_path.write_text(json.dumps(final_payload, indent=2) + "\n", encoding="utf-8")
    return final_path
