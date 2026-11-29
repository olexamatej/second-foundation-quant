"""Join original 180 MW releases to the frozen 500-day panel."""

from datetime import date
from hashlib import file_digest
import json
from pathlib import Path

import pandas as pd

from research.grid_model import extension_capture, panel


START = date.fromisoformat(panel.START)
FRESH_START = date(2026, 12, 11)
PREFIX_STOP = date(2026, 12, 13)
STOP = date(2027, 2, 24)


def _validate_overlap(prefix: Path, fresh: Path) -> None:
    first = pd.Timestamp(FRESH_START, tz="UTC")
    prefix_truth = panel._feed(prefix / "feeds", first, "truth")
    fresh_truth = panel._feed(fresh / "feeds", first, "truth")
    for day in extension_capture._dates(FRESH_START, PREFIX_STOP):
        delivery = pd.Timestamp(day, tz="UTC")
        products = panel._products(delivery)
        filename = f"{day}.json.gz"
        old = panel._read(prefix / "official" / filename)
        new = panel._read(fresh / "official" / filename)
        releases = (
            old["release"],
            new["release"],
            panel._released_day(prefix_truth["days"], delivery, complete=True),
            panel._released_day(fresh_truth["days"], delivery, complete=True),
        )
        if len({release["source_round_id"] for release in releases}) != 1:
            raise ValueError(f"Different original rounds in overlap on {day}")
        if old["brief"] != new["brief"]:
            raise ValueError(f"Different opening briefs in overlap on {day}")
        if panel._hourly_rows(old["market"], products) != panel._hourly_rows(new["market"], products):
            raise ValueError(f"Different released market records in overlap on {day}")
        old_fundamentals = extension_capture._by_day(
            prefix_truth["realised_fundamentals"], "delivery_start", day
        )
        new_fundamentals = extension_capture._by_day(
            fresh_truth["realised_fundamentals"], "delivery_start", day
        )
        if panel._hourly_rows(old_fundamentals, products) != panel._hourly_rows(new_fundamentals, products):
            raise ValueError(f"Different released fundamentals in overlap on {day}")


def merge(prefix: Path, fresh: Path, dest: Path, *, stop: date = STOP) -> tuple[Path, Path]:
    """Verify the overlap and return the merged official and feeds directories.

    All daily files on the first 500 days retain the original prefix source.
    Three-day feeds switch on December 11, the start of the old short chunk.
    Pass the same exclusive stop when loading the combined panel.
    """
    prefix, fresh, dest = (Path(root).resolve() for root in (prefix, fresh, dest))
    if dest in (prefix, fresh):
        raise ValueError("The merged panel needs a separate destination")
    if (FRESH_START - START).days % 3:
        raise ValueError("The fresh capture must align with the original three-day chunks")

    prefix_manifest = prefix / "official" / "manifest.json"
    fresh_manifest = fresh / "official" / "manifest.json"
    old = extension_capture._manifest(prefix_manifest, START, PREFIX_STOP)
    new = extension_capture.verify_capture(fresh, first=FRESH_START, last=stop)
    if old["team"] != new["team"]:
        raise ValueError("The frozen panel and fresh capture belong to different teams")
    _validate_overlap(prefix, fresh)

    digests = {}
    for name, source in (("prefix", prefix_manifest), ("fresh", fresh_manifest)):
        with source.open("rb") as handle:
            digests[name] = file_digest(handle, "sha256").hexdigest()
    metadata = {
        "game": panel.GAME,
        "history_revision": extension_capture.REVISION,
        "team": old["team"],
        "start": str(START),
        "stop": str(stop),
        "extension_start": str(PREFIX_STOP),
        "fresh_capture_start": str(FRESH_START),
        "source_manifest_sha256": digests,
    }
    official, feeds = dest / "official", dest / "feeds"
    manifest = official / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")) != metadata:
        raise ValueError(f"Existing merged manifest differs from the requested sources at {manifest}")
    official.mkdir(parents=True, exist_ok=True)
    feeds.mkdir(parents=True, exist_ok=True)

    for first, _ in extension_capture._chunks(START, stop):
        source = prefix if first < FRESH_START else fresh
        for label in ("truth", "notices", "quotes"):
            filename = f"{first}-{label}.json.gz"
            extension_capture._link(source / "feeds" / filename, feeds / filename)

    for day in extension_capture._dates(START, stop):
        source = prefix if day < PREFIX_STOP else fresh
        filename = f"{day}.json.gz"
        extension_capture._link(source / "official" / filename, official / filename)
        for label in ("curves", "forecasts", "book"):
            filename = f"{day}-{label}.json.gz"
            optional = label == "book" and day < extension_capture.START
            extension_capture._link(source / "feeds" / filename, feeds / filename, optional=optional)

    extension_capture._write(manifest, metadata)
    return official, feeds
