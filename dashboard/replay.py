"""Serialize manual and daily offline replays and persist team settings."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from threading import Lock
from uuid import uuid4

from sf_harness.market_index import connect
from sf_harness.strategies.live_bots import STRATEGIES


class ReplayJobs:
    def __init__(self):
        self.lock = Lock()
        self.process = None
        self.latest = None

    def _settings(self, directory):
        settings = {"auto": True, "selected": list(STRATEGIES)}
        try:
            settings.update(json.loads((directory / "settings.json").read_text()))
        except FileNotFoundError:
            pass
        settings["selected"] = [v for v in STRATEGIES if v == "oracle" or v in settings["selected"]]
        return settings

    def _save(self, directory, settings):
        directory.mkdir(parents=True, exist_ok=True)
        temporary = directory / "settings.tmp"
        temporary.write_text(json.dumps(settings), encoding="utf-8")
        temporary.replace(directory / "settings.json")

    def settings(self, directory):
        with self.lock:
            return {**self._settings(directory), "bots": list(STRATEGIES)}

    def configure(self, directory, auto, selected):
        if type(auto) is not bool or not isinstance(selected, list):
            raise ValueError("Invalid replay settings")
        if any(not isinstance(bot, str) or bot not in STRATEGIES for bot in selected):
            raise ValueError("Unknown bot")
        with self.lock:
            settings = self._settings(directory)
            settings.update(auto=auto, selected=[v for v in STRATEGIES if v == "oracle" or v in selected])
            self._save(directory, settings)
            return {**settings, "bots": list(STRATEGIES)}

    def _busy(self):
        return self.process is not None and self.process.poll() is None

    def _start(self, directory, history, database, end, days, settings):
        directory.mkdir(parents=True, exist_ok=True)
        job = uuid4().hex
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
        return job

    def start(self, directory: Path, history: Path, database: Path, end: str, days: int):
        with self.lock:
            if self._busy():
                return self.latest, False
            settings = self._settings(directory)
            return self._start(directory, history, database, end, days, settings), True

    def status(self, directory: Path, job: str):
        with self.lock:
            if re.fullmatch(r"window_\d{4}-\d{2}-\d{2}_(?:[1-9]|[12]\d|30)", job, re.ASCII):
                try:
                    job = (directory / f"{job}.id").read_text(encoding="ascii")
                except FileNotFoundError:
                    return None
            if not re.fullmatch(r"[0-9a-f]{32}", job):
                return None
            running = job == self.latest and self._busy()
            try:
                status = json.loads((directory / f"{job}.json").read_text())
            except FileNotFoundError:
                if not running and job != self._settings(directory).get("latest"):
                    return None
                status = {"job": job, "state": "running", "results": [], "failures": {}, "bots": []}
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
