"""Single offline replay batch at a time for the dashboard."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from threading import Lock
from uuid import uuid4


class ReplayJobs:
    def __init__(self):
        self.lock = Lock()
        self.process = None
        self.latest = None
        self.window = None

    def start(self, directory: Path, history: Path, database: Path, end: str, days: int):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return self.latest, False
            directory.mkdir(parents=True, exist_ok=True)
            job = uuid4().hex
            self.process = subprocess.Popen(
                [sys.executable, "-m", "dashboard.replay_worker", end, str(days), str(history), str(database),
                 str(directory), job],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                stdin=subprocess.DEVNULL,
            )
            self.latest = job
            self.window = {"end": end, "days": days}
            return job, True

    def status(self, directory: Path, job: str):
        if not re.fullmatch(r"[0-9a-f]{32}", job):
            return None
        with self.lock:
            running = job == self.latest and self.process is not None and self.process.poll() is None
            try:
                status = json.loads((directory / f"{job}.json").read_text())
            except FileNotFoundError:
                if job != self.latest:
                    return None
                status = {"job": job, "state": "running", "results": [], "failures": {}, "bots": [],
                          "end": self.window["end"]}
            if not running and status["state"] == "running":
                status.update(state="failed", error="Výpočet byl přerušen. Spusťte jej znovu.")
            return status
