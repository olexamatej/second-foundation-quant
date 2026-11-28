"""Serialize manual and daily offline replays and persist team settings."""

from __future__ import annotations

from datetime import date, timedelta
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import Lock
from uuid import uuid4

from sf_harness.market_index import connect
from sf_harness.strategies.live_bots import STRATEGIES

RUNNERS = ("auto", "remote", "local")


def _eval_hub_url() -> str:
    return os.environ.get("SF_EVAL_HUB_URL", "").strip().rstrip("/")


def _hub_json(url: str, *, payload: dict | None = None, timeout: float = 3.0) -> dict | None:
    try:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None


def _remote_status() -> dict:
    hub = _eval_hub_url()
    if not hub:
        return {"remote_configured": False, "remote_online": False, "remote_cpus": 0, "remote_workers": []}
    health = _hub_json(f"{hub}/healthz", timeout=2.0)
    workers_resp = _hub_json(f"{hub}/api/workers", timeout=2.0) if health else None
    workers = [
        {
            "worker_id": w.get("worker_id"),
            "hostname": w.get("hostname"),
            "ncpus": w.get("ncpus", 0),
            "active_jobs": w.get("active_jobs", 0),
            "max_parallel": w.get("max_parallel", 0),
            "online": bool(w.get("online")),
        }
        for w in ((workers_resp or {}).get("workers") or [])
        if w.get("online")
    ]
    return {
        "remote_configured": True,
        "remote_online": bool(health and int(health.get("online_workers", 0)) > 0),
        "remote_cpus": int((health or {}).get("total_online_cpus", 0)),
        "remote_workers": workers,
    }


def _compute_cache_key(history: Path, database: Path, start: date, stop: date) -> str | None:
    try:
        from dashboard.replay_cache import replay_key
        from sf_harness.core import DatasetSplit
        from sf_harness.problems.live_market import GATE_FEATURES, SETTLEMENT, load_replay

        train, test, snapshot = load_replay(database, history, start, stop)
        split = DatasetSplit("dev", train, test, SETTLEMENT, time_col="delivery_utc", feature_cols=list(GATE_FEATURES))
        return replay_key(split, snapshot, history)
    except Exception:
        return None


