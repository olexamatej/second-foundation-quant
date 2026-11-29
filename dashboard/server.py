"""Strategy Lab: market history, harness runs, and offline live replays.

Serves web/dist and /api on one localhost port.
Zone rule, enforced here so the data never reaches the browser:
  dev     -> summary + per-period detail
  select  -> summary row only (no period scores)
  holdout -> nothing
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import mimetypes
import os
import sys
from datetime import date, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, unquote, urlparse
from uuid import UUID

REPO = Path(__file__).resolve().parents[1]
if __package__:
    from .agent_api import catalog, oracle_gap
    from .day_analysis import live_day_analysis
    from .eval_jobs import cancel_eval_job, get_eval_job, hub_status, submit_eval_job
    from .market import delivery_date, find_history, indexed_market, market_days, market_range
    from .oracle_parts import oracle_parts_payload
    from .replay import ReplayJobs
    from .rounds import round_context, round_execution, rounds_for_day
    from .weather import weather_range
    from .teams_analysis import teams_day_detail, teams_overview
else:
    sys.path.insert(0, str(REPO))
    from agent_api import catalog, oracle_gap
    from day_analysis import live_day_analysis
    from eval_jobs import cancel_eval_job, get_eval_job, hub_status, submit_eval_job
    from market import delivery_date, find_history, indexed_market, market_days, market_range
    from oracle_parts import oracle_parts_payload
    from replay import ReplayJobs
    from rounds import round_context, round_execution, rounds_for_day
    from weather import weather_range
    from teams_analysis import teams_day_detail, teams_overview

DIST = Path(__file__).resolve().parent / "web" / "dist"
VISIBLE_ZONES = ("dev", "select")
# Per-period fields that must not leave the server for non-dev runs.
PERIOD_FIELDS = ("period_ids", "period_scores")
MAX_MARKET_RANGE_DAYS = 1500
# Whole-history market ranges run to megabytes; compress anything bigger than a small payload.
GZIP_MIN_BYTES = 64 * 1024


def json_finite(value):
    """Historical scorecards can contain Pandas NaN for missing measurements."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: json_finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_finite(item) for item in value]
    return value


def default_runs_dir() -> Path:
    """Same anchor as sf_harness.core.harness_home(): SF_HARNESS_HOME, else this repo."""
    env = os.environ.get("SF_HARNESS_HOME")
    return (Path(env).expanduser().resolve() if env else REPO) / "runs"


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def summary_row(summary: dict) -> dict:
    """A summary without per-period arrays (safe for any visible zone)."""
    return {k: v for k, v in summary.items() if k not in PERIOD_FIELDS}


def list_runs(runs_dir: Path) -> list[dict]:
    """Saved runs (summary) plus failed attempts from the ledger, holdout excluded."""
    rows: list[dict] = []
    seen: set[str] = set()
    for path in sorted((runs_dir / "summary").glob("*.json")):
        summary = read_json(path)
        if not summary or summary.get("zone") not in VISIBLE_ZONES:
            continue
        rows.append({**summary_row(summary), "status": "ok"})
        seen.add(summary.get("run_id", ""))
    ledger = runs_dir / "ledger.jsonl"
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("status") == "ok" or rec.get("zone") not in VISIBLE_ZONES or rec.get("run_id") in seen:
                continue
            rows.append(summary_row(rec))
            seen.add(rec.get("run_id", ""))
    return rows


def market_bots_dir(runs_dir: Path) -> Path:
    return runs_dir / "market_bots"


def list_market_bots(runs_dir: Path) -> list[dict]:
    """List pre-evaluated bots saved under runs/market_bots/*.json."""
    bots_dir = market_bots_dir(runs_dir)
    if not bots_dir.is_dir():
        return []
    items: list[dict] = []
    for path in sorted(bots_dir.glob("*.json")):
        payload = read_json(path)
        if not payload:
            continue
        name = payload.get("name")
        hours = payload.get("hours")
        if not isinstance(name, str) or not name.strip() or not isinstance(hours, list) or not hours:
            continue
        items.append({"id": path.stem, "name": name.strip(), "hours_count": len(hours)})
    return items


