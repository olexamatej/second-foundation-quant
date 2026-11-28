"""Read the organizers' historical hourly market data for the dashboard."""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

MARKET_COLUMNS = (
    "day_ahead_price_eur_mwh",
    "realised_price_eur_mwh",
    "spread_eur_mwh",
    "day_ahead_volume_mw",
)
ARCHIVE_HASH = re.compile(r"[0-9a-f]{64}")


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
