"""Resume read-only capture of the incumbent team's settled order books."""

import argparse
from collections import Counter
from datetime import date, timedelta
import gzip
import json
import os
from pathlib import Path
import time

import numpy as np
import pandas as pd
from sf_hackathon_client import GameClient

from research.grid_model.panel import GAME, START, STOP
from sf_harness.problems.round2_official import _product_rows, _team_positions


def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return json.load(source)


def _record(path, book):
    pending = path.with_suffix(".part")
    with gzip.open(pending, "wt", encoding="utf-8", compresslevel=1) as dest:
        json.dump(book, dest, default=str, allow_nan=False)
    pending.replace(path)


def _verify(original, book, day):
    release = original["release"]
    if (str(book["game_id"]) != GAME or str(book["round_id"]) != release["source_round_id"]
            or book.get("voided_by") or not book["revision"]):
        raise ValueError(f"Unexpected book identity or revision on {day}")

    products = pd.date_range(day, periods=24, freq="h", tz="UTC")
    rows = _product_rows(original["market"], "delivery_start", products)
    spread = np.asarray([row["spread_eur_mwh"] for row in rows], dtype=float)
    official = _team_positions(original, products, spread)
    if book["orders"] or book["score"] is not None:
        reproduced = _team_positions(dict(original, book=book), products, spread)
        if not np.allclose(official, reproduced, rtol=0, atol=1e-6):
            raise ValueError(f"Book does not reproduce published positions on {day}")
    elif np.any(official):
        raise ValueError(f"Empty book conflicts with published positions on {day}")


def capture(official, feeds):
    manifest = json.loads((official / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["game"], manifest["history_revision"], manifest["start"], manifest["stop"]) != (GAME, 0, START, STOP):
        raise ValueError("Expected the pinned original replay")
    feeds.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    day = date.fromisoformat(START)
    stop = date.fromisoformat(STOP)
    with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"),
                    os.environ["SF_HACKATHON_API_KEY"], timeout=60, max_retries=6) as client:
        while day < stop:
            original = _read(official / f"{day}.json.gz")
            if original["unsubmitted"]:
                counts["unsubmitted_days"] += 1
            elif original.get("book") is not None:
                counts["embedded_days"] += 1
            else:
                path = feeds / f"{day}-book.json.gz"
                if path.exists():
                    book = _read(path)
                    _verify(original, book, day)
                else:
                    book = client.get_team_results(original["release"]["source_round_id"])
                    _verify(original, book, day)
                    _record(path, book)
                    counts["downloaded_this_session"] += 1
                    if counts["downloaded_this_session"] == 1 or counts["downloaded_this_session"] % 10 == 0:
                        print(f"Captured through {day}. Downloaded {counts['downloaded_this_session']} this session.",
                              flush=True)
                    time.sleep(1.0)
                counts["supplemental_days"] += 1
                counts["supplemental_orders"] += len(book["orders"])
                counts["supplemental_unfilled_orders"] += sum(order["filled_mw"] == 0 for order in book["orders"])
            day += timedelta(days=1)
    print(json.dumps(dict(counts), sort_keys=True), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official", type=Path)
    parser.add_argument("feeds", type=Path)
    args = parser.parse_args()
    capture(args.official, args.feeds)
