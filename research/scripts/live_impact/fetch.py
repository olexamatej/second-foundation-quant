"""GET-only fetch of live released data for the realised-impact test.

Writes research/scripts/live_impact/cache/{curves_<day>.json, data_<from>.json}.
Never calls any write endpoint.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kit"))
from sf_hackathon_client import GameClient  # noqa: E402

URL = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
CACHE = Path(__file__).parent / "cache"


def main() -> None:
    CACHE.mkdir(exist_ok=True)
    with GameClient(URL, os.environ["SF_HACKATHON_API_KEY"], timeout=20.0, max_retries=3) as c:
        st = c.get_game_status()
        (CACHE / "status.json").write_text(json.dumps(st, default=str))
        start = date(2025, 1, 1)
        d = start
        last_avail = None
        while True:
            fn = CACHE / f"curves_{d}.json"
            if fn.exists() and json.loads(fn.read_text())["days"][0].get("available"):
                last_avail = d
                d += timedelta(days=1)
                continue
            cv = c.get_day_ahead_curves(delivery_from=d, delivery_to=d + timedelta(days=1))
            days = cv.get("days") or []
            if not days or not days[0].get("available") or not cv.get("products"):
                print("curves not available for", d)
                break
            fn.write_text(json.dumps(cv, default=str))
            print("curves", d, len(cv["products"]))
            last_avail = d
            d += timedelta(days=1)
            time.sleep(0.3)
        d = start
        while last_avail and d <= last_avail:
            to = min(d + timedelta(days=3), last_avail + timedelta(days=1))
            fn = CACHE / f"data_{d}.json"
            if fn.exists():
                old = json.loads(fn.read_text())
                if len(old.get("market", [])) == 72 and all(m.get("realised_available") for m in old["market"]):
                    d = to
                    continue
            rd = c.get_round_data(delivery_from=d, delivery_to=to)
            (CACHE / f"data_{d}.json").write_text(json.dumps(rd, default=str))
            print("data", d, to, len(rd.get("market", [])))
            d = to
            time.sleep(0.3)


if __name__ == "__main__":
    main()
