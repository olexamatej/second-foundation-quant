#!/usr/bin/env python3
"""Lightweight MetaCentrum frontend syncer bridging Cloudflare-tunneled eval-hub <-> /storage spool.

Runs on a MetaCentrum frontend inside tmux (does zero compute: only HTTPS polling + file staging).
Reads EVAL_HUB_URL and EVAL_WORKER_TOKEN from environment or $SF_META_SPOOL/worker.env.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

COMPUTE_HEARTBEAT_TTL_S = 90
KERBEROS_RENEW_INTERVAL_S = 4 * 3600


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        tmp_path.replace(path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


class HubClient:
    def __init__(self, base_url: str, token: str, timeout_s: int = 60) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_s = timeout_s

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        h = {"Authorization": f"Bearer {self.token}", "User-Agent": "sf-metacentrum-sync/1"}
        if extra:
            h.update(extra)
        return h

    def post_json(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=self._headers({"Content-Type": "application/json"}),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def download(self, path: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"{self.base_url}{path}", headers=self._headers(), method="GET")
        fd, tmp = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp", dir=dest.parent)
        tmp_path = Path(tmp)
        try:
            with urllib.request.urlopen(req, timeout=max(self.timeout_s, 120)) as resp, os.fdopen(fd, "wb") as out:
                shutil.copyfileobj(resp, out, length=256 * 1024)
            tmp_path.replace(dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise


def read_compute_heartbeat(spool: Path) -> dict[str, Any] | None:
    hb_path = spool / "worker_heartbeat.json"
    if not hb_path.is_file():
        return None
    try:
        hb = json.loads(hb_path.read_text(encoding="utf-8"))
        age = time.time() - float(hb.get("timestamp_epoch", 0))
        if age <= COMPUTE_HEARTBEAT_TTL_S:
            return hb
    except (OSError, ValueError, TypeError):
        return None
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spool", type=Path, default=Path(os.environ.get("SF_META_SPOOL", Path.home() / "eval-hub-spool")))
    parser.add_argument("--repo", type=Path, default=Path(os.environ.get("SF_META_REPO", Path.home() / "second-foundation-quant")))
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--url", default=None, help="Override EVAL_HUB_URL")
    parser.add_argument("--token", default=None, help="Override EVAL_WORKER_TOKEN")
    args = parser.parse_args()

    spool = args.spool.expanduser().resolve()
    repo = args.repo.expanduser().resolve()
    load_env_file(spool / "worker.env")

    base_url = (args.url or os.environ.get("EVAL_HUB_URL") or "").strip()
    token = (args.token or os.environ.get("EVAL_WORKER_TOKEN") or "").strip()
    if not base_url or not token:
        print(f"ERROR: Set EVAL_HUB_URL and EVAL_WORKER_TOKEN (env or {spool / 'worker.env'}).", file=sys.stderr)
        return 2

    for sub in ("inbox", "running", "outbox", "bundles", "baselines", "market_db", "logs"):
        (spool / sub).mkdir(parents=True, exist_ok=True)

    client = HubClient(base_url, token)
    frontend_host = socket.gethostname()
    worker_id = f"meta-{frontend_host}"
    stop = False

    def _stop(_sig: int, _frame: Any) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    last_kinit_renew = time.time()
    print(f"[frontend_sync] started on {frontend_host} | hub={base_url} | spool={spool}", flush=True)

    while not stop:
        try:
            # Periodic Kerberos ticket renewal so long unattended runs keep storage/PBS access.
            if time.time() - last_kinit_renew >= KERBEROS_RENEW_INTERVAL_S:
                subprocess.run(["kinit", "-R"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                last_kinit_renew = time.time()

            # 1. Flush completed/failed results from outbox -> eval-hub.
            for out_file in sorted((spool / "outbox").glob("*.json")):
                try:
                    payload = json.loads(out_file.read_text(encoding="utf-8"))
                    job_id = payload["job_id"]
                    event = payload.get("event", "complete")
                    if event == "progress":
                        client.post_json(f"/worker/jobs/{job_id}/progress", payload["body"])
                    elif event == "fail":
                        client.post_json(f"/worker/jobs/{job_id}/fail", payload["body"])
                    else:
                        client.post_json(f"/worker/jobs/{job_id}/complete", payload["body"])
                    print(f"[frontend_sync] uploaded {event} for job {job_id[:8]}", flush=True)
                    out_file.unlink(missing_ok=True)
                    if event != "progress":
                        (spool / "bundles" / f"{job_id}.tar.gz").unlink(missing_ok=True)
                except Exception as exc:
                    print(f"[frontend_sync] upload error for {out_file.name}: {exc}", file=sys.stderr, flush=True)

            # 2. Report compute node heartbeat to eval-hub.
            hb = read_compute_heartbeat(spool)
            in_flight = len(list((spool / "inbox").glob("*.json"))) + len(list((spool / "running").glob("*.json")))
            if hb is not None:
                hb_payload = {
                    "worker_id": hb.get("worker_id") or worker_id,
                    "hostname": hb.get("hostname") or frontend_host,
                    "mode": hb.get("mode") or "interactive",
                    "ncpus": int(hb.get("ncpus", 0)),
                    "max_parallel": int(hb.get("max_parallel", 1)),
                    "active_jobs": int(hb.get("active_jobs", 0)),
                    "pbs_job_id": str(hb.get("pbs_job_id") or ""),
                    "running_job_ids": list(hb.get("running_job_ids") or []),
                    "meta": {"frontend": frontend_host, "inbox_queued": len(list((spool / "inbox").glob("*.json")))},
                }
            else:
                hb_payload = {
                    "worker_id": worker_id,
                    "hostname": frontend_host,
                    "mode": "frontend-idle",
                    "ncpus": 0,
                    "max_parallel": 0,
                    "active_jobs": 0,
                    "pbs_job_id": "",
                    "running_job_ids": [],
                    "meta": {"note": "Waiting for compute_worker.py on a compute node"},
                }

            hb_resp = client.post_json("/worker/heartbeat", hb_payload)

            # 3. Claim pending jobs only when a compute node is online and has free slots.
            if hb is not None and int(hb_resp.get("queued", 0)) > 0:
                capacity = max(0, int(hb.get("max_parallel", 1)) - in_flight)
                if capacity > 0:
                    claim_resp = client.post_json(
                        "/worker/claim",
                        {"worker_id": hb_payload["worker_id"], "max_jobs": capacity},
                    )
                    for job in claim_resp.get("jobs") or []:
                        job_id = job["job_id"]
                        spec = job.get("spec") or {}
                        try:
                            if job.get("has_bundle"):
                                client.download(f"/worker/jobs/{job_id}/bundle", spool / "bundles" / f"{job_id}.tar.gz")
                            baseline = spec.get("baseline")
                            if isinstance(baseline, str) and baseline:
                                local_base = repo / "runs" / "summary" / f"{baseline}.json"
                                cached_base = spool / "baselines" / f"{baseline}.json"
                                if not local_base.is_file() and not cached_base.is_file():
                                    try:
                                        client.download(f"/worker/runs/{baseline}/summary", cached_base)
                                    except urllib.error.HTTPError as err:
                                        print(f"[frontend_sync] baseline {baseline} fetch skipped: {err}", file=sys.stderr, flush=True)
                            needs_market_db = (
                                job.get("kind") == "live_replay"
                                or spec.get("problem") in ("market_full", "live_market", "wind_tail_live")
                                or spec.get("dataset") == "full"
                            )
                            if needs_market_db:
                                # Refresh for each claimed batch. The previous
                                # 30-second cache let a burst of jobs silently
                                # score a stale, archive-only Round 2 window.
                                # HubClient.download replaces atomically, so a
                                # running compute worker never sees a partial DB.
                                client.download("/worker/market-db", spool / "market_db" / "live.sqlite3")
                            atomic_write_json(spool / "inbox" / f"{job_id}.json", job)
                            print(f"[frontend_sync] staged {job['kind']} job {job_id[:8]} -> inbox/", flush=True)
                        except Exception as exc:
                            print(f"[frontend_sync] failed staging job {job_id[:8]}: {exc}", file=sys.stderr, flush=True)
                            try:
                                client.post_json(f"/worker/jobs/{job_id}/fail", {"error": f"Frontend staging failed: {exc}"})
                            except Exception:
                                pass
        except urllib.error.HTTPError as exc:
            print(f"[frontend_sync] HTTP {exc.code}: {exc.reason}", file=sys.stderr, flush=True)
        except Exception as exc:
            print(f"[frontend_sync] loop error: {exc}", file=sys.stderr, flush=True)

        time.sleep(args.poll_seconds)

    print("[frontend_sync] stopped.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
