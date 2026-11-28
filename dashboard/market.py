"""Read archived and indexed hourly market data for the dashboard."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

MARKET_COLUMNS = (
    "day_ahead_price_eur_mwh",
    "realised_price_eur_mwh",
    "spread_eur_mwh",
    "day_ahead_volume_mw",
)
ARCHIVE_HASH = re.compile(r"[0-9a-f]{64}")


def delivery_date(value: str) -> date:
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Expected a UTC date in YYYY-MM-DD format")
    return day


def indexed_market(path: Path, bounds: tuple[date, date] | None = None, *, with_team: bool = False) -> list:
    """List indexed dates, or read hourly releases for a half-open UTC range."""
    if not path.exists():
        return []

    from sf_harness.market_index import connect, latest_market, latest_own_results

    with connect(path) as db:
        db.execute("BEGIN")
        # A single watcher records releases for one game at a time.
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return []
        if bounds is None:
            return [
                row[0]
                for row in db.execute(
                    "SELECT r.delivery_day FROM releases r JOIN games g USING (game_id)"
                    " WHERE r.id IN (SELECT MAX(id) FROM releases WHERE game_id = ? GROUP BY delivery_day)"
                    " AND r.history_revision = g.history_revision AND r.available AND r.voided_by IS NULL"
                    " AND r.source_round_id IS NOT NULL"
                    " AND EXISTS (SELECT 1 FROM hourly h WHERE h.release_id = r.id)"
                    " ORDER BY r.delivery_day",
                    (game[0],),
                )
            ]
        own = latest_own_results(db, game[0], *bounds) if with_team else {}
        return [
            {
                "delivery_utc": row["delivery_utc"],
                **{column: row[column] for column in MARKET_COLUMNS},
                "realised_price_eur_mwh": row["realised_price_eur_mwh"] if row["realised_available"] else None,
                "spread_eur_mwh": row["spread_eur_mwh"] if row["realised_available"] else None,
                **({"team_result": own[row["delivery_utc"]]} if row["delivery_utc"] in own else {}),
            }
            for row in latest_market(db, game[0], *bounds)
        ]


def market_range(path: Path, history_dirs: tuple[Path, ...], source: str, start: date, stop: date) -> dict:
    """Return the selected UTC calendar days, including days without a release."""
    if source == "live":
        by_day: dict[str, list[dict]] = {}
        for row in indexed_market(path, (start, stop), with_team=True):
            by_day.setdefault(row["delivery_utc"][:10], []).append(row)
    else:
        by_day = market_days(history_dirs)
    dates = [(start + timedelta(days=i)).isoformat() for i in range((stop - start).days)]
    return {"source": source, "days": [{"day": day, "rows": by_day.get(day, [])} for day in dates]}


def find_history(search_dirs: tuple[Path, ...]) -> Path | None:
    for directory in search_dirs:
        if (directory / "prices_hourly").is_dir():
            return directory
        if directory.is_dir():
            downloads = [
                child
                for child in directory.iterdir()
                if ARCHIVE_HASH.fullmatch(child.name) and (child / "prices_hourly").is_dir()
            ]
            if len(downloads) > 1:
                raise ValueError("Multiple historical downloads found. Set --history-dir to one extracted archive.")
            if downloads:
                return downloads[0]
    return None


def market_days(search_dirs: tuple[Path, ...]) -> dict[str, list[dict]]:
    root = find_history(search_dirs)
    if root is None:
        return {}
    # Refresh when the downloader installs or replaces a monthly shard.
    files = []
    for path in sorted((root / "prices_hourly").glob("*.parquet")):
        info = path.stat()
        files.append((path, info.st_ino, info.st_size, info.st_mtime_ns))
    return read_market(tuple(files))


@lru_cache(maxsize=1)
def read_market(files: tuple[tuple[Path, int, int, int], ...]) -> dict[str, list[dict]]:
    if not files:
        return {}
    try:
        from pyarrow import parquet
    except ModuleNotFoundError as error:
        raise ValueError("PyArrow is required to read market history. Start the dashboard with uv run.") from error

    rows: dict[datetime, dict] = {}
    columns = ("delivery_utc", *MARKET_COLUMNS)
    for path, *_ in files:
        shard = parquet.ParquetFile(path)
        missing = set(columns).difference(shard.schema_arrow.names)
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        for batch in shard.iter_batches(columns=columns):
            for raw in batch.to_pylist():
                timestamp = raw["delivery_utc"]
                if isinstance(timestamp, str):
                    timestamp = datetime.fromisoformat(timestamp)
                if not isinstance(timestamp, datetime):
                    raise ValueError(f"Missing or invalid delivery_utc in {path.name}.")
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                else:
                    timestamp = timestamp.astimezone(timezone.utc)
                if timestamp in rows or timestamp.minute or timestamp.second or timestamp.microsecond:
                    raise ValueError(f"Duplicate or non-hourly delivery_utc in {path.name}.")
                row = {"delivery_utc": timestamp.isoformat(timespec="seconds")}
                for column in MARKET_COLUMNS:
                    value = raw[column]
                    row[column] = float(value) if value is not None and math.isfinite(value) else None
                rows[timestamp] = row

    days: dict[str, list[dict]] = {}
    for timestamp in sorted(rows):
        days.setdefault(timestamp.date().isoformat(), []).append(rows[timestamp])
    return days
