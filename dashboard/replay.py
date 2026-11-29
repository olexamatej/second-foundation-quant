"""Serialize manual and daily offline replays and persist team settings."""

from __future__ import annotations

import base64
from datetime import date, timedelta
from functools import lru_cache
from io import BytesIO
import json
import os
import re
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from threading import Lock
from uuid import uuid4

from sf_harness.market_index import connect
from sf_harness.strategies.live_bots import STRATEGIES

RUNNERS = ("auto", "remote", "local")
RETRY_SECONDS = 3600
ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def _remote_bundle() -> str:
    # The worker's staged checkout can predate the dashboard's catalog.
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for directory in ("bot", "sf_harness", "kit/sf_hackathon_client"):
            for path in sorted((ROOT / directory).rglob("*.py")):
                archive.add(path, arcname=path.relative_to(ROOT).as_posix(), recursive=False)
    return base64.b64encode(output.getvalue()).decode("ascii")


def _auto_bots() -> list[str]:
    """Bots for the automatic daily replay: SF_REPLAY_AUTO_BOTS (comma list, oracle always added), else all."""
    wanted = {b.strip() for b in os.environ.get("SF_REPLAY_AUTO_BOTS", "").split(",") if b.strip()}
    return [v for v in STRATEGIES if not wanted or v in wanted or v == "oracle"]


def _eval_hub_url() -> str:
    """Hub for replay offload. SF_REPLAY_HUB_URL lets a public dashboard offload replays (bot names only)
    without SF_EVAL_HUB_URL, which would also open eval-jobs (arbitrary strategy paths) to the internet."""
    url = os.environ.get("SF_REPLAY_HUB_URL") or os.environ.get("SF_EVAL_HUB_URL", "")
    return url.strip().rstrip("/")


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


def _read_status(directory: Path, job: str) -> dict:
    try:
        return json.loads((directory / f"{job}.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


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
        # Preserve manual exclusions, but include policies absent from the previous catalog.
        known = settings.get("known_bots")
        if known is None:
            known = [v for v in STRATEGIES if re.fullmatch(r"v[0-9]+[a-z]*", v)]
        settings["selected"] = [v for v in STRATEGIES if v == "oracle" or v not in known or v in settings["selected"]]
        settings["known_bots"] = list(STRATEGIES)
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

    def _start_remote(self, end: str, days: int, settings: dict, job: str, versions: list[str] | None = None) -> bool:
        hub = _eval_hub_url()
        if not hub:
            return False
        health = _hub_json(f"{hub}/healthz", timeout=2.0)
        if not health or int(health.get("online_workers", 0)) <= 0:
            return False
        stop = date.fromisoformat(end) + timedelta(days=1)
        start = stop - timedelta(days=int(days))
        resp = _hub_json(
            f"{hub}/api/jobs",
            payload={
                "kind": "live_replay",
                "job_id": job,
                "start": start.isoformat(),
                "end": end,
                "days": int(days),
                "versions": list(versions or settings["selected"]),
                "bundle_tar_gz_b64": _remote_bundle(),
                "submitted_by": "dashboard",
                "timeout": 180,
            },
            timeout=5.0,
        )
        if not resp or resp.get("job_id") != job:
            return False
        self.remote_jobs.add(job)
        return True

    def _start(self, directory, history, database, end, days, settings, runner=None, *, automatic=None):
        directory.mkdir(parents=True, exist_ok=True)
        job = uuid4().hex
        target = runner if runner in RUNNERS else settings.get("runner", "auto")
        bots = _auto_bots() if automatic else list(settings["selected"])
        if target == "remote":
            if not self._start_remote(end, days, settings, job, bots):
                raise RuntimeError("Vzdálený MetaCentrum worker není dostupný nebo nepřijal úlohu.")
        elif target == "local" or not self._start_remote(end, days, settings, job, bots):
            if self._local_busy():
                return self.latest, False
            self.process = subprocess.Popen(
                [sys.executable, "-m", "dashboard.replay_worker", end, str(days), str(history), str(database),
                 str(directory), job, *bots],
                cwd=ROOT,
                env={**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
                stdin=subprocess.DEVNULL,
            )
        self.latest = settings["latest"] = job
        if automatic is not None:
            game, release = automatic
            settings["daily_game"] = game
            settings.setdefault("daily", {})[end] = {
                "release": release, "job": job, "retry_after": time.time() + RETRY_SECONDS,
            }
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
            if self._busy():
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
                rows = db.execute(
                    """SELECT DISTINCT r.delivery_day, r.id FROM releases r
                    JOIN games g USING (game_id)
                    JOIN briefs b ON b.game_id=r.game_id AND b.round_id=r.source_round_id
                       AND b.history_revision=r.history_revision
                    WHERE r.id IN (SELECT max(id) FROM releases WHERE game_id=? GROUP BY delivery_day)
                      AND r.history_revision=g.history_revision AND r.available AND r.complete AND r.voided_by IS NULL
                      AND 24 = (SELECT count(*) FROM hourly h WHERE h.release_id=r.id AND h.realised_available
                                AND h.day_ahead_price_eur_mwh IS NOT NULL AND h.realised_price_eur_mwh IS NOT NULL)
                    ORDER BY r.delivery_day DESC""",
                    (game,),
                ).fetchall()
            if settings.get("daily_game") != game:
                settings["daily"] = {}
            daily = settings.get("daily", {})
            for day, release in rows:
                record = daily.get(day)
                if record and record["release"] == release:
                    status = _read_status(directory, record["job"])
                    if (status.get("state") == "done"
                            and {result["bot"] for result in status.get("results", [])} >= set(_auto_bots())):
                        continue
                    if time.time() < record["retry_after"]:
                        continue
                # The VM has the authoritative market index and exactly this bot revision. A host without the
                # compute for ~40 bots per day sets SF_REPLAY_AUTO_RUNNER=remote to send them to MetaCentrum.
                auto_runner = os.environ.get("SF_REPLAY_AUTO_RUNNER", "local")
                self._start(directory, history, database, day, 1, settings,
                            runner=auto_runner if auto_runner in RUNNERS else "local",
                            automatic=(game, release))
                break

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
