#!/usr/bin/env python3
"""Teammate CLI for submitting dev evals and live replays to the VM eval-hub (-> MetaCentrum).

Works over WireGuard with zero third-party dependencies (pure Python stdlib).
Default hub URL: http://10.77.42.1/eval-hub (override with SF_EVAL_HUB_URL or --hub).
"""

from __future__ import annotations

import argparse
import base64
import getpass
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import time
import urllib.error
import urllib.request
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BUNDLE_ROOTS = ("sf_harness", "bot")

for _line in (REPO_ROOT / ".env").read_text().splitlines() if (REPO_ROOT / ".env").is_file() else []:
    _line = _line.strip()
    if _line and not _line.startswith("#") and "=" in _line:
        _k, _, _v = _line.partition("=")
        os.environ.setdefault(_k.strip(), _v.strip())  # real env vars win over .env

DEFAULT_HUB = os.environ.get("SF_EVAL_HUB_URL", "https://sf-eval.krejzac.cz")
HUB_TOKEN = os.environ.get("SF_EVAL_HUB_TOKEN", "").strip()  # needed for a hub published through Cloudflare


def _auth(headers: dict[str, str]) -> dict[str, str]:
    """Add the hub token, plus a User-Agent: Cloudflare rejects Python-urllib's default one (error 1010)."""
    out = {**headers, "User-Agent": "sf-remote-eval/1"}
    return {**out, "Authorization": f"Bearer {HUB_TOKEN}"} if HUB_TOKEN else out


def api_request(hub: str, method: str, path: str, payload: dict[str, Any] | None = None, timeout: int = 60) -> Any:
    url = f"{hub.rstrip('/')}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=_auth(headers), method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code} from {url}: {detail}") from None