def read_market_bot_range(runs_dir: Path, start: str, stop: str) -> list[dict]:
    """Return pre-evaluated bots filtered to delivery_utc in [start, stop)."""
    bots_dir = market_bots_dir(runs_dir)
    if not bots_dir.is_dir():
        return []
    items: list[dict] = []
    for path in sorted(bots_dir.glob("*.json")):
        payload = read_json(path)
        if not payload:
            continue
        name = payload.get("name")
        hours = payload.get("hours")
        if not isinstance(name, str) or not name.strip() or not isinstance(hours, list):
            continue
        window = [
            row for row in hours
            if isinstance(row, dict)
            and isinstance(row.get("delivery_utc"), str)
            and start <= row["delivery_utc"][:10] < stop
        ]
        items.append({"id": path.stem, "name": name.strip(), "hours": window})
    return items


def run_detail(runs_dir: Path, run_id: str) -> tuple[HTTPStatus, dict]:
    """Per-period detail for a dev run only."""
    if "/" in run_id or ".." in run_id:
        return HTTPStatus.BAD_REQUEST, {"error": "Invalid run id"}
    summary = read_json(runs_dir / "summary" / f"{run_id}.json")
    if summary is None or summary.get("zone") not in VISIBLE_ZONES:  # holdout: as if absent
        return HTTPStatus.NOT_FOUND, {"error": "Unknown run"}
    if summary.get("zone") != "dev":
        return HTTPStatus.FORBIDDEN, {"error": "Per-period detail is shown for dev runs only"}
    artifact = read_json(runs_dir / "artifacts" / f"{run_id}.json") or {}
    period_ids = summary.get("period_ids") or artifact.get("period_ids") or []
    regimes = artifact.get("regimes")
    return HTTPStatus.OK, {
        "summary": {**summary_row(summary), "status": "ok"},
        "period_ids": period_ids,
        "period_scores": summary.get("period_scores") or artifact.get("period_scores") or [],
        "regimes": regimes if regimes and len(regimes) == len(period_ids) else None,
    }


