"""Collect original issue-time forecast runs for the post-freeze production replay."""
import argparse
from datetime import date, timedelta
import gzip
import json
import os
from pathlib import Path
import time

from sf_hackathon_client import GameClient

from research.grid_model.panel import GAME, START, STOP


def capture(dest):
    dest.mkdir(exist_ok=True, parents=True)
    day = date.fromisoformat(START)
    with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"),
                    os.environ["SF_HACKATHON_API_KEY"], timeout=90, max_retries=6) as client:
        while day < date.fromisoformat(STOP):
            path = dest / f"{day}-forecasts.json.gz"
            if not path.exists():
                result = client.get_forecasts(delivery_from=day, delivery_to=day + timedelta(days=1))
                if str(result["game_id"]) != GAME or result.get("history_revision", 0) != 0:
                    raise ValueError(f"Unexpected release for {day}")
                pending = path.with_suffix(".part")
                pending.write_bytes(gzip.compress(json.dumps(result, default=str).encode(), compresslevel=1))
                pending.replace(path)
                time.sleep(.4)  # share market quota with the team's order writer
            day += timedelta(days=1)
            if day.day == 1:
                print(day, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    capture(parser.parse_args().dest)
