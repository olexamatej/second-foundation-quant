"""Strategy Lab bridge to the VM Eval Hub (MetaCentrum remote dev evals)."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import tarfile
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any

from sf_harness.strategies.live_bots import BOT_VERSIONS, bot_label

REPO = Path(__file__).resolve().parents[1]
JOB_ID_RE = re.compile(r"^[0-9a-f]{32}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

DATASETS = {
    "historical": {
        "id": "historical",
        "problem": "market_historical",
        "label": "Historical archive",
        "description": "Original history archive only (complete settled days).",
    },
    "full": {
        "id": "full",
        "problem": "market_full",
        "label": "Historical + Live",
        "description": "History archive plus all captured settled live rounds from live.sqlite3.",
    },
}

ALLOWED_PROBLEMS = ("market_historical", "market_full", "wind_tail_archive")


def eval_hub_url() -> str | None:
    url = os.environ.get("SF_EVAL_HUB_URL", "").strip().rstrip("/")
    return url or None


@lru_cache(maxsize=1)
def _code_bundle_b64() -> str:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for top in ("sf_harness", "bot", "kit/sf_hackathon_client"):
            base = REPO / top
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                tf.add(path, arcname=path.relative_to(REPO).as_posix())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _hub_request(method: str, path: str, payload: dict[str, Any] | None = None, timeout: int = 20) -> Any:
    hub = eval_hub_url()
    if not hub:
        raise RuntimeError("Eval Hub není v tomto prostředí nakonfigurován (chybí SF_EVAL_HUB_URL).")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(f"{hub}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("error") or raw
        except ValueError:
            detail = raw or exc.reason
        raise ValueError(f"Eval Hub HTTP {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Eval Hub je nedostupný: {exc}") from None


def strategy_options() -> list[dict[str, str]]:
    items = [
        {
            "spec": f"sf_harness.strategies.live_bots:{ver}",
            "id": ver,
            "label": bot_label(ver),
        }
        for ver in BOT_VERSIONS
    ]
    items.append({"spec": "sf_harness.strategies.live_bots:oracle", "id": "oracle", "label": "Oracle"})
    return items


def hub_status(limit: int = 30) -> dict[str, Any]:
    limit = max(1, min(int(limit), 100))
    hub = eval_hub_url()
    base: dict[str, Any] = {
        "configured": bool(hub),
        "online": False,
        "workers": [],
        "jobs": [],
        "datasets": list(DATASETS.values()),
        "strategies": strategy_options(),
        "problems": list(ALLOWED_PROBLEMS),
    }
    if not hub:
        return base
    try:
        workers_resp = _hub_request("GET", "/api/workers", timeout=6)
        jobs_resp = _hub_request("GET", f"/api/jobs?limit={limit}", timeout=6)
    except (RuntimeError, ValueError) as exc:
        base["error"] = str(exc)
        return base
    workers = workers_resp.get("workers") or []
    jobs = [j for j in (jobs_resp.get("jobs") or []) if j.get("kind") == "eval"]
    base["workers"] = workers
    base["jobs"] = jobs
    base["online"] = any(bool(w.get("online")) and int(w.get("max_parallel") or 0) > 0 for w in workers)
    return base


def get_eval_job(job_id: str) -> dict[str, Any]:
    if not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("Invalid job_id")
    return _hub_request("GET", f"/api/jobs/{job_id}", timeout=10)


def cancel_eval_job(job_id: str) -> dict[str, Any]:
    if not JOB_ID_RE.fullmatch(job_id):
        raise ValueError("Invalid job_id")
    return _hub_request("POST", f"/api/jobs/{job_id}/cancel", {}, timeout=10)


def submit_eval_job(body: dict[str, Any]) -> dict[str, Any]:
    dataset_raw = str(body.get("dataset") or "").strip().lower()
    problem_raw = str(body.get("problem") or "").strip()

    if dataset_raw:
        if dataset_raw not in DATASETS:
            raise ValueError("dataset must be 'historical' or 'full'")
        dataset = dataset_raw
        problem = problem_raw or DATASETS[dataset]["problem"]
    elif problem_raw:
        problem = problem_raw
        dataset = "full" if problem in ("market_full", "live_market") else "historical"
    else:
        dataset = "full"
        problem = DATASETS["full"]["problem"]

    if problem not in ALLOWED_PROBLEMS:
        raise ValueError(f"Unsupported problem '{problem}'. Allowed: {', '.join(ALLOWED_PROBLEMS)}")

    strategy = str(body.get("strategy") or "").strip()
    if not strategy:
        raise ValueError("strategy is required")
    if ":" not in strategy and strategy in (*BOT_VERSIONS, "oracle"):
        strategy = f"sf_harness.strategies.live_bots:{strategy}"

    params = body.get("params") or {}
    if isinstance(params, str):
        params = json.loads(params) if params.strip() else {}
    if not isinstance(params, dict):
        raise ValueError("params must be a JSON object")

    timeout_s = int(body.get("timeout", 600))
    if not 10 <= timeout_s <= 3600:
        raise ValueError("timeout must be between 10 and 3600 seconds")

    env_overrides: dict[str, str] = {}
    if isinstance(body.get("env"), dict):
        for k, v in body["env"].items():
            if not isinstance(k, str) or not re.fullmatch(r"SF_[A-Z0-9_]{1,64}", k):
                raise ValueError(f"Invalid env key: {k!r}")
            env_overrides[k] = str(v)[:256]

    for field, env_key in (("start", "SF_MARKET_EVAL_START"), ("stop", "SF_MARKET_EVAL_STOP")):
        val = str(body.get(field) or "").strip()
        if val:
            if not DATE_RE.fullmatch(val):
                raise ValueError(f"{field} must be YYYY-MM-DD")
            env_overrides[env_key] = val

    if body.get("limit_mw") not in (None, ""):
        limit_mw = float(body["limit_mw"])
        if not 1.0 <= limit_mw <= 500.0:
            raise ValueError("limit_mw must be between 1 and 500")
        env_overrides["SF_MARKET_EVAL_LIMIT_MW"] = str(limit_mw)

    if body.get("max_orders") not in (None, ""):
        max_orders = int(body["max_orders"])
        if not 1 <= max_orders <= 50:
            raise ValueError("max_orders must be between 1 and 50")
        env_overrides["SF_MARKET_EVAL_MAX_ORDERS"] = str(max_orders)

    payload: dict[str, Any] = {
        "kind": "eval",
        "problem": problem,
        "dataset": dataset,
        "strategy": strategy,
        "zone": "dev",
        "params": params,
        "baseline": (str(body.get("baseline") or "").strip() or None),
        "note": str(body.get("note") or "").strip()[:300],
        "timeout": timeout_s,
        "causality_check": body.get("causality_check"),
        "submitted_by": str(body.get("submitted_by") or "dashboard").strip()[:64] or "dashboard",
        "env": env_overrides,
    }
    if body.get("bundle_tar_gz_b64"):
        payload["bundle_tar_gz_b64"] = body["bundle_tar_gz_b64"]
    elif body.get("include_bundle", True):
        payload["bundle_tar_gz_b64"] = _code_bundle_b64()

    return _hub_request("POST", "/api/jobs", payload, timeout=30)