class Handler(BaseHTTPRequestHandler):
    runs_dir: Path
    history_dirs: tuple[Path, ...]
    market_db: Path
    replays = ReplayJobs()
    server_version = "strategy-lab/1"

    @property
    def replay_dir(self):
        return self.runs_dir / "live" / "dashboard-replays"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, payload, status=HTTPStatus.OK):
        try:
            body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode()
        except ValueError:
            body = json.dumps(json_finite(payload), separators=(",", ":"), allow_nan=False).encode()
        compress = len(body) >= GZIP_MIN_BYTES and "gzip" in self.headers.get("Accept-Encoding", "")
        if compress:
            body = gzip.compress(body, compresslevel=5)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Vary", "Accept-Encoding")
        if compress:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path: str):
        relative = unquote(path).lstrip("/") or "index.html"
        target = (DIST / relative).resolve()
        if not target.is_relative_to(DIST.resolve()) or not target.is_file():
            target = DIST / "index.html"
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Frontend not built: run npm run build in dashboard/web")
            return
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream")
        self.send_header("Cache-Control", "public, max-age=31536000, immutable" if "/assets/" in path else "no-cache")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        parts = [unquote(p) for p in path.split("/") if p]
        if parts == ["api", "eval-jobs"]:
            if self.headers.get_content_type() != "application/json":
                return self.send_json({"error": "Expected JSON"}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 12 * 1024 * 1024:
                    raise ValueError("Payload size out of bounds (1 B .. 12 MiB)")
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError("Expected JSON object")
                job = submit_eval_job(body)
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except RuntimeError as error:
                return self.send_json({"error": str(error)}, HTTPStatus.BAD_GATEWAY)
            return self.send_json(job, HTTPStatus.ACCEPTED)
        if len(parts) == 4 and parts[:2] == ["api", "eval-jobs"] and parts[3] == "cancel":
            try:
                job = cancel_eval_job(parts[2])
            except ValueError as error:
                return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            except RuntimeError as error:
                return self.send_json({"error": str(error)}, HTTPStatus.BAD_GATEWAY)
            return self.send_json(job)
        if path not in ("/api/market/replay", "/api/market/replay/settings"):
            return self.send_json({"error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)
        if self.headers.get_content_type() != "application/json":
            return self.send_json({"error": "Expected JSON"}, HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 1024:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if path.endswith("/settings"):
                return self.send_json(
                    self.replays.configure(self.replay_dir, body["auto"], body["selected"], body.get("runner"))
                )
            count = body["days"]
            end = delivery_date(body["end"])
            runner = body.get("runner")
            if type(count) is not int or not 1 <= count <= 30:
                raise ValueError
            if runner is not None and runner not in ("auto", "remote", "local"):
                raise ValueError
            end - timedelta(days=count - 1)
            end + timedelta(days=1)
        except (KeyError, TypeError, ValueError, OverflowError):
            return self.send_json({"error": "Neplatný výběr botů nebo období."}, HTTPStatus.BAD_REQUEST)
        except OSError as error:
            print(f"Could not save replay settings: {error}", file=sys.stderr)
            return self.send_json({"error": "Nastavení se nepodařilo uložit."}, HTTPStatus.INTERNAL_SERVER_ERROR)
        try:
            history = find_history(self.history_dirs)
            if history is None or not self.market_db.is_file():
                return self.send_json({"error": "Chybí živý index nebo historický archiv."}, HTTPStatus.CONFLICT)
            # Bot models load their training data from the repository's history mount.
            job, started = self.replays.start(self.replay_dir, history, self.market_db, str(end), count, runner=runner)
        except RuntimeError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.CONFLICT)
        except (OSError, ValueError) as error:
            print(f"Could not start replay: {error}", file=sys.stderr)
            return self.send_json({"error": "Výpočet se nepodařilo spustit."}, HTTPStatus.INTERNAL_SERVER_ERROR)
        return self.send_json({"job": job, "started": started}, HTTPStatus.ACCEPTED)

    def do_GET(self):
        url = urlparse(self.path)
        parts = [unquote(p) for p in url.path.split("/") if p]
        try:
            if parts[:1] != ["api"]:
                if parts[:1] == ["teams"]:
                    day_suffix = f"/{parts[1]}" if len(parts) >= 2 else ""
                    prefix = "../" * (len(parts) - (0 if url.path.endswith("/") else 1))
                    location = f"{prefix or './'}#/teams{day_suffix}"
                    self.send_response(HTTPStatus.FOUND)
                    self.send_header("Location", location)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                return self.send_static(url.path)
            if parts == ["api", "agent", "v1"]:
                return self.send_json(catalog())
            if parts == ["api", "agent", "v1", "oracle-gap"]:
                return self.send_oracle_gap(url.query)
            if parts[:4] == ["api", "agent", "v1", "rounds"]:
                return self.send_rounds(parts[4:], url.query)
            if parts == ["api", "runs"]:
                return self.send_json({"runs": list_runs(self.runs_dir)})
            if parts == ["api", "eval-jobs"]:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=1)
                    raw_limit = (params.get("limit") or ["30"])[0]
                    limit = int(raw_limit)
                    if not 1 <= limit <= 100:
                        raise ValueError
                except ValueError:
                    return self.send_json({"error": "Expected limit=1..100"}, HTTPStatus.BAD_REQUEST)
                return self.send_json(hub_status(limit=limit))
            if len(parts) == 3 and parts[:2] == ["api", "eval-jobs"]:
                try:
                    return self.send_json(get_eval_job(parts[2]))
                except ValueError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
                except RuntimeError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.BAD_GATEWAY)
            if len(parts) == 3 and parts[1] == "runs":
                status, payload = run_detail(self.runs_dir, parts[2])
                return self.send_json(payload, status)
            if parts == ["api", "market", "replay", "settings"]:
                return self.send_json(self.replays.settings(self.replay_dir))
            if len(parts) == 4 and parts[:3] == ["api", "market", "replay"]:
                status = self.replays.status(self.replay_dir, parts[3])
                if status is None:
                    return self.send_json({"error": "Výpočet nebyl nalezen."}, HTTPStatus.NOT_FOUND)
                return self.send_json(status)
            agent_teams = parts == ["api", "agent", "v1", "teams"]
            if parts == ["api", "teams", "overview"] or agent_teams:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=3)
                    if agent_teams and (params.keys() - {"end", "days"} or any(len(v) != 1 for v in params.values())):
                        raise ValueError
                    span = (params.get("days") or ["7"])[0]
                    if span not in ("1", "7", "14", "30", "all", "r2"):
                        raise ValueError("days must be 1, 7, 14, 30, r2, or all")
                    end_raw = (params.get("end") or [""])[0].strip()
                    end_day = str(delivery_date(end_raw)) if end_raw else None
                except ValueError:
                    return self.send_json(
                        {"error": "Expected days=1|7|14|30|all and optional end=YYYY-MM-DD"},
                        HTTPStatus.BAD_REQUEST,
                    )
                try:
                    return self.send_json(teams_overview(
                        self.market_db, span=span, end_day=end_day, include_daily_pnl=agent_teams,
                    ))
                except KeyError as error:
                    if not agent_teams or error.args != (end_day,):
                        raise
                    return self.send_json({"error": "End date is not in the leaderboard"}, HTTPStatus.NOT_FOUND)
                except RuntimeError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.BAD_GATEWAY)
            if parts == ["api", "teams", "day"]:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=1)
                    day_raw = (params.get("day") or [""])[0].strip()
                    day_str = str(delivery_date(day_raw)) if day_raw else None
                except ValueError:
                    return self.send_json({"error": "Expected optional day=YYYY-MM-DD"}, HTTPStatus.BAD_REQUEST)
                try:
                    return self.send_json(teams_day_detail(self.market_db, day=day_str))
                except KeyError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.NOT_FOUND)
                except RuntimeError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.BAD_GATEWAY)
            if parts == ["api", "oracle", "parts"]:
                try:
                    return self.send_json(oracle_parts_payload(self.runs_dir, self.market_db, query=url.query))
                except ValueError as error:
                    return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
            if parts == ["api", "market", "days"]:
                archived = market_days(self.history_dirs)
                live = indexed_market(self.market_db)
                live_days = [day for day, _, _ in live]
                return self.send_json({
                    "days": sorted(set(archived).union(live_days)),
                    "archive_days": list(archived),
                    "live_days": live_days,
                    "live_strategies": {day: strategy for day, strategy, _ in live if strategy},
                    "latest_settled": next((day for day, _, complete in reversed(live) if complete), None),
                    "eval_bots": list_market_bots(self.runs_dir),
                })
            if parts == ["api", "market", "analysis"]:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=1)
                    [value] = params["day"] if params else [None]
                    day = delivery_date(value) if value is not None else None
                    if day == date.max:
                        raise ValueError
                except (KeyError, ValueError):
                    return self.send_json({"error": "Expected day=YYYY-MM-DD"}, HTTPStatus.BAD_REQUEST)
                analysis = live_day_analysis(self.market_db, day, self.replay_dir)
                if analysis is None:
                    return self.send_json({"error": "Pro tento den nejsou dostupná živá data."}, HTTPStatus.NOT_FOUND)
                return self.send_json(analysis)
            if parts == ["api", "market", "range"]:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=3)
                    [source], [end], [days] = (params[key] for key in ("source", "end", "days"))
                    if source not in ("live", "archive") or not days.isascii() or not days.isdecimal() or len(days) > 4:
                        raise ValueError
                    count = int(days)
                    # Large enough for the whole archive, so the page can show every day at once.
                    if not 1 <= count <= MAX_MARKET_RANGE_DAYS:
                        raise ValueError
                    end_date = delivery_date(end)
                    start = end_date - timedelta(days=count - 1)
                    stop = end_date + timedelta(days=1)
                except (KeyError, ValueError, OverflowError):
                    return self.send_json(
                        {"error": f"Expected source=live|archive, end=YYYY-MM-DD and days=1..{MAX_MARKET_RANGE_DAYS}"},
                        HTTPStatus.BAD_REQUEST,
                    )
                payload = market_range(self.market_db, self.history_dirs, source, start, stop)
                payload["eval_bots"] = read_market_bot_range(self.runs_dir, start.isoformat(), stop.isoformat())
                return self.send_json(payload)
            if parts == ["api", "weather"]:
                try:
                    params = parse_qs(url.query, keep_blank_values=True, max_num_fields=3)
                    [source], [end], [days] = (params[key] for key in ("source", "end", "days"))
                    if source not in ("live", "archive") or not days.isascii() or not days.isdecimal() or len(days) > 2:
                        raise ValueError
                    count = int(days)
                    if not 1 <= count <= 60:
                        raise ValueError
                    end_date = delivery_date(end)
                    start = end_date - timedelta(days=count - 1)
                    stop = end_date + timedelta(days=1)
                except (KeyError, ValueError, OverflowError):
                    return self.send_json(
                        {"error": "Expected source=live|archive, end=YYYY-MM-DD and days=1..60"},
                        HTTPStatus.BAD_REQUEST,
                    )
                return self.send_json(weather_range(self.market_db, self.history_dirs, source, start, stop))
            if len(parts) == 4 and parts[:3] == ["api", "market", "days"]:
                day = parts[3]
                try:
                    start = delivery_date(day)
                    stop = start + timedelta(days=1)
                except (ValueError, OverflowError):
                    return self.send_json({"error": "Unknown delivery day"}, HTTPStatus.NOT_FOUND)
                rows = indexed_market(self.market_db, (start, stop), with_team=True, with_oracle=True)
                if rows:
                    return self.send_json({"day": day, "rows": rows, "source": "live"})
                rng = market_range(self.market_db, self.history_dirs, "archive", start, stop)
                rows = rng["days"][0]["rows"] if rng["days"] else []
                if not rows:
                    return self.send_json({"error": "Unknown delivery day"}, HTTPStatus.NOT_FOUND)
                return self.send_json({"day": day, "rows": rows, "source": "archive"})
            return self.send_json({"error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as error:  # report, never crash the server
            print(f"error serving {self.path}: {error!r}", file=sys.stderr)
            return self.send_json({"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def send_rounds(self, tail: list[str], query: str):
        if not tail:
            try:
                [raw_day] = parse_qs(query, keep_blank_values=True, max_num_fields=1)["day"]
                day = str(delivery_date(raw_day))
            except (KeyError, ValueError):
                return self.send_json({"error": "Expected day=YYYY-MM-DD"}, HTTPStatus.BAD_REQUEST)
            return self.send_json(rounds_for_day(self.market_db, day))
        if len(tail) > 1 and tail[1:] != ["execution"]:
            return self.send_json({"error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)
        try:
            round_id = str(UUID(tail[0]))
        except ValueError:
            return self.send_json({"error": "Expected a round UUID"}, HTTPStatus.BAD_REQUEST)
        fetch = round_execution if len(tail) == 2 else round_context
        payload = fetch(self.market_db, self.runs_dir / "live", round_id)
        if payload is None:
            return self.send_json({"error": "Unknown indexed round"}, HTTPStatus.NOT_FOUND)
        return self.send_json(payload)

    def send_oracle_gap(self, query: str):
        try:
            params = parse_qs(query, keep_blank_values=True, max_num_fields=2)
            if params.keys() - {"days", "end"}:
                raise ValueError
            [days] = params.get("days", ["7"])
            if not days.isascii() or not days.isdecimal() or len(days) > 2 or not 1 <= int(days) <= 30:
                raise ValueError
            [end] = params.get("end", [None])
            if end is None:
                live = indexed_market(self.market_db)
                end = next((day for day, _, complete in reversed(live) if complete), None)
                if end is None:
                    return self.send_json({"error": "No complete indexed delivery day"}, HTTPStatus.NOT_FOUND)
            end_date = delivery_date(end)
            start = end_date - timedelta(days=int(days) - 1)
            stop = end_date + timedelta(days=1)
        except (ValueError, OverflowError):
            return self.send_json({"error": "Expected days=1..30 and optional end=YYYY-MM-DD"}, HTTPStatus.BAD_REQUEST)
        return self.send_json(oracle_gap(self.market_db, start, stop))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs-dir", type=Path, default=None, help="runs/ directory (default: harness home)")
    parser.add_argument("--history-dir", type=Path, help="Extracted history archive or its parent directory")
    parser.add_argument(
        "--market-db", type=Path,
        default=os.environ.get("SF_MARKET_DB") or REPO / "data" / "market_index" / "live.sqlite3",
        help="Live market index (default: SF_MARKET_DB or data/market_index/live.sqlite3)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    Handler.runs_dir = (args.runs_dir or default_runs_dir()).resolve()
    Handler.market_db = args.market_db.expanduser().absolute()
    Handler.history_dirs = (
        (args.history_dir.expanduser().resolve(),)
        if args.history_dir is not None
        else (REPO / "data" / "history", REPO / "data", REPO / "history", REPO / "kit" / "history")
    )
    Thread(
        target=Handler.replays.schedule,
        args=(Handler.runs_dir / "live" / "dashboard-replays", Handler.history_dirs, Handler.market_db),
        daemon=True,
    ).start()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Strategy Lab on http://{args.host}:{args.port}  (runs: {Handler.runs_dir})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
