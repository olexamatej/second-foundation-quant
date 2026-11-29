"""VM-side Eval Hub: VPN team API (:8768) + Bearer-authenticated MetaCentrum worker API (:8769).

Pure Python stdlib so the container stays tiny and dependency-free.
Security boundary:
  - Team API (:8768) is bound to loopback and proxied by Caddy ONLY on WireGuard (10.77.42.1/eval-hub/*).
  - Worker API (:8769) is exposed through cloudflared and requires `Authorization: Bearer <EVAL_WORKER_TOKEN>`
    on every route except `GET /healthz`.
  - Only `--zone dev` jobs are accepted so remote workers can never consume select/holdout budgets.
"""

from __future__ import annotations

import argparse
import base64
import hmac
import json
import os
import re
import signal
import sqlite3
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{8,128}$")
CACHE_KEY_RE = re.compile(r"^[0-9a-f]{64}$")
BOT_NAME_RE = re.compile(r"(?:active|v[0-9]+[a-z]*(?:_[a-z0-9]+)*|oracle)", re.ASCII)
WORKER_ID_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,96}$")

MAX_TEAM_BODY = 12 * 1024 * 1024      # 12 MiB (job spec + optional code overlay tarball)
MAX_WORKER_BODY = 64 * 1024 * 1024    # 64 MiB (summaries + artifacts + logs)
DEFAULT_LEASE_S = 900
WORKER_ONLINE_TTL_S = 120


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write_json(path: Path, payload: Any, *, indent: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        text = json.dumps(payload, indent=indent, allow_nan=False) + ("\n" if indent is not None else "")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp_path, 0o644)
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def validate_run_id(run_id: Any) -> str:
    if not isinstance(run_id, str) or not RUN_ID_RE.fullmatch(run_id) or ".." in run_id:
        raise ValueError(f"Invalid run_id: {run_id!r}")
    return run_id


