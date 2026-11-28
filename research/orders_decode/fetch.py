"""GET-only: fetch released live DA curves (with all teams' orders) + team-day PnL for the decoder.

Curves  -> data/orders_decode/curves/curves_<day>.json   (game API, GET /api/game/day-ahead-curves)
Teams   -> data/orders_decode/teams/teams_<day>.json     (Strategy Lab dashboard over WireGuard, no key)
Reuses research/scripts/live_impact/cache/curves_<day>.json when present. Never calls a write endpoint.
Usage: SF_HACKATHON_API_KEY=... uv run python -I research/orders_decode/fetch.py [--from D] [--to D]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "orders_decode"
OLD = ROOT / "research" / "scripts" / "live_impact" / "cache"
DASH = os.environ.get("SF_DASH", "http://10.77.42.1/dashboard")
URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")


def curves_path(day: str) -> Path | None:
    for p in (OUT / "curves" / f"curves_{day}.json", OLD / f"curves_{day}.json"):
        if p.exists():
            return p
    return None


def teams_path(day: str) -> Path:
    return OUT / "teams" / f"teams_{day}.json"


def get_json(url: str, timeout: float = 60) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as r:  # GET only
        return json.loads(r.read())


def fetch_teams(day: str, force: bool = False) -> dict:
    p = teams_path(day)
    if p.exists() and not force:
        j = json.loads(p.read_text())
        if j.get("complete"):
            return j
    j = get_json(f"{DASH}/api/teams/day?day={day}")
    j.pop("available_days", None)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(j))
    return j


def fetch_curves(days: list[str]) -> None:
    sys.path.insert(0, str(ROOT / "kit"))
    from sf_hackathon_client import GameClient  # noqa: E402
    (OUT / "curves").mkdir(parents=True, exist_ok=True)
    with GameClient(URL, os.environ["SF_HACKATHON_API_KEY"], timeout=30.0, max_retries=3) as c:
        for d in days:
            if curves_path(d):
                continue
            dd = date.fromisoformat(d)
            cv = c.get_day_ahead_curves(delivery_from=dd, delivery_to=dd + timedelta(days=1))
            if not (cv.get("days") or [{}])[0].get("available") or not cv.get("products"):
                print("curves not available", d)
                break
            (OUT / "curves" / f"curves_{d}.json").write_text(json.dumps(cv, default=str))
            print("curves", d, len(cv["products"]))
            time.sleep(0.3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="frm", default="2025-01-01")
    ap.add_argument("--to", default=None)
    ap.add_argument("--no-curves", action="store_true")
    a = ap.parse_args()
    days_all = get_json(f"{DASH}/api/teams/day?day={a.frm}")["available_days"]
    days = [d for d in days_all if d >= a.frm and (a.to is None or d <= a.to)]
    for d in days:
        j = fetch_teams(d)
        if not j.get("complete"):
            print("teams incomplete", d)
    if not a.no_curves:
        fetch_curves([d for d in days if json.loads(teams_path(d).read_text()).get("complete")])


if __name__ == "__main__":
    main()