def build_code_overlay(root: Path) -> str:
    """Tar+gzip local sf_harness/*.py and bot/*.py so uncommitted edits run on MetaCentrum."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for top in BUNDLE_ROOTS:
            base = root / top
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                tf.add(path, arcname=path.relative_to(root).as_posix())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def pull_run_files(hub: str, run_id: str, runs_dir: Path, *, include_artifact: bool = True) -> None:
    for kind, folder in (("summary", "summary"), ("artifact", "artifacts")):
        if kind == "artifact" and not include_artifact:
            continue
        url = f"{hub.rstrip('/')}/api/runs/{run_id}/{kind}"
        dest = runs_dir / folder / f"{run_id}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=_auth({})), timeout=60) as resp:
                dest.write_bytes(resp.read())
            print(f"Saved {dest}")
        except urllib.error.HTTPError as exc:
            print(f"Warning: could not fetch {kind} for {run_id}: HTTP {exc.code}", file=sys.stderr)


def wait_for_job(hub: str, job_id: str, poll_s: float = 3.0) -> dict[str, Any]:
    last_status = None
    while True:
        job = api_request(hub, "GET", f"/api/jobs/{job_id}")
        status = job["status"]
        if status != last_status:
            print(f"[{job_id[:8]}] status={status} worker={job.get('claimed_by') or '-'}", flush=True)
            last_status = status
        if status in ("done", "failed", "cancelled"):
            return job
        time.sleep(poll_s)


def cmd_status(args: argparse.Namespace) -> int:
    workers = api_request(args.hub, "GET", "/api/workers")["workers"]
    jobs = api_request(args.hub, "GET", f"/api/jobs?limit={args.limit}")["jobs"]
    print("=== WORKERS ===")
    if not workers:
        print("  (no workers registered yet)")
    for w in workers:
        state = "ONLINE" if w["online"] else "OFFLINE"
        print(
            f"  {w['worker_id']:24s} {state:7s} mode={w['mode']:12s} "
            f"cpus={w['ncpus']:2d} slots={w['active_jobs']}/{w['max_parallel']} "
            f"age={w['age_seconds']:.0f}s pbs={w['pbs_job_id'] or '-'}"
        )
    print("\n=== RECENT JOBS ===")
    if not jobs:
        print("  (no jobs)")
    for j in jobs:
        spec = j["spec"]
        desc = (
            f"{spec.get('problem')} {spec.get('strategy')}"
            if j["kind"] == "eval"
            else f"replay end={spec.get('end')} days={spec.get('days')} bots={','.join(spec.get('versions', []))}"
        )
        res = j.get("result") or {}
        extra = ""
        if res.get("run_id"):
            extra = f" run={res['run_id']} mean={res.get('mean_score')}"
        elif res.get("bots_done") is not None:
            extra = f" bots_done={res['bots_done']}"
        elif j.get("error"):
            extra = f" err={j['error'][:60]}"
        print(
            f"  {j['job_id'][:8]} {j['status']:9s} {j['kind']:11s} by={j['submitted_by']:10s} "
            f"{desc}{extra}"
        )
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    params = json.loads(args.params) if args.params else {}
    problem = args.problem
    if not problem:
        problem = "market_full" if args.dataset == "full" else "market_historical"
    env_overrides: dict[str, str] = {}
    if args.start:
        env_overrides["SF_MARKET_EVAL_START"] = args.start
    if args.stop:
        env_overrides["SF_MARKET_EVAL_STOP"] = args.stop
    if args.limit_mw is not None:
        env_overrides["SF_MARKET_EVAL_LIMIT_MW"] = str(args.limit_mw)
    if args.max_orders is not None:
        env_overrides["SF_MARKET_EVAL_MAX_ORDERS"] = str(args.max_orders)
    payload: dict[str, Any] = {
        "kind": "eval",
        "problem": problem,
        "dataset": args.dataset or ("full" if problem in ("market_full", "live_market") else "historical"),
        "strategy": args.strategy,
        "zone": "dev",
        "params": params,
        "baseline": args.baseline,
        "note": args.note,
        "timeout": args.timeout,
        "causality_check": args.causality_check,
        "submitted_by": args.user,
        "env": env_overrides,
    }
    if not args.no_bundle:
        payload["bundle_tar_gz_b64"] = build_code_overlay(REPO_ROOT)

    job = api_request(args.hub, "POST", "/api/jobs", payload)
    job_id = job["job_id"]
    print(f"Submitted eval job {job_id} (bundle={'yes' if job['has_bundle'] else 'no'})")
    if not args.wait:
        return 0

    done = wait_for_job(args.hub, job_id)
    if done.get("stdout"):
        print(done["stdout"], end="" if done["stdout"].endswith("\n") else "\n")
    if done.get("stderr"):
        print(done["stderr"], file=sys.stderr, end="" if done["stderr"].endswith("\n") else "\n")
    run_id = (done.get("result") or {}).get("run_id")
    if run_id and args.pull:
        pull_run_files(args.hub, run_id, REPO_ROOT / "runs", include_artifact=not args.summary_only)
    if done["status"] != "done":
        print(f"Job failed: {done.get('error')}", file=sys.stderr)
        return 1
    return int((done.get("result") or {}).get("exit_code", 0))


def cmd_replay(args: argparse.Namespace) -> int:
    versions = [v.strip() for v in args.bots.split(",") if v.strip()]
    if "oracle" not in versions:
        versions.append("oracle")
    payload: dict[str, Any] = {
        "kind": "live_replay",
        "end": args.end,
        "days": args.days,
        "versions": versions,
        "timeout": args.timeout,
        "update_latest": not args.no_update_latest,
        "submitted_by": args.user,
    }
    if not args.no_bundle:
        payload["bundle_tar_gz_b64"] = build_code_overlay(REPO_ROOT)

    job = api_request(args.hub, "POST", "/api/jobs", payload)
    job_id = job["job_id"]
    print(f"Submitted live_replay job {job_id} (end={args.end}, days={args.days}, bots={','.join(versions)})")
    if not args.wait:
        return 0
    done = wait_for_job(args.hub, job_id)
    if done.get("stdout"):
        print(done["stdout"], end="")
    if done["status"] != "done":
        print(f"Replay failed: {done.get('error')}", file=sys.stderr)
        return 1
    return 0


def cmd_logs(args: argparse.Namespace) -> int:
    job = api_request(args.hub, "GET", f"/api/jobs/{args.job_id}")
    print(json.dumps({k: v for k, v in job.items() if k not in ("stdout", "stderr")}, indent=2))
    if job.get("stdout"):
        print("\n=== STDOUT ===")
        print(job["stdout"])
    if job.get("stderr"):
        print("\n=== STDERR ===")
        print(job["stderr"])
    return 0


def cmd_pull(args: argparse.Namespace) -> int:
    pull_run_files(args.hub, args.run_id, REPO_ROOT / "runs", include_artifact=not args.summary_only)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hub", default=DEFAULT_HUB, help=f"Eval hub URL (default: {DEFAULT_HUB})")
    parser.add_argument("--user", default=getpass.getuser(), help="Submitter label")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_st = sub.add_parser("status", help="Show online MetaCentrum workers and recent jobs")
    p_st.add_argument("--limit", type=int, default=20)
    p_st.set_defaults(func=cmd_status)

    p_ev = sub.add_parser("eval", help="Submit a dev sf-harness eval to MetaCentrum")
    p_ev.add_argument("--dataset", choices=["historical", "full"], default="full",
                      help="Dataset shortcut when --problem is omitted: historical=market_historical, full=market_full (historical + captured live)")
    p_ev.add_argument("--problem", default=None,
                      help="Explicit problem adapter (default derived from --dataset)")
    p_ev.add_argument("--strategy", required=True)
    p_ev.add_argument("--start", default=None, help="Optional YYYY-MM-DD start date (SF_MARKET_EVAL_START)")
    p_ev.add_argument("--stop", default=None, help="Optional YYYY-MM-DD exclusive stop date (SF_MARKET_EVAL_STOP)")
    p_ev.add_argument("--limit-mw", type=float, default=None, help="Optional archive MW cap (SF_MARKET_EVAL_LIMIT_MW)")
    p_ev.add_argument("--max-orders", type=int, default=None, help="Optional archive max orders/side (SF_MARKET_EVAL_MAX_ORDERS)")
    p_ev.add_argument("--params", default=None, help="JSON dict of strategy params")
    p_ev.add_argument("--baseline", default=None)
    p_ev.add_argument("--note", default="")
    p_ev.add_argument("--timeout", type=int, default=600)
    caus = p_ev.add_mutually_exclusive_group()
    caus.add_argument("--no-causality-check", dest="causality_check", action="store_false")
    caus.add_argument("--causality-check", dest="causality_check", action="store_true")
    p_ev.set_defaults(causality_check=None)
    p_ev.add_argument("--no-bundle", action="store_true", help="Do not upload local sf_harness/bot overlay")
    p_ev.add_argument("--wait", action="store_true", help="Wait until finished and print output")
    p_ev.add_argument("--pull", action="store_true", help="Download summary+artifact into local runs/ after --wait")
    p_ev.add_argument("--summary-only", action="store_true")
    p_ev.set_defaults(func=cmd_eval)

    p_rp = sub.add_parser("replay", help="Submit a parallel live_market replay to MetaCentrum")
    p_rp.add_argument("--end", required=True, help="End delivery day YYYY-MM-DD")
    p_rp.add_argument("--days", type=int, default=7)
    p_rp.add_argument("--bots", required=True, help="Comma-separated bot versions, e.g. v2,v2rb,v3,v4")
    p_rp.add_argument("--timeout", type=int, default=180)
    p_rp.add_argument("--no-bundle", action="store_true")
    p_rp.add_argument("--no-update-latest", action="store_true")
    p_rp.add_argument("--wait", action="store_true")
    p_rp.set_defaults(func=cmd_replay)

    p_lg = sub.add_parser("logs", help="Show job metadata and stdout/stderr")
    p_lg.add_argument("job_id")
    p_lg.set_defaults(func=cmd_logs)

    p_pl = sub.add_parser("pull", help="Download a run's summary+artifact from VM into local runs/")
    p_pl.add_argument("run_id")
    p_pl.add_argument("--summary-only", action="store_true")
    p_pl.set_defaults(func=cmd_pull)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
