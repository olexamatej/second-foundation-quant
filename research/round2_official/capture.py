"""Fetch immutable per-round replay inputs from the organizer's read-only APIs."""
import argparse
from datetime import date, datetime, timedelta, timezone
import gzip
import json
import os
from pathlib import Path
import time

from sf_hackathon_client import GameClient

FIRST = date(2025, 7, 31)
DAY = timedelta(days=1)


def complete_receipts(rows):
    return (len(rows) == 24 and all(r["pnl_available"] and r["pnl_eur"] is not None
                                    and r["net_energy_mwh"] is not None for r in rows))


def complete_book(client, data):
    if complete_receipts(data["receipts"]) or data.get("book"):
        return
    rid = str(data["release"]["source_round_id"])
    book = client.get_team_results(rid)
    time.sleep(0.65)
    if str(book["round_id"]) != rid or str(book["game_id"]) != data["game"] or book["voided_by"]:
        raise ValueError(f"Team book mismatch for {rid}")
    data["unsubmitted"] = book["revision"] == 0 and not book["orders"]
    if not data["unsubmitted"] and not (book["score"] and book["score"]["pnl_complete"]):
        raise ValueError(f"No settled team result for {rid}")
    data["book"] = book


def save(destfile, data):
    pending = destfile.with_suffix(".part")
    pending.write_bytes(gzip.compress(json.dumps(data, default=str, allow_nan=False).encode()))
    pending.replace(destfile)


def capture(client, dest, stop):
    dest.mkdir(parents=True, exist_ok=True)
    status = client.get_game_status()["game"]
    game = str(status["id"])
    revision = status["history_revision"]
    stamp = {"game": game, "history_revision": revision, "start": str(FIRST), "stop": str(stop)}
    manifest = dest / "manifest.json"
    if manifest.exists() and any(json.loads(manifest.read_text()).get(k) != v for k, v in stamp.items()):
        raise ValueError("Output belongs to another game, revision or window")
    manifest.write_text(json.dumps(stamp))
    start = FIRST
    while start < stop:
        end = min(start + 3 * DAY, stop)
        dates = [start + n * DAY for n in range((end - start).days)]
        remaining = set(dates)
        for day in dates:
            destfile = dest / f"{day}.json.gz"
            if destfile.exists():
                cached = json.loads(gzip.decompress(destfile.read_bytes()))
                if not (complete_receipts(cached["receipts"]) or cached.get("book")):
                    complete_book(client, cached)
                    save(destfile, cached)
                remaining.remove(day)
        if not remaining:
            start = end
            continue
        response = client.get_round_data(delivery_from=start, delivery_to=end)
        time.sleep(0.65)
        if str(response["game_id"]) != game or response["history_revision"] != revision:
            raise ValueError("Game or revision changed during capture")
        if {x["delivery_day"] for x in response["days"]} != set(dates):
            raise ValueError(f"Incomplete date inventory for {start}")
        for meta in response["days"]:
            day, rid = meta["delivery_day"], meta["source_round_id"]
            destfile = dest / f"{day}.json.gz"
            if destfile.exists():
                continue
            if not (meta["available"] and meta["complete"] and rid and not meta.get("voided_by")):
                raise ValueError(f"Date {day} lacks a valid final release")
            brief = client.get_round_brief(rid)
            time.sleep(0.65)
            if brief["delivery_day"] != day or brief.get("voided_by"):
                raise ValueError(f"Opening brief mismatch for {day}")
            market = [r for r in response["market"] if r["delivery_start"].date() == day]
            receipts = [r for r in response["own_results"] if r["delivery_start"].date() == day]
            data = {"game": game, "team": str(response["team_id"]), "revision": revision, "release": meta,
                    "brief": brief, "market": market, "receipts": receipts,
                    "unsubmitted": False, "retrieved_utc": datetime.now(timezone.utc).isoformat()}
            complete_book(client, data)
            save(destfile, data)
        if (end - FIRST).days % 30 == 0 or end == stop:
            print(f"Captured through {end - DAY}", flush=True)
        start = end
    after = client.get_game_status()["game"]
    if str(after["id"]) != game or after["history_revision"] != revision:
        raise ValueError("Game or revision changed at end of capture")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--stop", required=True, type=date.fromisoformat, help="Exclusive UTC delivery date")
    args = parser.parse_args()
    with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"),
                    os.environ["SF_HACKATHON_API_KEY"], timeout=45, max_retries=5) as client:
        capture(client, args.dest, args.stop)