class EvalHubStore:
    def __init__(self, state_dir: Path, runs_dir: Path, market_db: Path) -> None:
        self.state_dir = state_dir.resolve()
        self.runs_dir = runs_dir.resolve()
        self.market_db = market_db.resolve()
        self.bundles_dir = self.state_dir / "bundles"
        self.tmp_dir = self.state_dir / "tmp"
        self.db_path = self.state_dir / "queue.sqlite3"
        for d in (self.state_dir, self.bundles_dir, self.tmp_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._ledger_lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    def _init_db(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    submitted_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    claimed_by TEXT,
                    lease_expires_at REAL,
                    has_bundle INTEGER NOT NULL DEFAULT 0,
                    spec_json TEXT NOT NULL,
                    result_json TEXT,
                    stdout TEXT NOT NULL DEFAULT '',
                    stderr TEXT NOT NULL DEFAULT '',
                    error TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status, created_at);

                CREATE TABLE IF NOT EXISTS workers (
                    worker_id TEXT PRIMARY KEY,
                    hostname TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    ncpus INTEGER NOT NULL,
                    max_parallel INTEGER NOT NULL,
                    active_jobs INTEGER NOT NULL,
                    pbs_job_id TEXT NOT NULL DEFAULT '',
                    last_seen_epoch REAL NOT NULL,
                    last_seen_utc TEXT NOT NULL,
                    meta_json TEXT NOT NULL DEFAULT '{}'
                );
                """
            )

    def _reap_expired_leases(self, db: sqlite3.Connection) -> None:
        now = time.time()
        rows = db.execute(
            "SELECT job_id, kind, spec_json FROM jobs WHERE status='running' AND lease_expires_at IS NOT NULL AND lease_expires_at < ?",
            (now,),
        ).fetchall()
        if not rows:
            return
        ts = utc_now()
        for row in rows:
            db.execute(
                "UPDATE jobs SET status='failed', updated_at=?, finished_at=?, error=? WHERE job_id=?",
                (ts, ts, "Worker lease expired before completion (compute node stopped or disconnected).", row["job_id"]),
            )
            if row["kind"] == "live_replay":
                self._mark_replay_failed(row["job_id"], json.loads(row["spec_json"]), "Výpočet na workeru vypršel.")

    def _mark_replay_failed(self, job_id: str, spec: dict[str, Any], message: str) -> None:
        replay_dir = self.runs_dir / "live" / "dashboard-replays"
        status_path = replay_dir / f"{job_id}.json"
        if status_path.exists():
            try:
                existing = json.loads(status_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                existing = {}
        else:
            existing = {
                "job": job_id,
                "start": spec.get("start", ""),
                "end": spec.get("end", ""),
                "bots": spec.get("versions", []),
                "results": [],
                "failures": {},
            }
        existing["state"] = "failed"
        existing["error"] = message
        try:
            atomic_write_json(status_path, existing)
        except OSError:
            pass

    def _job_row_to_dict(self, row: sqlite3.Row, *, include_logs: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {
            "job_id": row["job_id"],
            "kind": row["kind"],
            "status": row["status"],
            "submitted_by": row["submitted_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "claimed_by": row["claimed_by"],
            "has_bundle": bool(row["has_bundle"]),
            "spec": json.loads(row["spec_json"]),
            "result": json.loads(row["result_json"]) if row["result_json"] else None,
            "error": row["error"],
        }
        if include_logs:
            out["stdout"] = row["stdout"]
            out["stderr"] = row["stderr"]
        return out

    def submit_job(self, body: dict[str, Any]) -> dict[str, Any]:
        kind = body.get("kind", "eval")
        if kind not in ("eval", "live_replay"):
            raise ValueError("kind must be 'eval' or 'live_replay'")
        submitted_by = str(body.get("submitted_by") or "teammate").strip()[:64] or "teammate"
        raw_job_id = body.get("job_id")
        if raw_job_id is not None:
            if not isinstance(raw_job_id, str) or not JOB_ID_RE.fullmatch(raw_job_id):
                raise ValueError("job_id must be a 32-char lowercase hex string")
            job_id = raw_job_id
        else:
            job_id = uuid4().hex

        if kind == "eval":
            problem = str(body.get("problem") or "").strip()
            strategy = str(body.get("strategy") or "").strip()
            zone = str(body.get("zone") or "dev").strip()
            if not problem or not strategy:
                raise ValueError("eval requires non-empty 'problem' and 'strategy'")
            if zone != "dev":
                raise ValueError("Remote eval queue accepts zone='dev' only (select/holdout stay local).")
            params = body.get("params") or {}
            if not isinstance(params, dict):
                raise ValueError("params must be a JSON object")
            timeout_s = int(body.get("timeout", 600))
            if not 10 <= timeout_s <= 3600:
                raise ValueError("timeout must be between 10 and 3600 seconds")
            dataset = body.get("dataset")
            if dataset is not None:
                dataset = str(dataset).strip()
                if dataset not in ("historical", "full"):
                    raise ValueError("dataset must be 'historical' or 'full'")
            env_overrides: dict[str, str] = {}
            raw_env = body.get("env")
            if raw_env is not None:
                if not isinstance(raw_env, dict):
                    raise ValueError("env must be a JSON object of SF_* string overrides")
                for key, val in raw_env.items():
                    if not isinstance(key, str) or not re.fullmatch(r"SF_[A-Z0-9_]{1,64}", key):
                        raise ValueError(f"Invalid env key: {key!r}")
                    env_overrides[key] = str(val)[:256]
            spec: dict[str, Any] = {
                "problem": problem,
                "strategy": strategy,
                "zone": "dev",
                "dataset": dataset or ("full" if problem in ("market_full", "live_market") else "historical"),
                "params": params,
                "baseline": body.get("baseline"),
                "note": str(body.get("note") or "")[:300],
                "timeout": timeout_s,
                "causality_check": body.get("causality_check"),
                "git_ref": str(body.get("git_ref") or "").strip()[:120] or None,
                "env": env_overrides,
            }
        else:
            end = str(body.get("end") or "").strip()
            days = int(body.get("days", 1))
            versions = body.get("versions")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
                raise ValueError("live_replay requires end='YYYY-MM-DD'")
            if not 1 <= days <= 30:
                raise ValueError("live_replay days must be 1..30")
            if not isinstance(versions, list) or not versions or any(
                not isinstance(v, str) or not BOT_NAME_RE.fullmatch(v) for v in versions
            ):
                raise ValueError("live_replay requires a non-empty list of valid bot versions")
            cache_key = body.get("cache_key")
            if cache_key is not None and (not isinstance(cache_key, str) or not CACHE_KEY_RE.fullmatch(cache_key)):
                raise ValueError("Invalid cache_key")
            start = str(body.get("start") or "")
            spec = {
                "start": start,
                "end": end,
                "days": days,
                "versions": versions,
                "cache_key": cache_key,
                "update_latest": bool(body.get("update_latest", False)),
                "timeout": int(body.get("timeout", 180)),
                "git_ref": str(body.get("git_ref") or "").strip()[:120] or None,
            }

        bundle_b64 = body.get("bundle_tar_gz_b64")
        has_bundle = 0
        if bundle_b64:
            if not isinstance(bundle_b64, str):
                raise ValueError("bundle_tar_gz_b64 must be a base64 string")
            raw = base64.b64decode(bundle_b64, validate=True)
            if len(raw) > 10 * 1024 * 1024:
                raise ValueError("Code bundle exceeds 10 MiB limit")
            bundle_path = self.bundles_dir / f"{job_id}.tar.gz"
            bundle_path.write_bytes(raw)
            has_bundle = 1

        ts = utc_now()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                db.execute(
                    """
                    INSERT INTO jobs (job_id, kind, status, submitted_by, created_at, updated_at, has_bundle, spec_json)
                    VALUES (?, ?, 'queued', ?, ?, ?, ?, ?)
                    """,
                    (job_id, kind, submitted_by, ts, ts, has_bundle, json.dumps(spec)),
                )
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                if has_bundle:
                    (self.bundles_dir / f"{job_id}.tar.gz").unlink(missing_ok=True)
                raise
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()

        if kind == "live_replay":
            replay_dir = self.runs_dir / "live" / "dashboard-replays"
            atomic_write_json(
                replay_dir / f"{job_id}.json",
                {
                    "job": job_id,
                    "start": spec.get("start", ""),
                    "end": spec["end"],
                    "state": "running",
                    "bots": spec["versions"],
                    "results": [],
                    "failures": {},
                    "remote": True,
                },
            )
            if spec.get("update_latest"):
                self._update_replay_latest(replay_dir, job_id)

        return self._job_row_to_dict(row)

    def _update_replay_latest(self, replay_dir: Path, job_id: str) -> None:
        settings_path = replay_dir / "settings.json"
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            settings = {"auto": True, "selected": []}
        settings["latest"] = job_id
        atomic_write_json(settings_path, settings)

    def list_jobs(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self._lock, self._connect() as db:
            self._reap_expired_leases(db)
            if status:
                rows = db.execute(
                    "SELECT * FROM jobs WHERE status=? ORDER BY created_at DESC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._job_row_to_dict(r) for r in rows]

    def get_job(self, job_id: str, *, include_logs: bool = True) -> dict[str, Any] | None:
        if not JOB_ID_RE.fullmatch(job_id):
            return None
        with self._lock, self._connect() as db:
            self._reap_expired_leases(db)
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._job_row_to_dict(row, include_logs=include_logs) if row else None

    def cancel_job(self, job_id: str) -> dict[str, Any] | None:
        if not JOB_ID_RE.fullmatch(job_id):
            return None
        ts = utc_now()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                db.execute("ROLLBACK")
                return None
            if row["status"] == "queued":
                db.execute(
                    "UPDATE jobs SET status='cancelled', updated_at=?, finished_at=? WHERE job_id=?",
                    (ts, ts, job_id),
                )
            db.execute("COMMIT")
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return self._job_row_to_dict(row)

    def record_heartbeat(self, body: dict[str, Any]) -> dict[str, Any]:
        worker_id = str(body.get("worker_id") or "").strip()
        if not WORKER_ID_RE.fullmatch(worker_id):
            raise ValueError("Invalid worker_id")
        hostname = str(body.get("hostname") or worker_id)[:128]
        mode = str(body.get("mode") or "interactive")[:32]
        ncpus = max(0, int(body.get("ncpus", 0)))
        max_parallel = max(0, int(body.get("max_parallel", 0)))
        active_jobs = max(0, int(body.get("active_jobs", 0)))
        pbs_job_id = str(body.get("pbs_job_id") or "")[:128]
        meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        now_epoch = time.time()
        now_utc = utc_now()
        running_job_ids = body.get("running_job_ids") or []

        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """
                INSERT INTO workers (worker_id, hostname, mode, ncpus, max_parallel, active_jobs, pbs_job_id, last_seen_epoch, last_seen_utc, meta_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(worker_id) DO UPDATE SET
                    hostname=excluded.hostname,
                    mode=excluded.mode,
                    ncpus=excluded.ncpus,
                    max_parallel=excluded.max_parallel,
                    active_jobs=excluded.active_jobs,
                    pbs_job_id=excluded.pbs_job_id,
                    last_seen_epoch=excluded.last_seen_epoch,
                    last_seen_utc=excluded.last_seen_utc,
                    meta_json=excluded.meta_json
                """,
                (worker_id, hostname, mode, ncpus, max_parallel, active_jobs, pbs_job_id, now_epoch, now_utc, json.dumps(meta)),
            )
            # Extend leases for any jobs the worker reports as still running.
            for jid in running_job_ids:
                if isinstance(jid, str) and JOB_ID_RE.fullmatch(jid):
                    db.execute(
                        "UPDATE jobs SET lease_expires_at=?, updated_at=? WHERE job_id=? AND status='running'",
                        (now_epoch + DEFAULT_LEASE_S, now_utc, jid),
                    )
            self._reap_expired_leases(db)
            queued = db.execute("SELECT count(*) FROM jobs WHERE status='queued'").fetchone()[0]
            db.execute("COMMIT")
        return {"ok": True, "queued": queued, "server_utc": now_utc}

    def list_workers(self) -> list[dict[str, Any]]:
        now = time.time()
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT * FROM workers ORDER BY last_seen_epoch DESC").fetchall()
        out = []
        for r in rows:
            age = max(0.0, now - r["last_seen_epoch"])
            online = age <= WORKER_ONLINE_TTL_S and r["ncpus"] > 0
            out.append(
                {
                    "worker_id": r["worker_id"],
                    "hostname": r["hostname"],
                    "mode": r["mode"],
                    "ncpus": r["ncpus"],
                    "max_parallel": r["max_parallel"],
                    "active_jobs": r["active_jobs"],
                    "pbs_job_id": r["pbs_job_id"],
                    "last_seen_utc": r["last_seen_utc"],
                    "age_seconds": round(age, 1),
                    "online": online,
                    "meta": json.loads(r["meta_json"]),
                }
            )
        return out

    def claim_jobs(self, worker_id: str, max_jobs: int = 1) -> list[dict[str, Any]]:
        if not WORKER_ID_RE.fullmatch(worker_id):
            raise ValueError("Invalid worker_id")
        max_jobs = max(1, min(int(max_jobs), 32))
        now = time.time()
        ts = utc_now()
        claimed: list[dict[str, Any]] = []
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._reap_expired_leases(db)
            rows = db.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at ASC LIMIT ?",
                (max_jobs,),
            ).fetchall()
            for r in rows:
                db.execute(
                    """
                    UPDATE jobs
                    SET status='running', claimed_by=?, started_at=?, updated_at=?, lease_expires_at=?
                    WHERE job_id=?
                    """,
                    (worker_id, ts, ts, now + DEFAULT_LEASE_S, r["job_id"]),
                )
                updated = db.execute("SELECT * FROM jobs WHERE job_id=?", (r["job_id"],)).fetchone()
                claimed.append(self._job_row_to_dict(updated))
            db.execute("COMMIT")
        return claimed

    def update_progress(self, job_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("Invalid job_id")
        now = time.time()
        ts = utc_now()
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                raise KeyError(job_id)
            db.execute(
                "UPDATE jobs SET updated_at=?, lease_expires_at=? WHERE job_id=? AND status='running'",
                (ts, now + DEFAULT_LEASE_S, job_id),
            )
            kind = row["kind"]
            spec = json.loads(row["spec_json"])

        if kind == "live_replay" and isinstance(body.get("replay_status"), dict):
            replay_dir = self.runs_dir / "live" / "dashboard-replays"
            self._ingest_replay_runs(replay_dir, spec, body.get("runs") or [])
            atomic_write_json(replay_dir / f"{job_id}.json", body["replay_status"])
        return {"ok": True}

    def _append_ledger(self, ledger_path: Path, row: dict[str, Any]) -> None:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(row) + "\n"
        with self._ledger_lock:
            with ledger_path.open("a", encoding="utf-8") as fh:
                fh.write(line)

    def _ingest_replay_runs(self, replay_dir: Path, spec: dict[str, Any], runs_payload: list[dict[str, Any]]) -> list[str]:
        saved_ids: list[str] = []
        cache_key = spec.get("cache_key")
        for item in runs_payload:
            summary = item.get("summary")
            artifact = item.get("artifact")
            bot = item.get("bot")
            if not isinstance(summary, dict) or not isinstance(artifact, dict):
                continue
            run_id = validate_run_id(summary.get("run_id"))
            if summary.get("zone") != "dev" or summary.get("problem") != "live_market":
                raise ValueError("live_replay run must be (live_market, dev)")
            atomic_write_json(replay_dir / "summary" / f"{run_id}.json", summary, indent=2)
            atomic_write_json(replay_dir / "artifacts" / f"{run_id}.json", artifact)
            if isinstance(item.get("ledger_row"), dict):
                self._append_ledger(replay_dir / "ledger.jsonl", item["ledger_row"])
            if cache_key and isinstance(bot, str) and BOT_NAME_RE.fullmatch(bot):
                atomic_write_json(replay_dir / "cache" / cache_key / f"{bot}.json", {"run_id": run_id})
            saved_ids.append(run_id)
        return saved_ids

    def complete_job(self, job_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("Invalid job_id")
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                raise KeyError(job_id)
            kind = row["kind"]
            spec = json.loads(row["spec_json"])

        stdout = str(body.get("stdout") or "")[-200_000:]
        stderr = str(body.get("stderr") or "")[-200_000:]
        exit_code = int(body.get("exit_code", 0))
        result_meta: dict[str, Any] = {"exit_code": exit_code}

        if kind == "eval":
            summary = body.get("summary")
            artifact = body.get("artifact")
            ledger_row = body.get("ledger_row")
            if isinstance(summary, dict):
                run_id = validate_run_id(summary.get("run_id"))
                if summary.get("zone") != "dev":
                    raise ValueError("Refusing non-dev summary upload")
                atomic_write_json(self.runs_dir / "summary" / f"{run_id}.json", summary, indent=2)
                if isinstance(artifact, dict):
                    atomic_write_json(self.runs_dir / "artifacts" / f"{run_id}.json", artifact)
                if isinstance(ledger_row, dict):
                    self._append_ledger(self.runs_dir / "ledger.jsonl", ledger_row)
                result_meta.update(
                    {
                        "run_id": run_id,
                        "mean_score": summary.get("mean_score"),
                        "median_score": summary.get("median_score"),
                        "wall_seconds": summary.get("wall_seconds"),
                        "gate": summary.get("gate"),
                    }
                )
            elif isinstance(ledger_row, dict) and ledger_row.get("zone") == "dev":
                self._append_ledger(self.runs_dir / "ledger.jsonl", ledger_row)
        else:
            replay_dir = self.runs_dir / "live" / "dashboard-replays"
            saved_ids = self._ingest_replay_runs(replay_dir, spec, body.get("runs") or [])
            replay_status = body.get("replay_status")
            if isinstance(replay_status, dict):
                replay_status["job"] = job_id
                atomic_write_json(replay_dir / f"{job_id}.json", replay_status)
                if spec.get("update_latest"):
                    self._update_replay_latest(replay_dir, job_id)
                result_meta["replay_state"] = replay_status.get("state")
                result_meta["bots_done"] = len(replay_status.get("results") or [])
                result_meta["bots_failed"] = list((replay_status.get("failures") or {}).keys())
            result_meta["run_ids"] = saved_ids

        status = "done" if exit_code in (0, 3) else "failed"
        error = body.get("error") or (None if status == "done" else f"Worker exited with code {exit_code}")
        ts = utc_now()
        with self._lock, self._connect() as db:
            db.execute(
                """
                UPDATE jobs
                SET status=?, updated_at=?, finished_at=?, result_json=?, stdout=?, stderr=?, error=?
                WHERE job_id=?
                """,
                (status, ts, ts, json.dumps(result_meta), stdout, stderr, error, job_id),
            )
            updated = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        # Drop code bundle after completion to save disk.
        (self.bundles_dir / f"{job_id}.tar.gz").unlink(missing_ok=True)
        return self._job_row_to_dict(updated)

    def fail_job(self, job_id: str, body: dict[str, Any]) -> dict[str, Any]:
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("Invalid job_id")
        error = str(body.get("error") or "Worker reported failure")[:4000]
        stdout = str(body.get("stdout") or "")[-200_000:]
        stderr = str(body.get("stderr") or "")[-200_000:]
        ts = utc_now()
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                raise KeyError(job_id)
            kind = row["kind"]
            spec = json.loads(row["spec_json"])
            db.execute(
                """
                UPDATE jobs
                SET status='failed', updated_at=?, finished_at=?, stdout=?, stderr=?, error=?
                WHERE job_id=?
                """,
                (ts, ts, stdout, stderr, error, job_id),
            )
            updated = db.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        if kind == "live_replay":
            self._mark_replay_failed(job_id, spec, "Výpočet na workeru se nezdařil.")
        (self.bundles_dir / f"{job_id}.tar.gz").unlink(missing_ok=True)
        return self._job_row_to_dict(updated)

    def create_market_db_snapshot(self) -> Path:
        if not self.market_db.is_file():
            raise FileNotFoundError(f"Market DB not found: {self.market_db}")
        fd, tmp_name = tempfile.mkstemp(prefix="live-snap-", suffix=".sqlite3", dir=self.tmp_dir)
        os.close(fd)
        snap = Path(tmp_name)
        try:
            src = sqlite3.connect(f"file:{self.market_db}?mode=ro", uri=True, timeout=30.0)
            try:
                dst = sqlite3.connect(snap)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
            return snap
        except Exception:
            snap.unlink(missing_ok=True)
            raise


class _BaseHandler(BaseHTTPRequestHandler):
    store: EvalHubStore
    server_version = "sf-eval-hub/1"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _send_json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self, max_bytes: int) -> dict[str, Any]:
        size = int(self.headers.get("Content-Length", "0"))
        if size <= 0 or size > max_bytes:
            raise ValueError(f"Body size must be 1..{max_bytes} bytes")
        data = json.loads(self.rfile.read(size).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object")
        return data

    def _send_file(self, path: Path, content_type: str) -> None:
        size = path.stat().st_size
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        with path.open("rb") as fh:
            while chunk := fh.read(256 * 1024):
                self.wfile.write(chunk)


class TeamHandler(_BaseHandler):
    """Team API for teammates and Strategy Lab dashboard (VPN/loopback; optionally published via cloudflared).

    With EVAL_TEAM_TOKEN set, requests that arrive through Cloudflare (CF-Connecting-IP header) need
    `Authorization: Bearer <EVAL_TEAM_TOKEN>`; direct loopback/VPN requests stay open.
    """

    team_token: str = ""

    def _team_authorized(self) -> bool:
        if not self.team_token or not self.headers.get("CF-Connecting-IP"):
            return True
        header = self.headers.get("Authorization", "")
        return header.startswith("Bearer ") and hmac.compare_digest(header[7:].strip(), self.team_token)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if parts != ["healthz"] and not self._team_authorized():
            return self._send_json({"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)
        try:
            if parts == ["healthz"]:
                workers = self.store.list_workers()
                return self._send_json(
                    {
                        "ok": True,
                        "online_workers": sum(1 for w in workers if w["online"]),
                        "total_online_cpus": sum(w["ncpus"] for w in workers if w["online"]),
                    }
                )
            if parts == ["api", "workers"]:
                return self._send_json({"workers": self.store.list_workers()})
            if parts == ["api", "jobs"]:
                qs = parse_qs(url.query)
                status = qs.get("status", [None])[0]
                limit = int(qs.get("limit", ["50"])[0])
                return self._send_json({"jobs": self.store.list_jobs(status=status, limit=limit)})
            if len(parts) == 3 and parts[:2] == ["api", "jobs"]:
                job = self.store.get_job(parts[2], include_logs=True)
                if job is None:
                    return self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
                return self._send_json(job)
            if len(parts) == 4 and parts[:2] == ["api", "runs"] and parts[3] in ("summary", "artifact"):
                run_id = validate_run_id(parts[2])
                folder = "summary" if parts[3] == "summary" else "artifacts"
                target = self.store.runs_dir / folder / f"{run_id}.json"
                if not target.is_file():
                    return self._send_json({"error": "Run file not found"}, HTTPStatus.NOT_FOUND)
                return self._send_file(target, "application/json; charset=utf-8")
            return self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            print(f"team GET {self.path}: {exc!r}", file=sys.stderr)
            return self._send_json({"error": "Internal error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._team_authorized():
            return self._send_json({"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)
        try:
            if parts == ["api", "jobs"]:
                body = self._read_json(MAX_TEAM_BODY)
                job = self.store.submit_job(body)
                return self._send_json(job, HTTPStatus.ACCEPTED)
            if len(parts) == 4 and parts[:2] == ["api", "jobs"] and parts[3] == "cancel":
                job = self.store.cancel_job(parts[2])
                if job is None:
                    return self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
                return self._send_json(job)
            return self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            print(f"team POST {self.path}: {exc!r}", file=sys.stderr)
            return self._send_json({"error": "Internal error"}, HTTPStatus.INTERNAL_SERVER_ERROR)


class WorkerHandler(_BaseHandler):
    """Bearer-authenticated worker API exposed via cloudflared."""

    worker_token: str

    def _authorized(self) -> bool:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        provided = header[7:].strip()
        return hmac.compare_digest(provided, self.worker_token)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if parts == ["healthz"]:
            return self._send_json({"ok": True})
        if not self._authorized():
            return self._send_json({"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)
        try:
            if len(parts) == 4 and parts[:2] == ["worker", "jobs"] and parts[3] == "bundle":
                job_id = parts[2]
                if not JOB_ID_RE.fullmatch(job_id):
                    return self._send_json({"error": "Invalid job_id"}, HTTPStatus.BAD_REQUEST)
                bundle = self.store.bundles_dir / f"{job_id}.tar.gz"
                if not bundle.is_file():
                    return self._send_json({"error": "No bundle"}, HTTPStatus.NOT_FOUND)
                return self._send_file(bundle, "application/gzip")
            if parts == ["worker", "market-db"]:
                snap = self.store.create_market_db_snapshot()
                try:
                    return self._send_file(snap, "application/octet-stream")
                finally:
                    snap.unlink(missing_ok=True)
            if len(parts) == 4 and parts[:2] == ["worker", "runs"] and parts[3] == "summary":
                run_id = validate_run_id(parts[2])
                target = self.store.runs_dir / "summary" / f"{run_id}.json"
                if not target.is_file():
                    return self._send_json({"error": "Baseline summary not found"}, HTTPStatus.NOT_FOUND)
                return self._send_file(target, "application/json; charset=utf-8")
            return self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except FileNotFoundError as exc:
            return self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            print(f"worker GET {self.path}: {exc!r}", file=sys.stderr)
            return self._send_json({"error": "Internal error"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def do_POST(self) -> None:
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        if not self._authorized():
            return self._send_json({"error": "Unauthorized"}, HTTPStatus.UNAUTHORIZED)
        try:
            body = self._read_json(MAX_WORKER_BODY)
            if parts == ["worker", "heartbeat"]:
                return self._send_json(self.store.record_heartbeat(body))
            if parts == ["worker", "claim"]:
                jobs = self.store.claim_jobs(
                    str(body.get("worker_id") or ""),
                    max_jobs=int(body.get("max_jobs", 1)),
                )
                return self._send_json({"jobs": jobs})
            if len(parts) == 4 and parts[:2] == ["worker", "jobs"]:
                job_id, action = parts[2], parts[3]
                if action == "progress":
                    return self._send_json(self.store.update_progress(job_id, body))
                if action == "complete":
                    return self._send_json(self.store.complete_job(job_id, body))
                if action == "fail":
                    return self._send_json(self.store.fail_job(job_id, body))
            return self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except KeyError:
            return self._send_json({"error": "Job not found"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            return self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except Exception as exc:
            print(f"worker POST {self.path}: {exc!r}", file=sys.stderr)
            return self._send_json({"error": "Internal error"}, HTTPStatus.INTERNAL_SERVER_ERROR)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--market-db", type=Path, required=True)
    parser.add_argument("--team-host", default="0.0.0.0")
    parser.add_argument("--team-port", type=int, default=8768)
    parser.add_argument("--worker-host", default="0.0.0.0")
    parser.add_argument("--worker-port", type=int, default=8769)
    args = parser.parse_args()

    token = os.environ.get("EVAL_WORKER_TOKEN", "").strip()
    if len(token) < 24:
        print("ERROR: EVAL_WORKER_TOKEN must be set and at least 24 characters long.", file=sys.stderr)
        return 2

    store = EvalHubStore(args.state_dir, args.runs_dir, args.market_db)
    TeamHandler.store = store
    WorkerHandler.store = store
    WorkerHandler.worker_token = token
    TeamHandler.team_token = os.environ.get("EVAL_TEAM_TOKEN", "").strip()

    team_srv = ThreadingHTTPServer((args.team_host, args.team_port), TeamHandler)
    worker_srv = ThreadingHTTPServer((args.worker_host, args.worker_port), WorkerHandler)

    def _shutdown(_sig: int, _frame: Any) -> None:
        threading.Thread(target=team_srv.shutdown, daemon=True).start()
        threading.Thread(target=worker_srv.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    t_team = threading.Thread(target=team_srv.serve_forever, daemon=True)
    t_worker = threading.Thread(target=worker_srv.serve_forever, daemon=True)
    t_team.start()
    t_worker.start()
    print(
        f"eval-hub listening: team=http://{args.team_host}:{args.team_port} "
        f"worker=http://{args.worker_host}:{args.worker_port} runs={args.runs_dir}",
        flush=True,
    )
    t_team.join()
    t_worker.join()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
