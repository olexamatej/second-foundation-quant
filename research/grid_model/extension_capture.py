"""Capture original game releases and join the first Round 2 extension."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, timedelta
import gzip
from hashlib import file_digest
import json
import os
from pathlib import Path
import time

import pandas as pd

from research.grid_model import panel
from research.grid_model.curve_features import attach_curve_forecasts
from sf_hackathon_client import GameClient


START = date.fromisoformat(panel.STOP)
STOP = date(2026, 12, 13)
DAY = timedelta(days=1)
DESTINATION = Path("data/market_index/grid-extension-20261213")
REVISION = 0


def _write(path: Path, value: dict) -> None:
    pending = path.with_suffix(path.suffix + ".part")
    opener = gzip.open if path.suffix == ".gz" else open
    options = {"compresslevel": 1} if path.suffix == ".gz" else {}
    with opener(pending, "wt", encoding="utf-8", **options) as dest:
        json.dump(value, dest, default=str, allow_nan=False)
        dest.write("\n")
    pending.replace(path)


def _check_identity(payload: dict, name: str, *, round_lookup: bool = False) -> None:
    expected_game = panel.GAME if round_lookup else None
    if str(payload.get("game_id", expected_game)) != panel.GAME or payload.get("history_revision", REVISION) != REVISION:
        raise ValueError(f"Unexpected game or history revision in {name}")


def _load_or_fetch(path: Path, fetch) -> dict:
    if path.is_file():
        return panel._read(path)
    response = fetch()
    _check_identity(response, path.name)
    _write(path, response)
    return panel._read(path)


def _chunks(start: date, stop: date):
    day = start
    while day < stop:
        end = min(day + 3 * DAY, stop)
        yield day, end
        day = end


def _dates(start: date, stop: date):
    return (start + i * DAY for i in range((stop - start).days))


def _by_day(rows: list[dict], key: str, day: date) -> list[dict]:
    return [row for row in rows if pd.to_datetime(row[key], utc=True).date() == day]


def _book_without_missing_empty_score(raw: dict) -> dict:
    book = raw.get("book")
    if book is not None and book.get("revision") and not book["orders"] and book["score"] is None:
        return dict(raw, book=dict(book, score={"pnl_eur": 0.0}))
    return raw


def _validate_day(raw: dict, day: date) -> None:
    delivery = pd.Timestamp(day, tz="UTC")
    products = panel._products(delivery)
    panel._opening_and_settlement(_book_without_missing_empty_score(raw), delivery, products)


def capture(root: Path, delay: float = 0.5, *, first=START, last=STOP) -> dict:
    """Capture stable organizer releases with serial, paced, read-only requests."""
    if delay < 0.4:
        raise ValueError("Capture delay must be at least 0.4 seconds")
    official, feeds = root / "official", root / "feeds"
    official.mkdir(parents=True, exist_ok=True)
    feeds.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    last_request = 0.0

    def request(method, *args, **kwargs):
        nonlocal last_request
        time.sleep(max(0.0, delay - (time.monotonic() - last_request)))
        last_request = time.monotonic()
        return method(*args, **kwargs)

    with GameClient(os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev"),
                    os.environ["SF_HACKATHON_API_KEY"], timeout=60, max_retries=6) as client:
        status = request(client.get_game_status)
        game = status["game"]
        if str(game["id"]) != panel.GAME or game.get("history_revision", REVISION) != REVISION:
            raise ValueError("Active game and history revision do not match the frozen Round 2 prefix")
        team = request(client.get_team)
        team_id = str(team.get("id") or team["team_id"])

        def feed(day, end, label, method):
            path = feeds / f"{day}-{label}.json.gz"
            payload = _load_or_fetch(path, lambda: request(method, delivery_from=day, delivery_to=end))
            _check_identity(payload, path.name)
            return payload

        for start, end in _chunks(first, last):
            released = feed(start, end, "truth", client.get_round_data)
            feed(start, end, "notices", client.get_outage_notices)
            feed(start, end, "quotes", client.get_commodity_quotes)
            for day in _dates(start, end):
                delivery = pd.Timestamp(day, tz="UTC")
                release = panel._released_day(released["days"], delivery, complete=True)
                round_id = release["source_round_id"]
                curves = feed(day, day + DAY, "curves", client.get_day_ahead_curves)
                if panel._released_day(curves["days"], delivery)["source_round_id"] != round_id:
                    raise ValueError(f"Posted curves use a different original round on {day}")
                forecasts = feed(day, day + DAY, "forecasts", client.get_forecasts)
                forecast_days = [item for item in forecasts["days"] if item["delivery_day"] == str(day)]
                if len(forecast_days) != 1 or not forecast_days[0]["complete"]:
                    raise ValueError(f"Missing complete forecast snapshot on {day}")
                if forecast_days[0].get("source_round_id", round_id) not in (None, round_id):
                    raise ValueError(f"Forecast snapshot uses a different original round on {day}")
                day_file = official / f"{day}.json.gz"
                book = _load_or_fetch(feeds / f"{day}-book.json.gz", lambda: request(client.get_team_results, round_id))
                _check_identity(book, f"team book {day}")
                if str(book["round_id"]) != round_id or book.get("voided_by"):
                    raise ValueError(f"Wrong or voided final team book on {day}")
                if str(book.get("team_id", team_id)) != team_id:
                    raise ValueError(f"Wrong team final book on {day}")
                if day_file.is_file():
                    raw = panel._read(day_file)
                    if raw["release"] != release or raw["book"] != book or raw["team"] != team_id:
                        raise ValueError(f"Cached original record conflicts with capture identity on {day}")
                else:
                    brief = json.loads(json.dumps(request(client.get_round_brief, round_id), default=str))
                    _check_identity(brief, f"opening brief {day}", round_lookup=True)
                    brief_id = brief.get("round_id") or brief.get("id")
                    if brief_id is not None and str(brief_id) != round_id:
                        raise ValueError(f"Wrong original opening brief on {day}")
                    receipts = _by_day(released["own_results"], "delivery_start", day)
                    unsubmitted = not book["revision"] and not book["orders"]
                    if unsubmitted and any(row.get("net_energy_mwh") or row.get("pnl_eur") for row in receipts):
                        raise ValueError(f"Zero book revision conflicts with nonzero released receipts on {day}")
                    raw = {
                        "game": panel.GAME, "revision": REVISION, "team": team_id, "release": release,
                        "brief": brief, "market": _by_day(released["market"], "delivery_start", day),
                        "receipts": [] if unsubmitted else receipts, "book": book, "unsubmitted": unsubmitted,
                    }
                    _validate_day(raw, day)
                    _write(day_file, raw)
                _validate_day(raw, day)
                panel._curve_arrays(curves, panel._products(delivery))
                fundamentals = _by_day(released["realised_fundamentals"], "delivery_start", day)
                if len(fundamentals) != 24 or not all(row["realised_available"] for row in fundamentals):
                    raise ValueError(f"Missing complete realised fundamentals on {day}")
                counts.update(days=1, market_hours=len(raw["market"]), fundamental_hours=len(fundamentals),
                              curve_hours=len(curves["products"]), forecast_rows=len(forecasts["rows"]),
                              submitted_books=int(not raw["unsubmitted"]), unsubmitted_books=int(raw["unsubmitted"]))
            print(f"Captured through {end - DAY}. {counts['days']} verified days.", flush=True)

    if counts["days"] != (last - first).days or any(counts[key] != 24 * counts["days"] for key in (
        "market_hours", "fundamental_hours", "curve_hours",
    )):
        raise ValueError("Extension capture does not cover the requested full hourly window")
    manifest = {
        "game": panel.GAME, "history_revision": REVISION, "team": team_id,
        "start": str(first), "stop": str(last), "counts": dict(counts),
    }
    _write(official / "manifest.json", manifest)
    return manifest


def _manifest(path: Path, start: date, stop: date) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    identity = (value["game"], value["history_revision"], value["start"], value["stop"])
    if identity != (panel.GAME, REVISION, str(start), str(stop)):
        raise ValueError(f"Unexpected game, revision or delivery window in {path}")
    return value


def verify_capture(root: Path, *, first=START, last=STOP) -> dict:
    """Check the stored extension against its manifest and independent feed records."""
    official, feeds = root / "official", root / "feeds"
    manifest = _manifest(official / "manifest.json", first, last)
    counts = Counter()
    rounds: set[str] = set()
    for beginning, ending in _chunks(first, last):
        released = panel._read(feeds / f"{beginning}-truth.json.gz")
        _check_identity(released, f"hourly release {beginning}")
        for label in ("notices", "quotes"):
            _check_identity(panel._read(feeds / f"{beginning}-{label}.json.gz"), f"{label} {beginning}")
        for day in _dates(beginning, ending):
            delivery = pd.Timestamp(day, tz="UTC")
            raw = panel._read(official / f"{day}.json.gz")
            release = panel._released_day(released["days"], delivery, complete=True)
            if raw["release"] != release or raw["team"] != manifest["team"]:
                raise ValueError(f"Official daily record conflicts with released identity on {day}")
            round_id = release["source_round_id"]
            if round_id in rounds:
                raise ValueError(f"Duplicate original round identifier on {day}")
            rounds.add(round_id)
            book = panel._read(feeds / f"{day}-book.json.gz")
            _check_identity(book, f"final book {day}")
            if (book != raw["book"] or book["round_id"] != round_id or book.get("voided_by")
                    or str(book.get("team_id", manifest["team"])) != manifest["team"]):
                raise ValueError(f"Final team-book mismatch on {day}")
            if bool(raw["unsubmitted"]) != (not book["revision"] and not book["orders"]):
                raise ValueError(f"Final team-book revision conflicts with submission status on {day}")
            brief = raw["brief"]
            _check_identity(brief, f"opening brief {day}", round_lookup=True)
            brief_id = brief.get("round_id") or brief.get("id")
            if brief_id is not None and str(brief_id) != round_id:
                raise ValueError(f"Opening brief uses a different original round on {day}")
            market = _by_day(released["market"], "delivery_start", day)
            if raw["market"] != market:
                raise ValueError(f"Official hourly market record differs from the source release on {day}")
            _validate_day(raw, day)
            fundamentals = _by_day(released["realised_fundamentals"], "delivery_start", day)
            panel._hourly_rows(fundamentals, panel._products(delivery))
            if not all(row["realised_available"] for row in fundamentals):
                raise ValueError(f"Incomplete realised fundamentals on {day}")
            curves = panel._read(feeds / f"{day}-curves.json.gz")
            _check_identity(curves, f"curves {day}")
            if panel._released_day(curves["days"], delivery)["source_round_id"] != round_id:
                raise ValueError(f"Curves use a different original round on {day}")
            panel._curve_arrays(curves, panel._products(delivery))
            forecasts = panel._read(feeds / f"{day}-forecasts.json.gz")
            _check_identity(forecasts, f"forecasts {day}")
            matching = [item for item in forecasts["days"] if item["delivery_day"] == str(day)]
            if len(matching) != 1 or not matching[0]["complete"] or matching[0].get("source_round_id", round_id) not in (None, round_id):
                raise ValueError(f"Forecasts use an incomplete or different original round on {day}")
            counts.update(days=1, market_hours=len(market), fundamental_hours=len(fundamentals),
                          curve_hours=len(curves["products"]), forecast_rows=len(forecasts["rows"]),
                          submitted_books=int(not raw["unsubmitted"]), unsubmitted_books=int(raw["unsubmitted"]))
    if dict(counts) != manifest["counts"] or len(rounds) != (last - first).days:
        raise ValueError("Stored extension coverage differs from the capture manifest")
    return manifest


def _link(source: Path, destination: Path, *, optional: bool = False) -> None:
    if not source.is_file():
        if optional:
            return
        raise FileNotFoundError(source)
    if destination.is_symlink() and destination.resolve() == source.resolve():
        return
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Refusing to replace merged replay input {destination}")
    destination.symlink_to(source.resolve())


def merge_inputs(prefix_official: Path, prefix_feeds: Path, extension_root: Path,
                 combined_root: Path) -> tuple[Path, Path]:
    """Link the unchanged prefix and the new complete window without copying either."""
    prefix_start = date.fromisoformat(panel.START)
    if (START - prefix_start).days % 3:
        raise ValueError("The extension would split an original three-day feed chunk")
    extension_official, extension_feeds = extension_root / "official", extension_root / "feeds"
    prefix_manifest = prefix_official / "manifest.json"
    extension_manifest = extension_official / "manifest.json"
    _manifest(prefix_manifest, prefix_start, START)
    extension = _manifest(extension_manifest, START, STOP)
    official, feeds = combined_root / "official", combined_root / "feeds"
    official.mkdir(parents=True, exist_ok=True)
    feeds.mkdir(parents=True, exist_ok=True)

    for beginning, ending, source_official, source_feeds in (
        (prefix_start, START, prefix_official, prefix_feeds), (START, STOP, extension_official, extension_feeds),
    ):
        for chunk, _ in _chunks(beginning, ending):
            for label in ("truth", "notices", "quotes"):
                basename = f"{chunk}-{label}.json.gz"
                _link(source_feeds / basename, feeds / basename)
        for day in _dates(beginning, ending):
            basename = f"{day}.json.gz"
            _link(source_official / basename, official / basename)
            for label in ("curves", "forecasts", "book"):
                basename = f"{day}-{label}.json.gz"
                _link(source_feeds / basename, feeds / basename, optional=label == "book" and day < START)

    digests = {}
    for label, source in (("prefix", prefix_manifest), ("extension", extension_manifest)):
        with source.open("rb") as file:
            digests[label] = file_digest(file, "sha256").hexdigest()
    result = {
        "game": panel.GAME, "history_revision": REVISION, "team": extension["team"],
        "start": str(prefix_start), "stop": str(STOP), "extension_start": str(START),
        "source_manifest_sha256": digests,
    }
    manifest = official / "manifest.json"
    if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")) != result:
        raise ValueError("Existing combined manifest differs from the original input pair")
    _write(manifest, result)
    return official, feeds


def load_panel(official: Path, feeds: Path, *, stop=STOP) -> pd.DataFrame:
    """Join the continuous original and newer market tapes before calculating gate-known lags."""
    prefix_start = date.fromisoformat(panel.START)
    _manifest(official / "manifest.json", prefix_start, stop)
    daily, all_curves = [], []
    for beginning, ending in _chunks(prefix_start, stop):
        chunk = [pd.Timestamp(day, tz="UTC") for day in _dates(beginning, ending)]
        truth = panel._feed(feeds, chunk[0], "truth")
        quote_rows = panel._dated_rows(
            panel._feed(feeds, chunk[0], "quotes"),
            ["commodity", "trade_date", "delivery_date", "price"],
            ["trade_date", "delivery_date"],
        )
        notice_rows = panel._dated_rows(
            panel._feed(feeds, chunk[0], "notices"),
            ["event_id", "unit_id", "version", "published_utc", "start_utc", "end_utc", "unavailable_mw"],
            ["published_utc", "start_utc", "end_utc"],
        )
        notice_rows["version"] = pd.to_numeric(notice_rows["version"])
        notice_rows["unavailable_mw"] = pd.to_numeric(notice_rows["unavailable_mw"])
        for day in chunk:
            raw = panel._read(official / f"{day.date()}.json.gz")
            products = panel._products(day)
            frame, round_id = panel._opening_and_settlement(_book_without_missing_empty_score(raw), day, products)
            curve_payload = panel._feed(feeds, day, "curves")
            truth_round = panel._released_day(truth["days"], day, complete=True)["source_round_id"]
            curve_round = panel._released_day(curve_payload["days"], day)["source_round_id"]
            if round_id != truth_round or round_id != curve_round:
                raise ValueError(f"Supplemental feed differs from the original round on {day.date()}")
            gate = frame["gate_utc"].iat[0]
            for commodity, price in panel._latest_quotes(quote_rows, day, gate).items():
                frame[commodity] = price
            frame = frame.join(panel._notice_mw(notice_rows, day, gate))
            fundamentals = _by_day(truth["realised_fundamentals"], "delivery_start", day.date())
            panel._attach_truth(frame, fundamentals)
            curves = panel._curve_arrays(curve_payload, products)
            panel._attach_curve_targets(frame, curves)
            daily.append(frame)
            all_curves.extend(curves)

    base = pd.concat(daily, verify_integrity=True)
    expected = pd.date_range(prefix_start, stop, inclusive="left", freq="h", tz="UTC")
    if not base.index.equals(expected):
        raise ValueError("Combined panel does not cover the complete original UTC delivery grid")
    frame = attach_curve_forecasts(base, all_curves)
    # The same-hour lagged auction may only enter after the lagged delivery
    # product has ended. This also guards an earlier-than-normal opening.
    delivery_start = pd.Series(frame.index, index=frame.index)
    for lag in (2, 7):
        matured = delivery_start.shift(24 * lag) + panel.HOUR <= frame["gate_utc"]
        feature = f"merit_shift_{lag}d"
        if (frame[feature].notna() & ~matured & (frame.index < pd.Timestamp(START, tz="UTC"))).any():
            raise ValueError(f"Frozen prefix has an immature {feature} row")
        frame[feature] = frame[feature].where(matured)
    return frame


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DESTINATION)
    parser.add_argument("--delay", type=float, default=0.5)
    parser.add_argument("--start", type=date.fromisoformat, default=START)
    parser.add_argument("--stop", type=date.fromisoformat, default=STOP)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    manifest = verify_capture(args.root, first=args.start, last=args.stop) if args.verify_only else capture(args.root, args.delay, first=args.start, last=args.stop)
    print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
