"""Run one batch of ordinary sf-harness eval commands in an isolated process."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from sf_harness.cli import main as harness
from sf_harness.store import load_artifact, load_summary
from sf_harness.strategies.live_bots import STRATEGIES


def write_status(path: Path, status: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(status, allow_nan=False), encoding="utf-8")
    temp.replace(path)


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
    status = {"job": job, "start": str(start), "end": end, "state": "running",
              "bots": versions, "results": [], "failures": {}}
    write_status(status_path, status)
    from sf_harness.problems import get_problem

    try:
        get_problem("live_market").load_split("dev")
    except (OSError, ValueError, SystemExit) as error:
        print(f"Live replay input unavailable: {error}", file=sys.stderr)
        status.update(state="failed", error="V období nejsou vypořádaná kola s uloženými vstupy nebo chybí archiv.")
        write_status(status_path, status)
        return
    for version in versions:
        captured = io.StringIO()
        try:
            with contextlib.redirect_stdout(captured):
                code = harness([
                    "eval", "--problem", "live_market", "--strategy", f"sf_harness.strategies.live_bots:{version}",
                    "--zone", "dev", "--runs-dir", str(runs), "--timeout", "90", "--causality-check", "--json",
                    "--note", f"dashboard-live-replay {job}",
                ])
            if code:
                raise RuntimeError(f"sf-harness exited with {code}")
            run_id = json.loads(captured.getvalue().splitlines()[-1])["run_id"]
            summary = load_summary(run_id, runs_dir=runs)
            artifact = load_artifact(run_id, runs_dir=runs)
            hourly = artifact["hourly_results"]
            status["results"].append({
                "bot": version, "run_id": run_id, "days": summary["n_periods"],
                "total": summary["extra_metrics"]["total_PnL"],
                "hours": [
                    {"delivery_utc": hour, "pnl_eur": pnl, "net_energy_mwh": energy}
                    for hour, pnl, energy in zip(artifact["timestamps"], hourly["pnl_eur"], hourly["net_energy_mwh"], strict=True)
                ],
            })
        except Exception as error:
            print(f"Live replay {version}: {error}", file=sys.stderr)
            status["failures"][version] = "Výpočet se nezdařil."
        write_status(status_path, status)
    status["state"] = "done" if status["results"] else "failed"
    write_status(status_path, status)


if __name__ == "__main__":
    main()
