#!/usr/bin/env python3
"""64-core MetaCentrum compute-node worker (runs inside interactive qsub -I or batch PBS job).

Stages the repo + data + offline uv .venv into $SCRATCHDIR once at startup, then executes
queued `eval` and `live_replay` jobs from $SF_META_SPOOL/inbox/ in parallel with strict
thread caps so total threads never exceed allocated PBS_NCPUS.
"""

from __future__ import annotations

import argparse
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import date, timedelta
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from typing import Any

ALLOWED_OVERLAY_ROOTS = ("sf_harness", "bot", "kit", "dashboard")
HEARTBEAT_INTERVAL_S = 15.0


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


def detect_ncpus() -> int:
    for key in ("PBS_NCPUS", "PBS_NUM_PPN", "NCPUS"):
        val = os.environ.get(key)
        if val and val.isdigit() and int(val) > 0:
            return int(val)
    return os.cpu_count() or 4


def safe_extract_overlay(bundle_path: Path, target_repo: Path) -> None:
    target_root = target_repo.resolve()
    with tarfile.open(bundle_path, "r:gz") as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            rel = Path(member.name)
            if rel.is_absolute() or ".." in rel.parts or not rel.parts:
                raise ValueError(f"Unsafe path in overlay bundle: {member.name}")
            if rel.parts[0] not in ALLOWED_OVERLAY_ROOTS:
                raise ValueError(f"Disallowed root in overlay bundle: {member.name}")
            dest = (target_root / rel).resolve()
            if not dest.is_relative_to(target_root):
                raise ValueError(f"Escaping path in overlay bundle: {member.name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            src = tf.extractfile(member)
            if src is None:
                continue
            with src, dest.open("wb") as out:
                shutil.copyfileobj(src, out)


def bootstrap_scratch(home_repo: Path, scratch_dir: Path, *, refresh: bool = False) -> tuple[Path, Path]:
    base_repo = scratch_dir / "base_repo"
    py_bin = base_repo / ".venv" / "bin" / "python"
    if not refresh and py_bin.is_file() and (base_repo / "data").is_dir():
        print(f"[compute_worker] reusing warm scratch env at {base_repo}", flush=True)
        return base_repo, py_bin
    if base_repo.exists():
        shutil.rmtree(base_repo)
    base_repo.mkdir(parents=True, exist_ok=True)

    print(f"[compute_worker] staging {home_repo} -> {base_repo} ...", flush=True)
    subprocess.run(
        [
            "rsync", "-a",
            "--exclude", ".venv",
            "--exclude", ".git",
            "--exclude", "runs/artifacts",
            "--exclude", "runs/live",
            "--exclude", "__pycache__",
            f"{home_repo}/",
            f"{base_repo}/",
        ],
        check=True,
    )

    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local' / 'bin'}:{env.get('PATH', '')}"
    env.setdefault("UV_CACHE_DIR", str(Path.home() / "uv-cache"))
    env.setdefault("UV_PYTHON_INSTALL_DIR", str(Path.home() / "uv-python"))
    env["UV_OFFLINE"] = "1"
    env["UV_LINK_MODE"] = "copy"

    print("[compute_worker] building offline .venv in $SCRATCHDIR ...", flush=True)
    subprocess.run(
        ["uv", "sync", "--frozen", "--no-progress", "--python", "3.13", "--python-preference", "only-managed"],
        cwd=base_repo,
        env=env,
        check=True,
    )
    if not py_bin.is_file():
        raise RuntimeError(f"Expected venv python at {py_bin}")
    return base_repo, py_bin


_DB_CACHE_LOCK = threading.Lock()
_DB_CACHE_SIG: tuple[int, int] | None = None


def get_cached_market_db(spool: Path, scratch: Path) -> Path:
    """Copy live.sqlite3 from NFS into $SCRATCHDIR only when size/mtime changes."""
    global _DB_CACHE_SIG
    src = spool / "market_db" / "live.sqlite3"
    if not src.is_file():
        raise FileNotFoundError("Missing live.sqlite3 snapshot in spool/market_db/")
    dst = scratch / "live_cached.sqlite3"
    with _DB_CACHE_LOCK:
        st = src.stat()
        sig = (st.st_size, st.st_mtime_ns)
        if _DB_CACHE_SIG != sig or not dst.is_file():
            tmp = scratch / f".live_cached.{os.getpid()}.tmp"
            shutil.copy2(src, tmp)
            tmp.replace(dst)
            _DB_CACHE_SIG = sig
    return dst


class WarmBotPool:
    """Pool of persistent warm .venv/bin/python workers keyed by bot version."""

    def __init__(self, base_repo: Path, py_bin: Path, causal_cache_dir: Path, threads_per_bot: int) -> None:
        self.base_repo = base_repo
        self.py_bin = py_bin
        self.causal_cache_dir = causal_cache_dir
        self.threads_per_bot = threads_per_bot
        self.script = Path(__file__).resolve().parent / "warm_bot_worker.py"
        self._lock = threading.Lock()
        self._workers: dict[str, tuple[subprocess.Popen[str], threading.Lock]] = {}

    def _spawn(self, version: str) -> subprocess.Popen[str]:
        proc = subprocess.Popen(
            [str(self.py_bin), str(self.script), version, str(self.causal_cache_dir)],
            cwd=self.base_repo,
            env=make_thread_env(self.base_repo, self.threads_per_bot),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        ready_line = proc.stdout.readline()
        if not ready_line:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"Warm worker {version} failed to start: {err}")
        return proc

    def run(self, version: str, req: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            entry = self._workers.get(version)
            if entry is None or entry[0].poll() is not None:
                entry = (self._spawn(version), threading.Lock())
                self._workers[version] = entry
        proc, wlock = entry
        with wlock:
            if proc.poll() is not None:
                proc = self._spawn(version)
                with self._lock:
                    self._workers[version] = (proc, wlock)
            assert proc.stdin is not None and proc.stdout is not None
            proc.stdin.write(json.dumps(req) + "\n")
            proc.stdin.flush()
            resp_line = proc.stdout.readline()
            if not resp_line:
                err = proc.stderr.read() if proc.stderr else "EOF"
                proc.kill()
                raise RuntimeError(f"Warm worker {version} exited: {err}")
            return json.loads(resp_line)

    def close(self) -> None:
        with self._lock:
            for proc, _ in self._workers.values():
                try:
                    proc.terminate()
                except Exception:
                    pass
            self._workers.clear()


def prepare_job_workdir(base_repo: Path, jobs_root: Path, job_id: str, bundle_path: Path | None) -> Path:
    workdir = jobs_root / job_id
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    # Copy lightweight code directories; symlink heavy read-only data/ and .venv/.
    for name in ("sf_harness", "bot", "kit", "dashboard"):
        src = base_repo / name
        if src.is_dir():
            shutil.copytree(src, workdir / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"))
    for name in ("pyproject.toml", "uv.lock"):
        src = base_repo / name
        if src.is_file():
            shutil.copy2(src, workdir / name)
    for link_name in ("data", ".venv"):
        src = base_repo / link_name
        if src.exists():
            os.symlink(src, workdir / link_name)

    if bundle_path is not None and bundle_path.is_file():
        safe_extract_overlay(bundle_path, workdir)
    return workdir


def read_last_ledger_row(runs_dir: Path) -> dict[str, Any] | None:
    ledger = runs_dir / "ledger.jsonl"
    if not ledger.is_file():
        return None
    lines = [ln for ln in ledger.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return None
    try:
        return json.loads(lines[-1])
    except ValueError:
        return None


def make_thread_env(workdir: Path, threads: int, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    t = str(max(1, threads))
    env.update(
        {
            "OMP_NUM_THREADS": t,
            "OPENBLAS_NUM_THREADS": t,
            "MKL_NUM_THREADS": t,
            "NUMEXPR_NUM_THREADS": t,
            "VECLIB_MAXIMUM_THREADS": t,
            "SF_HARNESS_HOME": str(workdir),
            "PYTHONPATH": str(workdir),
            "PYTHONUNBUFFERED": "1",
        }
    )
    if extra:
        env.update(extra)
    return env


def run_eval_job(
    job: dict[str, Any],
    base_repo: Path,
    py_bin: Path,
    spool: Path,
    scratch: Path,
    jobs_root: Path,
    threads: int,
) -> dict[str, Any]:
    job_id = job["job_id"]
    spec = job["spec"]
    if spec.get("zone", "dev") != "dev":
        raise ValueError("Refusing non-dev job on MetaCentrum worker")

    bundle = (spool / "bundles" / f"{job_id}.tar.gz") if job.get("has_bundle") else None
    workdir = prepare_job_workdir(base_repo, jobs_root, job_id, bundle)
    runs_dir = workdir / "job_runs"
    (runs_dir / "summary").mkdir(parents=True, exist_ok=True)

    # Stage baseline summary if requested so Promote Gate runs cleanly.
    baseline = spec.get("baseline")
    if isinstance(baseline, str) and baseline:
        for candidate in (
            spool / "baselines" / f"{baseline}.json",
            base_repo / "runs" / "summary" / f"{baseline}.json",
        ):
            if candidate.is_file():
                shutil.copy2(candidate, runs_dir / "summary" / f"{baseline}.json")
                break

    cmd = [
        str(py_bin), "-m", "sf_harness.cli", "eval",
        "--problem", str(spec["problem"]),
        "--strategy", str(spec["strategy"]),
        "--zone", "dev",
        "--runs-dir", str(runs_dir),
        "--timeout", str(int(spec.get("timeout", 600))),
    ]
    if spec.get("params"):
        cmd.extend(["--params", json.dumps(spec["params"])])
    if baseline:
        cmd.extend(["--baseline", str(baseline)])
    if spec.get("note"):
        cmd.extend(["--note", str(spec["note"])])
    if spec.get("causality_check") is False:
        cmd.append("--no-causality-check")
    elif spec.get("causality_check") is True:
        cmd.append("--causality-check")

    extra_env: dict[str, str] = {}
    if isinstance(spec.get("env"), dict):
        for k, v in spec["env"].items():
            if isinstance(k, str) and k.startswith("SF_"):
                extra_env[k] = str(v)
    if (
        spec.get("problem") in ("market_full", "live_market", "wind_tail_live")
        or spec.get("dataset") == "full"
    ):
        local_db = get_cached_market_db(spool, scratch)
        if local_db.is_file():
            extra_env.setdefault("SF_MARKET_DB", str(local_db))

    try:
        proc = subprocess.run(
            cmd,
            cwd=workdir,
            env=make_thread_env(workdir, threads, extra=extra_env),
            capture_output=True,
            text=True,
            timeout=int(spec.get("timeout", 600)) + 120,
        )
        # Find the newly generated summary (ignore copied baseline summary).
        new_summaries = [
            p for p in sorted((runs_dir / "summary").glob("*.json"))
            if not baseline or p.stem != baseline
        ]
        summary = json.loads(new_summaries[-1].read_text(encoding="utf-8")) if new_summaries else None
        artifact = None
        if summary is not None:
            art_path = runs_dir / "artifacts" / f"{summary['run_id']}.json"
            if art_path.is_file():
                artifact = json.loads(art_path.read_text(encoding="utf-8"))
        ledger_row = read_last_ledger_row(runs_dir)
        return {
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "summary": summary,
            "artifact": artifact,
            "ledger_row": ledger_row,
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def run_live_replay_job(
    job: dict[str, Any],
    base_repo: Path,
    py_bin: Path,
    spool: Path,
    scratch: Path,
    jobs_root: Path,
    threads_per_bot: int,
    max_bot_parallel: int,
    warm_pool: WarmBotPool | None = None,
) -> dict[str, Any]:
    job_id = job["job_id"]
    spec = job["spec"]
    end_str = str(spec["end"])
    days = int(spec["days"])
    versions = list(spec["versions"])
    timeout_s = int(spec.get("timeout", 180))

    stop_date = date.fromisoformat(end_str) + timedelta(days=1)
    start_date = stop_date - timedelta(days=days)

    local_db = get_cached_market_db(spool, scratch)
    causal_cache_dir = scratch / "causal_cache"
    causal_cache_dir.mkdir(parents=True, exist_ok=True)

    bundle = (spool / "bundles" / f"{job_id}.tar.gz") if job.get("has_bundle") else None
    use_warm = warm_pool is not None and (bundle is None or not bundle.is_file())
    temp_workdir: Path | None = None
    if not use_warm and bundle is not None and bundle.is_file():
        workdir = prepare_job_workdir(base_repo, jobs_root, job_id, bundle)
        temp_workdir = workdir
    else:
        workdir = base_repo
    job_runs_root = jobs_root / f"replay_{job_id}"
    job_runs_root.mkdir(parents=True, exist_ok=True)

    def _run_one_bot(version: str) -> tuple[str, dict[str, Any] | None, dict[str, Any] | None, str]:
        bot_runs = job_runs_root / f"runs_{version}"
        if use_warm and warm_pool is not None:
            resp = warm_pool.run(
                version,
                {
                    "job_id": job_id,
                    "start": start_date.isoformat(),
                    "stop": stop_date.isoformat(),
                    "db_path": str(local_db),
                    "history_path": str(workdir / "data" / "history"),
                    "bot_runs": str(bot_runs),
                    "timeout": timeout_s,
                },
            )
            if not resp.get("ok"):
                return version, None, None, str(resp.get("error") or "warm worker error")
            return version, resp["ui_result"], resp["run_bundle"], ""

        (bot_runs / "summary").mkdir(parents=True, exist_ok=True)
        # Seed smart causality cache so verified code hashes run 1x instead of 3x.
        cached_marker = causal_cache_dir / f"live_market_{version}.json"
        if cached_marker.is_file():
            shutil.copy2(cached_marker, bot_runs / "summary" / cached_marker.name)
        cmd = [
            str(py_bin), "-m", "sf_harness.cli", "eval",
            "--problem", "live_market",
            "--strategy", f"sf_harness.strategies.live_bots:{version}",
            "--zone", "dev",
            "--runs-dir", str(bot_runs),
            "--timeout", str(timeout_s),
            "--json",
            "--note", f"metacentrum-live-replay {job_id}",
        ]
        env = make_thread_env(
            workdir,
            threads_per_bot,
            {
                "SF_MARKET_DB": str(local_db),
                "SF_LIVE_REPLAY_HISTORY": str(workdir / "data" / "history"),
                "SF_LIVE_REPLAY_START": start_date.isoformat(),
                "SF_LIVE_REPLAY_STOP": stop_date.isoformat(),
            },
        )
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=timeout_s + 90)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
            return version, None, None, err
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        run_id = payload["run_id"]
        summary_path = bot_runs / "summary" / f"{run_id}.json"
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        if summary.get("causality_checked") is True:
            shutil.copy2(summary_path, cached_marker)
        artifact = json.loads((bot_runs / "artifacts" / f"{run_id}.json").read_text(encoding="utf-8"))
        ledger_row = read_last_ledger_row(bot_runs)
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
        run_bundle = {"bot": version, "summary": summary, "artifact": artifact, "ledger_row": ledger_row}
        return version, ui_result, run_bundle, ""

    results_by_bot: dict[str, dict[str, Any]] = {}
    runs_bundles: list[dict[str, Any]] = []
    failures: dict[str, str] = {}
    logs: list[str] = []

    try:
        workers = max(1, min(len(versions), max_bot_parallel))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(_run_one_bot, v): v for v in versions}
            for fut in as_completed(futs):
                v = futs[fut]
                try:
                    ver, ui_res, bundle_res, err = fut.result()
                    if ui_res is not None and bundle_res is not None:
                        results_by_bot[ver] = ui_res
                        runs_bundles.append(bundle_res)
                        logs.append(f"[ok] {ver} -> {ui_res['run_id']} total={ui_res['total']:.2f}")
                    else:
                        failures[ver] = "Výpočet se nezdařil."
                        logs.append(f"[fail] {ver}: {err}")
                except Exception as exc:
                    failures[v] = "Výpočet se nezdařil."
                    logs.append(f"[error] {v}: {exc}")

        ordered_results = [results_by_bot[v] for v in versions if v in results_by_bot]
        scored_days = (
            sorted({h["delivery_utc"][:10] for h in ordered_results[0]["hours"]})
            if ordered_results
            else []
        )
        replay_status = {
            "job": job_id,
            "start": start_date.isoformat(),
            "end": end_str,
            "requested_days": days,
            "scored_days": scored_days,
            "state": "done" if ordered_results else "failed",
            "bots": versions,
            "results": ordered_results,
            "failures": failures,
            "remote": True,
        }
        return {
            "exit_code": 0 if ordered_results else 1,
            "stdout": "\n".join(logs) + "\n",
            "stderr": "",
            "replay_status": replay_status,
            "runs": runs_bundles,
        }
    finally:
        shutil.rmtree(job_runs_root, ignore_errors=True)
        if temp_workdir is not None:
            shutil.rmtree(temp_workdir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spool", type=Path, default=Path(os.environ.get("SF_META_SPOOL", Path.home() / "eval-hub-spool")))
    parser.add_argument("--repo", type=Path, default=Path(os.environ.get("SF_META_REPO", Path.home() / "second-foundation-quant")))
    parser.add_argument("--scratch", type=Path, default=Path(os.environ.get("SCRATCHDIR", tempfile.gettempdir())))
    parser.add_argument("--threads-per-job", type=int, default=int(os.environ.get("SF_THREADS_PER_JOB", "4")))
    parser.add_argument("--max-parallel", type=int, default=None)
    parser.add_argument("--mode", default=os.environ.get("SF_WORKER_MODE", "interactive"))
    parser.add_argument("--poll-seconds", type=float, default=0.5)
    parser.add_argument("--refresh-scratch", action="store_true", help="Force re-staging base_repo from storage")
    args = parser.parse_args()

    spool = args.spool.expanduser().resolve()
    home_repo = args.repo.expanduser().resolve()
    scratch = args.scratch.expanduser().resolve()
    ncpus = detect_ncpus()
    threads_per_job = max(1, min(args.threads_per_job, ncpus))
    max_parallel = args.max_parallel or max(1, ncpus // threads_per_job)

    hostname = socket.gethostname()
    pbs_job_id = os.environ.get("PBS_JOBID", "")
    worker_id = f"meta-{hostname}"

    base_repo, py_bin = bootstrap_scratch(home_repo, scratch, refresh=args.refresh_scratch)
    jobs_root = scratch / "jobs"
    jobs_root.mkdir(parents=True, exist_ok=True)
    warm_pool = WarmBotPool(base_repo, py_bin, scratch / "causal_cache", threads_per_bot=max(2, min(8, ncpus // 8)))

    stop = False

    def _stop(_sig: int, _frame: Any) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    active_lock = threading.Lock()
    active_jobs: dict[str, Future[Any]] = {}

    def _write_hb() -> None:
        with active_lock:
            running_ids = list(active_jobs.keys())
        atomic_write_json(
            spool / "worker_heartbeat.json",
            {
                "worker_id": worker_id,
                "hostname": hostname,
                "mode": args.mode,
                "ncpus": ncpus,
                "max_parallel": max_parallel,
                "threads_per_job": threads_per_job,
                "active_jobs": len(running_ids),
                "running_job_ids": running_ids,
                "pbs_job_id": pbs_job_id,
                "timestamp_epoch": time.time(),
            },
        )

    def _execute_and_emit(job: dict[str, Any], running_path: Path) -> None:
        job_id = job["job_id"]
        kind = job["kind"]
        t0 = time.monotonic()
        print(f"[compute_worker] START {kind} {job_id[:8]}", flush=True)
        try:
            if kind == "live_replay":
                n_bots = max(1, len((job.get("spec") or {}).get("versions") or []))
                bot_threads = max(2, min(8, ncpus // n_bots))
                body = run_live_replay_job(
                    job,
                    base_repo,
                    py_bin,
                    spool,
                    scratch,
                    jobs_root,
                    threads_per_bot=bot_threads,
                    max_bot_parallel=max(1, min(16, ncpus // bot_threads)),
                    warm_pool=warm_pool,
                )
            else:
                body = run_eval_job(job, base_repo, py_bin, spool, scratch, jobs_root, threads=threads_per_job)
            atomic_write_json(
                spool / "outbox" / f"{job_id}.json",
                {"job_id": job_id, "event": "complete", "body": body},
            )
            dt = time.monotonic() - t0
            print(f"[compute_worker] DONE {kind} {job_id[:8]} in {dt:.1f}s (rc={body.get('exit_code')})", flush=True)
        except Exception as exc:
            atomic_write_json(
                spool / "outbox" / f"{job_id}.json",
                {"job_id": job_id, "event": "fail", "body": {"error": f"{type(exc).__name__}: {exc}"}},
            )
            print(f"[compute_worker] FAIL {kind} {job_id[:8]}: {exc}", file=sys.stderr, flush=True)
        finally:
            running_path.unlink(missing_ok=True)
            with active_lock:
                active_jobs.pop(job_id, None)

    print(
        f"[compute_worker] ready on {hostname} | ncpus={ncpus} max_parallel={max_parallel} "
        f"threads_per_job={threads_per_job} pbs={pbs_job_id or 'none'}",
        flush=True,
    )

    last_hb = 0.0
    with ThreadPoolExecutor(max_workers=max_parallel) as pool:
        while not stop:
            now = time.time()
            if now - last_hb >= HEARTBEAT_INTERVAL_S:
                try:
                    _write_hb()
                except OSError as exc:
                    print(f"[compute_worker] heartbeat write failed: {exc}", file=sys.stderr, flush=True)
                last_hb = now

            with active_lock:
                free_slots = max_parallel - len(active_jobs)

            if free_slots > 0:
                for inbox_file in sorted((spool / "inbox").glob("*.json"))[:free_slots]:
                    running_file = spool / "running" / inbox_file.name
                    try:
                        inbox_file.replace(running_file)
                    except OSError:
                        continue
                    try:
                        job = json.loads(running_file.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        running_file.unlink(missing_ok=True)
                        continue
                    job_id = job["job_id"]
                    with active_lock:
                        active_jobs[job_id] = pool.submit(_execute_and_emit, job, running_file)
                    _write_hb()
                    last_hb = time.time()

            time.sleep(args.poll_seconds)

        print("[compute_worker] shutting down, waiting for active jobs...", flush=True)

    warm_pool.close()
    # Clear heartbeat on clean exit.
    try:
        (spool / "worker_heartbeat.json").unlink(missing_ok=True)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
