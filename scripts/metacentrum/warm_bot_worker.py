#!/usr/bin/env python3
"""Persistent warm worker for one live_market bot version on MetaCentrum.

Keeps Python, numpy/pandas/sklearn/pyarrow, archive history, and frozen historical
models (@lru_cache) warm in memory across replay requests. Reads one JSON request
per line on stdin and writes one JSON response per line on stdout.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import traceback
from typing import Any


def main() -> int:
    version = sys.argv[1]
    causal_cache_dir = Path(sys.argv[2])
    causal_cache_dir.mkdir(parents=True, exist_ok=True)

    # Pre-import heavy modules once at startup.
    from sf_harness.cli import main as harness_main
    from sf_harness.problems import live_market
    from sf_harness.store import load_artifact, load_summary
    from sf_harness.strategies.live_bots import STRATEGIES

    # Cache static 2023-2024 price archive across live.sqlite3 refreshes.
    orig_price_history = live_market._price_history
    _archive_cache: dict[str, Any] = {}

    def cached_price_history(path: Path):
        key = str(path.resolve())
        if key not in _archive_cache:
            _archive_cache[key] = orig_price_history(path)
        return _archive_cache[key]

    live_market._price_history = cached_price_history

    last_db_sig: tuple[int, int] | None = None
    real_stdout = sys.stdout
    # Signal readiness on stdout.
    real_stdout.write(json.dumps({"ready": True, "version": version}) + "\n")
    real_stdout.flush()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            job_id = req["job_id"]
            start_iso = req["start"]
            stop_iso = req["stop"]
            db_path = Path(req["db_path"])
            history_path = Path(req["history_path"])
            bot_runs = Path(req["bot_runs"])
            timeout_s = int(req.get("timeout", 180))

            st = db_path.stat()
            db_sig = (st.st_size, st.st_mtime_ns)
            if db_sig != last_db_sig:
                live_market.load_replay.cache_clear()
                last_db_sig = db_sig

            (bot_runs / "summary").mkdir(parents=True, exist_ok=True)
            cached_marker = causal_cache_dir / f"live_market_{version}.json"
            if cached_marker.is_file():
                shutil.copy2(cached_marker, bot_runs / "summary" / cached_marker.name)

            os.environ["SF_MARKET_DB"] = str(db_path)
            os.environ["SF_LIVE_REPLAY_HISTORY"] = str(history_path)
            os.environ["SF_LIVE_REPLAY_START"] = start_iso
            os.environ["SF_LIVE_REPLAY_STOP"] = stop_iso

            captured = io.StringIO()
            captured_err = io.StringIO()
            with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured_err):
                rc = harness_main([
                    "eval",
                    "--problem", "live_market",
                    "--strategy", f"sf_harness.strategies.live_bots:{version}",
                    "--zone", "dev",
                    "--runs-dir", str(bot_runs),
                    "--timeout", str(timeout_s),
                    "--json",
                    "--note", f"metacentrum-live-replay {job_id}",
                ])
            if rc != 0:
                err = (captured_err.getvalue() or captured.getvalue() or f"exit {rc}").strip()
                resp = {"ok": False, "version": version, "error": err}
            else:
                out_line = captured.getvalue().strip().splitlines()[-1]
                run_id = json.loads(out_line)["run_id"]
                summary_path = bot_runs / "summary" / f"{run_id}.json"
                summary = load_summary(run_id, runs_dir=bot_runs)
                if summary.get("causality_checked") is True:
                    shutil.copy2(summary_path, cached_marker)
                artifact = load_artifact(run_id, runs_dir=bot_runs)
                ledger_path = bot_runs / "ledger.jsonl"
                ledger_row = None
                if ledger_path.is_file():
                    lines = [ln for ln in ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                    if lines:
                        ledger_row = json.loads(lines[-1])
                hourly = artifact["hourly_results"]
                ui_result = {
                    "bot": version,
                    "run_id": run_id,
                    "days": summary["n_periods"],
                    "cached": False,
                    "total": summary["extra_metrics"]["total_PnL"],
                    "hours": [
                        {"delivery_utc": hour, "pnl_eur": pnl, "net_energy_mwh": energy}
                        for hour, pnl, energy in zip(
                            artifact["timestamps"], hourly["pnl_eur"], hourly["net_energy_mwh"], strict=True
                        )
                    ],
                }
                resp = {
                    "ok": True,
                    "version": version,
                    "ui_result": ui_result,
                    "run_bundle": {
                        "bot": version,
                        "summary": summary,
                        "artifact": artifact,
                        "ledger_row": ledger_row,
                    },
                }
        except Exception as exc:
            resp = {"ok": False, "version": version, "error": f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"}

        real_stdout.write(json.dumps(resp) + "\n")
        real_stdout.flush()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
