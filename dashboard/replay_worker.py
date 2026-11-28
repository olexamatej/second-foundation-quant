"""Run one batch of ordinary sf-harness eval commands in an isolated process."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from dashboard.live_pair import paired_result, settled_bot_results
from dashboard.replay_cache import cache_entry, cached_run, replay_key
from sf_harness.cli import main as harness
from sf_harness.problems import get_problem
from sf_harness.store import load_artifact, load_summary
from sf_harness.strategies.live_bots import STRATEGIES


def write_status(path: Path, status: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(status, allow_nan=False), encoding="utf-8")
    temp.replace(path)


def result_for_run(runs: Path, version: str, run_id: str, *, cached: bool) -> dict:
    summary = load_summary(run_id, runs_dir=runs)
    artifact = load_artifact(run_id, runs_dir=runs)
    expected = STRATEGIES[version].name
    if any(
        row["run_id"] != run_id or row["strategy"] != expected
        or row["problem"] != "live_market" or row["zone"] != "dev"
        for row in (summary, artifact)
    ):
        raise ValueError("Replay run does not match the requested bot")
    hourly = artifact["hourly_results"]
    return {
        "bot": version, "run_id": run_id, "days": summary["n_periods"], "cached": cached,
        "total": summary["extra_metrics"]["total_PnL"],
        "hours": [
            {"delivery_utc": hour, "pnl_eur": pnl, "net_energy_mwh": energy}
            for hour, pnl, energy in zip(artifact["timestamps"], hourly["pnl_eur"], hourly["net_energy_mwh"], strict=True)
        ],
    }


def evaluate(runs: Path, version: str, job: str, entry: Path) -> dict:
    run_id = cached_run(entry)
    if run_id:
        try:
            return result_for_run(runs, version, run_id, cached=True)
        except (OSError, ValueError, KeyError, TypeError):
            pass  # A removed or damaged run can be regenerated on demand.

    captured = io.StringIO()
    with contextlib.redirect_stdout(captured):
        code = harness([
            "eval", "--problem", "live_market", "--strategy", f"sf_harness.strategies.live_bots:{version}",
            "--zone", "dev", "--runs-dir", str(runs), "--timeout", "90", "--causality-check", "--json",
            "--note", f"dashboard-live-replay {job}",
        ])
    if code:
        raise RuntimeError(f"sf-harness exited with {code}")
    run_id = json.loads(captured.getvalue().splitlines()[-1])["run_id"]
    result = result_for_run(runs, version, run_id, cached=False)
    try:
        entry.parent.mkdir(parents=True, exist_ok=True)
        write_status(entry, {"run_id": run_id})
    except OSError as error:
        print(f"Could not cache live replay {version}: {error}", file=sys.stderr)
    return result


def main():
    end, count, history, database, results_dir, job, *versions = sys.argv[1:]
    if not versions or any(v not in STRATEGIES for v in versions):
        raise ValueError("Unknown bot version")
    stop = date.fromisoformat(end) + timedelta(days=1)
    start = stop - timedelta(days=int(count))
    runs = Path(results_dir)
    status_path = runs / f"{job}.json"
    os.environ.update(
        SF_MARKET_DB=database, SF_LIVE_REPLAY_HISTORY=history,
        SF_LIVE_REPLAY_START=start.isoformat(), SF_LIVE_REPLAY_STOP=stop.isoformat(),
    )
    status = {"job": job, "start": str(start), "end": end, "requested_days": int(count), "state": "running",
              "bots": versions, "results": [], "failures": {}}
    write_status(status_path, status)
    try:
        problem = get_problem("live_market")
        split = problem.load_split("dev")
        status["scored_days"] = [t.date().isoformat() for t in split.test_df["delivery_utc"].iloc[::24]]
        key = replay_key(split, problem.snapshot, Path(history))
    except (OSError, ValueError, SystemExit) as error:
        print(f"Live replay input unavailable: {error}", file=sys.stderr)
        status.update(state="failed", error="V období nejsou vypořádaná kola s uloženými vstupy nebo chybí archiv.")
        write_status(status_path, status)
        return
    try:
        actual = settled_bot_results(Path(database), runs.parent, status["scored_days"], problem.snapshot)
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Current live results unavailable for pairing: {error}", file=sys.stderr)
        actual = {}
    for version in versions:
        try:
            result = evaluate(runs, version, job, cache_entry(runs, key, version))
            result["paired_live"] = paired_result(result, actual)
            status["results"].append(result)
        except Exception as error:
            print(f"Live replay {version}: {error}", file=sys.stderr)
            status["failures"][version] = "Výpočet se nezdařil."
        write_status(status_path, status)
    status["state"] = "done" if status["results"] else "failed"
    write_status(status_path, status)


if __name__ == "__main__":
    main()
