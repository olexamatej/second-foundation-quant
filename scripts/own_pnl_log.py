"""Logs our team's released PnL for the dashboard page `pnl.html` (works through the scoreboard freeze).

  systemd-run --user --unit=sf-own-pnl -p EnvironmentFile=$PWD/.env .venv/bin/python -u scripts/own_pnl_log.py

On start it backfills our cumulative PnL per settled round from the public scoreboard into
runs/live/own_pnl_board.json. Then it polls GET api/game/score every 30 s (one light call, the
live bot keeps the rate-limit headroom) and appends a row to runs/live/own_pnl.jsonl whenever
the simulated day advances. Needs SF_HACKATHON_API_KEY; the key never leaves this process.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))

from sf_hackathon_client import GameClient  # noqa: E402

BASE = "https://hackathon.ana.secfo.dev"
LIVE = ROOT / "runs" / "live"
BOARD, LOG = LIVE / "own_pnl_board.json", LIVE / "own_pnl.jsonl"
POLL_S = 30.0


def backfill(team_id: str) -> None:
    """Cumulative PnL per settled round from the public scoreboard (frozen after 07:00 CET)."""
    with urllib.request.urlopen(f"{BASE}/screen/data", timeout=15) as r:
        rounds = json.load(r)["pnl"]["rounds"]
    settled = [x for x in rounds if x.get("cash") and any(v is not None for v in x["cash"].values())][:-1]
    total, rows = 0.0, []
    for x in settled:
        total += x["cash"].get(team_id) or 0.0
        rows.append({"day": x["delivery_day"], "pnl": round(total, 2)})
    BOARD.write_text(json.dumps(rows))


def main() -> None:
    LIVE.mkdir(parents=True, exist_ok=True)
    client = GameClient(BASE, os.environ["SF_HACKATHON_API_KEY"], timeout=5.0)
    last_day = None
    while True:
        try:
            s = client.get_score()
            if last_day is None:
                try:
                    backfill(str(s["team_id"]))
                except Exception as e:  # the page still works from the score log alone
                    print("backfill failed:", type(e).__name__, flush=True)
            day = str(s["as_of_simulated_at"])[:10]
            if day != last_day:
                row = {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "day": day,
                       "pnl": round(float(s["released_pnl_eur"]), 2), "rank": s.get("rank"),
                       "frozen_at": str(s["frozen_at"]) if s.get("frozen_at") else None}
                with LOG.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                last_day = day
        except Exception as e:
            print("poll error:", type(e).__name__, str(e)[:120], flush=True)
        time.sleep(POLL_S)


if __name__ == "__main__":
    main()
