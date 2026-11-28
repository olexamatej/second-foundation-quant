"""Immutable snapshot & clean-subprocess replay parity (`sf-harness freeze <run_id>`)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from src.core import get_object_source_path, harness_home
from src.store import load_summary
from src.strategies import get_strategy


def freeze_run(
    run_id: str,
    *,
    runs_dir: Path | None = None,
    final_root: Path | None = None,
) -> Path:
    """Snapshot strategy source + params into final/<run_id>/, replay in a clean subprocess,
    assert exact score parity, and write FINAL.json.
    """
    summary = load_summary(run_id, runs_dir=runs_dir)
    actual_id = summary["run_id"]
    spec = summary.get("strategy_spec") or summary["strategy"]
    strat = get_strategy(spec)
    src_path = get_object_source_path(strat)
    if src_path is None or not src_path.exists():
        raise FileNotFoundError(f"Could not locate source file for strategy '{spec}'.")

    dest = (final_root or (harness_home() / "final")) / actual_id
    dest.mkdir(parents=True, exist_ok=True)

    frozen_src = dest / src_path.name
    shutil.copy2(src_path, frozen_src)
    frozen_sha = hashlib.sha256(frozen_src.read_bytes()).hexdigest()[:12]

    params_path = dest / "params.json"
    params_path.write_text(json.dumps(summary["params"], indent=2) + "\n", encoding="utf-8")

    # Replay in a clean subprocess loading the frozen source file directly
    cls_name = type(strat).__qualname__
    replay_code = (
        "import importlib.util, json, sys, numpy as np\n"
        "from src.problems import get_problem\n"
        "spec = importlib.util.spec_from_file_location('frozen_strat', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)\n"
        "strat = getattr(mod, sys.argv[2])()\n"
        "prob = get_problem(sys.argv[3])\n"
        "split = prob.load_split(sys.argv[4])\n"
        "params = json.loads(open(sys.argv[5]).read())\n"
        "y_pred = strat.fit_predict(split, params)\n"
        "out = prob.score(split, np.asarray(y_pred, dtype=float))\n"
        "print(json.dumps({'data_fingerprint': out.data_fingerprint, "
        "'period_scores': [float(x) for x in out.period_scores]}))\n"
    )
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            replay_code,
            str(frozen_src),
            cls_name,
            summary["problem"],
            summary["zone"],
            str(params_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Clean-subprocess replay failed:\n{proc.stderr}")

    replayed: dict[str, Any] = json.loads(proc.stdout.strip().splitlines()[-1])
    rec_scores = np.asarray(summary["period_scores"], dtype=float)
    rep_scores = np.asarray(replayed["period_scores"], dtype=float)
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
        "strategy_class": cls_name,
        "frozen_source": frozen_src.name,
        "frozen_source_sha256": frozen_sha,
        "recorded_strategy_sha256": summary["strategy_sha256"],
        "git_sha": summary["git_sha"],
        "data_fingerprint": summary["data_fingerprint"],
        "mean_score": summary["mean_score"],
        "cvar_10": summary["cvar_10"],
        "params": summary["params"],
        "parity_ok": True,
        "replay_max_diff": max_diff,
    }
    final_path = dest / "FINAL.json"
    final_path.write_text(json.dumps(final_payload, indent=2) + "\n", encoding="utf-8")
    return final_path
