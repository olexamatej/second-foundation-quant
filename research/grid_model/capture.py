"""Retrieve only the official supplemental feeds needed by the component replay."""
import argparse
from datetime import date, timedelta
import gzip
import json
import os
from pathlib import Path
import time

from sf_hackathon_client import GameClient

START = date(2025, 7, 31)
STOP = date(2026, 8, 28)
DAY = timedelta(days=1)


def capture(dest):
    dest.mkdir(parents=True, exist_ok=True)
    with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"),
                    os.environ["SF_HACKATHON_API_KEY"], timeout=60, max_retries=6) as client:
        def fetch(label, start, stop, method, fields):
            path = dest / f"{start}-{label}.json.gz"
            if path.exists():
                return
            result = method(delivery_from=start, delivery_to=stop)
            if str(result["game_id"]) != "652d07ba-9d1d-4f63-80e6-b2dd3c6cd9de" or result.get("history_revision", 0) != 0:
                raise ValueError("Game or revision differs from the pinned original briefs")
            payload = {k: result[k] for k in ("game_id", "history_revision", "data_version", "days", *fields) if k in result}
            pending = path.with_suffix(".part")
            pending.write_bytes(gzip.compress(json.dumps(payload, default=str, allow_nan=False).encode(), compresslevel=1))
            pending.replace(path)
            time.sleep(0.55)  # leave headroom under the team's shared market-data quota

        day = START
        while day < STOP:
            end = min(day + 3 * DAY, STOP)
            fetch("truth", day, end, client.get_round_data, ["realised_fundamentals"])
            fetch("notices", day, end, client.get_outage_notices, ["rows"])
            fetch("quotes", day, end, client.get_commodity_quotes, ["rows"])
            while day < end:
                fetch("curves", day, day + DAY, client.get_day_ahead_curves, ["products"])
                day += DAY
            if (day - START).days % 30 == 0 or day == STOP:
                print(day, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest", type=Path)
    capture(p.parse_args().dest)