class ReplayJobs:
    def __init__(self):
        self.lock = Lock()
        self.process = None
        self.remote_jobs: set[str] = set()
        self.latest = None

    def _settings(self, directory):
        settings = {"auto": True, "selected": list(STRATEGIES), "runner": "auto"}
        try:
            settings.update(json.loads((directory / "settings.json").read_text()))
        except FileNotFoundError:
            pass
        settings["selected"] = [v for v in STRATEGIES if v == "oracle" or v in settings["selected"]]
        if settings.get("runner") not in RUNNERS:
            settings["runner"] = "auto"
        return settings

    def _save(self, directory, settings):
        directory.mkdir(parents=True, exist_ok=True)
        temporary = directory / "settings.tmp"
        temporary.write_text(json.dumps(settings), encoding="utf-8")
        temporary.replace(directory / "settings.json")

    def settings(self, directory):
        with self.lock:
            base = {**self._settings(directory), "bots": list(STRATEGIES), "runners": list(RUNNERS)}
        return {**base, **_remote_status()}

    def configure(self, directory, auto, selected, runner=None):
        if type(auto) is not bool or not isinstance(selected, list):
            raise ValueError("Invalid replay settings")
        if any(not isinstance(bot, str) or bot not in STRATEGIES for bot in selected):
            raise ValueError("Unknown bot")
        if runner is not None and runner not in RUNNERS:
            raise ValueError("Unknown runner")
        with self.lock:
            settings = self._settings(directory)
            updates = {"auto": auto, "selected": [v for v in STRATEGIES if v == "oracle" or v in selected]}
            if runner is not None:
                updates["runner"] = runner
            settings.update(updates)
            self._save(directory, settings)
            base = {**settings, "bots": list(STRATEGIES), "runners": list(RUNNERS)}
        return {**base, **_remote_status()}

    def _remote_active(self, job: str) -> bool:
        hub = _eval_hub_url()
        if not hub or not job:
            return False
        data = _hub_json(f"{hub}/api/jobs/{job}", timeout=2.0)
        return bool(data and data.get("status") in ("queued", "running"))

    def _local_busy(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def _prune_remote_jobs(self) -> None:
        done = {jid for jid in self.remote_jobs if not self._remote_active(jid)}
        self.remote_jobs.difference_update(done)

    def _busy(self):
        if self._local_busy():
            return True
        self._prune_remote_jobs()
        return bool(self.remote_jobs)

    def _start_remote(self, directory: Path, history: Path, database: Path, end: str, days: int, settings: dict, job: str) -> bool:
        hub = _eval_hub_url()
        if not hub:
            return False
        health = _hub_json(f"{hub}/healthz", timeout=2.0)
        if not health or int(health.get("online_workers", 0)) <= 0:
            return False
        stop = date.fromisoformat(end) + timedelta(days=1)
        start = stop - timedelta(days=int(days))
        cache_key = _compute_cache_key(history, database, start, stop)
        resp = _hub_json(
            f"{hub}/api/jobs",
            payload={
                "kind": "live_replay",
                "job_id": job,
                "start": start.isoformat(),
                "end": end,
                "days": int(days),
                "versions": list(settings["selected"]),
                "cache_key": cache_key,
                "submitted_by": "dashboard",
                "timeout": 180,
            },
            timeout=5.0,
        )
        if not resp or resp.get("job_id") != job:
            return False
        self.remote_jobs.add(job)
        return True

    def _start(self, directory, history, database, end, days, settings, runner=None):
        directory.mkdir(parents=True, exist_ok=True)
        job = uuid4().hex
        target = runner if runner in RUNNERS else settings.get("runner", "auto")
        if target == "remote":
            if not self._start_remote(directory, history, database, end, days, settings, job):
                raise RuntimeError("Vzdálený MetaCentrum worker není online.")
        elif target == "local" or not self._start_remote(directory, history, database, end, days, settings, job):
            if self._local_busy():
                return self.latest, False
            self.process = subprocess.Popen(
                [sys.executable, "-m", "dashboard.replay_worker", end, str(days), str(history), str(database),
                 str(directory), job, *settings["selected"]],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                stdin=subprocess.DEVNULL,
            )
        self.latest = settings["latest"] = job
        self._save(directory, settings)
        pointer = directory / f"window_{end}_{days}.id"
        stage = pointer.with_suffix(".tmp")
        stage.write_text(job, encoding="ascii")
        stage.replace(pointer)
        return job, True

    def start(self, directory: Path, history: Path, database: Path, end: str, days: int, runner: str | None = None):
        if runner is not None and runner not in RUNNERS:
            raise ValueError("Unknown runner")
        with self.lock:
            settings = self._settings(directory)
            target = runner if runner in RUNNERS else settings.get("runner", "auto")
            if target == "local" and self._local_busy():
                return self.latest, False
            return self._start(directory, history, database, end, days, settings, runner=runner)

    def status(self, directory: Path, job: str):
        with self.lock:
            if re.fullmatch(r"window_\d{4}-\d{2}-\d{2}_(?:[1-9]|[12]\d|30)", job, re.ASCII):
                try:
                    job = (directory / f"{job}.id").read_text(encoding="ascii")
                except FileNotFoundError:
                    return None
            if not re.fullmatch(r"[0-9a-f]{32}", job):
                return None
            running = (job == self.latest and self._local_busy()) or (job in self.remote_jobs and self._remote_active(job))
            try:
                status = json.loads((directory / f"{job}.json").read_text())
            except FileNotFoundError:
                if not running and job != self._settings(directory).get("latest"):
                    return None
                status = {"job": job, "state": "running", "results": [], "failures": {}, "bots": []}
            if not running and status.get("remote") and status.get("state") == "running":
                running = self._remote_active(job)
            if not running and status["state"] == "running":
                status.update(state="failed", error="Výpočet byl přerušen. Spusťte jej znovu.")
            return status

    def tick(self, directory, history, database):
        with self.lock:
            settings = self._settings(directory)
            if self._busy() or not settings["auto"] or not database.is_file():
                return
            with connect(database) as db:
                active = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
                if active is None:
                    return
                game = active[0]
                previous = settings.get("last_day") if settings.get("last_game") == game else None
                order = "ASC" if previous else "DESC"
                row = db.execute(
                    f"""SELECT r.delivery_day FROM releases r
                    JOIN games g USING (game_id)
                    JOIN briefs b ON b.game_id=r.game_id AND b.round_id=r.source_round_id
                       AND b.history_revision=r.history_revision
                    WHERE r.id IN (SELECT max(id) FROM releases WHERE game_id=? GROUP BY delivery_day)
                      AND r.history_revision=g.history_revision AND r.available AND r.complete AND r.voided_by IS NULL
                      AND r.delivery_day > ?
                      AND 24 = (SELECT count(*) FROM hourly h WHERE h.release_id=r.id AND h.realised_available
                                AND h.day_ahead_price_eur_mwh IS NOT NULL AND h.realised_price_eur_mwh IS NOT NULL)
                    ORDER BY r.delivery_day {order} LIMIT 1""",
                    (game, previous or ""),
                ).fetchone()
            if row is not None:
                settings.update(last_game=game, last_day=row[0])
                self._start(directory, history, database, row[0], 1, settings)

    def schedule(self, directory, histories, database):
        from dashboard.market import find_history

        while True:
            try:
                history = find_history(histories)
                if history is not None:
                    self.tick(directory, history, database)
            except Exception as error:
                print(f"Live replay scheduler: {error}", file=sys.stderr)
            time.sleep(20)
