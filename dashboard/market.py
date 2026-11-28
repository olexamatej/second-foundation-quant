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

# Legacy fallback for early rounds without reconciled bot/settlement logs.
# Current rounds use the actual accepted strategy recorded in live logs.
DEPLOYED_STRATEGIES = {
    "98cbe524-abcf-425a-b3ca-a075577cfb82": "v0",
    "0f2d5daa-01d5-490c-a438-10a537fc9deb": "v0",
    "e2fdd0f9-1a4c-425c-8c28-a8e1eecd5513": "v0",
    "a2c98a03-a0f7-4033-b7c8-cd2eea79e726": "v0",
    "436bb2e9-08c3-483e-b420-c1d4cf5a6898": "v2",
    "8d0d22a7-19f2-4527-91fd-7d481f1f9ea1": "v2",
    "28af41f4-22ee-4ae7-9f5c-a179222c7617": "v2",
    "303e5ff8-7697-4f4b-8272-e8abe221aefb": "v2",
    "0ee0df0d-2161-459a-a92e-c13b715988d7": "v2",
    "aaca597c-7e66-41df-99ec-bb6fc7b06597": "v2",
    "5f37eca4-bae2-4230-8d00-ced888fb07ae": "v2",
    "3dd74381-9e39-4fa1-b6a5-c5b42f4ce7f1": "v2",
    "d44b182e-fd64-4520-8230-90098a09866c": "v2",
}


def delivery_date(value: str) -> date:
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Expected a UTC date in YYYY-MM-DD format")
    return day


def indexed_market(
    path: Path,
    bounds: tuple[date, date] | None = None,
    *,
    with_team: bool = False,
    with_oracle: bool = False,
) -> list:
    """List indexed dates with their known strategies, or read a half-open UTC range."""
    if not path.exists():
        return []

    from sf_harness.market_index import connect, latest_market, latest_oracle_context, latest_own_results
    from sf_harness.oracle_core import (
        DEFAULT_LIVE_CAP_MW,
        decompose_fundamentals,
        oracle_hour_result,
    )

    if __package__:
        from .live_pair import _live_logs_path, settled_strategy_labels
    else:
        from live_pair import _live_logs_path, settled_strategy_labels
    live_logs = _live_logs_path(path)

    with connect(path) as db:
        db.execute("BEGIN")
        # A single watcher records releases for one game at a time.
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return []
        if bounds is None:
            releases = list(db.execute(
                "SELECT r.delivery_day, r.source_round_id, r.complete FROM releases r JOIN games g USING (game_id)"
                " WHERE r.id IN (SELECT MAX(id) FROM releases WHERE game_id = ? GROUP BY delivery_day)"
                " AND r.history_revision = g.history_revision AND r.available AND r.voided_by IS NULL"
                " AND r.source_round_id IS NOT NULL"
                " AND EXISTS (SELECT 1 FROM hourly h WHERE h.release_id = r.id)"
                " ORDER BY r.delivery_day",
                (game[0],),
            ))
            days = [row["delivery_day"] for row in releases]
            labels = settled_strategy_labels(path, live_logs, days) if days else {}
            return [
                (row["delivery_day"], labels.get(row["delivery_day"]) or DEPLOYED_STRATEGIES.get(row["source_round_id"]), bool(row["complete"]))
                for row in releases
            ]
        settled_strategies = settled_strategy_labels(
            path, live_logs, [(bounds[0] + timedelta(days=i)).isoformat() for i in range((bounds[1] - bounds[0]).days)]
        ) if with_team else {}
        own = latest_own_results(db, game[0], *bounds) if with_team else {}
        oracle_ctx = latest_oracle_context(db, game[0], *bounds) if with_oracle else None
        rows = []
        for row in latest_market(db, game[0], *bounds):
            ts = row["delivery_utc"]
            spread = row["spread_eur_mwh"] if row["realised_available"] else None
            entry: dict = {
                "delivery_utc": ts,
                "round_id": row["source_round_id"],
                "history_revision": row["history_revision"],
                "data_version": row["data_version"],
                "first_seen_utc": row["first_seen_utc"],
                "realised_available": bool(row["realised_available"]),
                **{column: row[column] for column in MARKET_COLUMNS},
                "realised_price_eur_mwh": row["realised_price_eur_mwh"] if row["realised_available"] else None,
                "spread_eur_mwh": spread,
            }
            if ts in own:
                entry["team_result"] = {
                    **own[ts],
                    "strategy": settled_strategies.get(ts[:10]) or DEPLOYED_STRATEGIES.get(row["source_round_id"]),
                }
            if oracle_ctx is not None and spread is not None:
                day_str = ts[:10]
                cap_buy, cap_sell = oracle_ctx["caps_by_day"].get(day_str, (DEFAULT_LIVE_CAP_MW, DEFAULT_LIVE_CAP_MW))
                fund = decompose_fundamentals(
                    spread,
                    oracle_ctx["outlook"].get(ts),
                    oracle_ctx["realised"].get(ts),
                )
                orc = oracle_hour_result(spread, cap_buy_mw=cap_buy, cap_sell_mw=cap_sell, fundamentals=fund)
                if orc is not None:
                    entry["oracle_result"] = orc
            rows.append(entry)
        return rows


def _archive_fundamentals_by_hour(root: Path, days: list[str]) -> dict[str, dict[str, float]]:
    """Load exact archive outlook + base_truth_15m for the requested YYYY-MM-DD days only (fast monthly shard filter)."""
    months = {day[:7] for day in days}
    outlook_dir = root / "outlook_hourly"
    truth_dir = root / "base_truth_15m"
    if not (outlook_dir.is_dir() and truth_dir.is_dir()):
        return {}
    try:
        from pyarrow import parquet
    except ModuleNotFoundError:
        return {}

    day_set = set(days)
    outlook_cols = [
        "delivery_utc", "thermal_announced_mw",
        *(f"{kind}_forecaster_{i}" for kind in ("solar", "wind", "load") for i in range(1, 5)),
    ]
    outlook_map: dict[str, dict] = {}
    for month in sorted(months):
        shard_path = outlook_dir / f"{month}.parquet"
        if not shard_path.exists():
            continue
        shard = parquet.ParquetFile(shard_path)
        cols = [c for c in outlook_cols if c in shard.schema_arrow.names]
        for batch in shard.iter_batches(columns=cols):
            for raw in batch.to_pylist():
                ts = _canonical_hour_iso(raw.get("delivery_utc"))
                if ts and ts[:10] in day_set:
                    outlook_map[ts] = raw

    truth_cols = ["delivery_utc", "solar_mw", "wind_mw", "demand_mw", "thermal_available_mw"]
    acc: dict[str, list[float]] = {}
    for month in sorted(months):
        shard_path = truth_dir / f"{month}.parquet"
        if not shard_path.exists():
            continue
        shard = parquet.ParquetFile(shard_path)
        cols = [c for c in truth_cols if c in shard.schema_arrow.names]
        for batch in shard.iter_batches(columns=cols):
            for raw in batch.to_pylist():
                dt = raw.get("delivery_utc")
                if isinstance(dt, str):
                    dt = datetime.fromisoformat(dt)
                if not isinstance(dt, datetime):
                    continue
                dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
                hour_dt = dt.replace(minute=0, second=0, microsecond=0)
                ts = hour_dt.isoformat(timespec="seconds")
                if ts[:10] not in day_set:
                    continue
                vals = [raw.get(c) for c in truth_cols[1:]]
                if any(v is None or not math.isfinite(float(v)) for v in vals):
                    continue
                slot = acc.get(ts)
                if slot is None:
                    acc[ts] = [float(vals[0]), float(vals[1]), float(vals[2]), float(vals[3]), 1.0]
                else:
                    slot[0] += float(vals[0])
                    slot[1] += float(vals[1])
                    slot[2] += float(vals[2])
                    slot[3] += float(vals[3])
                    slot[4] += 1.0

    realised_map = {
        ts: {
            "solar_mw": s[0] / s[4],
            "wind_mw": s[1] / s[4],
            "demand_mw": s[2] / s[4],
            "thermal_available_mw": s[3] / s[4],
        }
        for ts, s in acc.items()
        if s[4] > 0
    }
    return {"outlook": outlook_map, "realised": realised_map}  # type: ignore[return-value]


def _canonical_hour_iso(value) -> str | None:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime):
        return None
    dt = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return dt.replace(minute=0, second=0, microsecond=0).isoformat(timespec="seconds")


def market_range(path: Path, history_dirs: tuple[Path, ...], source: str, start: date, stop: date) -> dict:
    """Return the selected UTC calendar days, including days without a release, with always-on Oracle baseline."""
    from sf_harness.oracle_core import (
        DEFAULT_ARCHIVE_CAP_MW,
        decompose_fundamentals,
        oracle_hour_result,
        summarize_oracle_window,
    )

    dates = [(start + timedelta(days=i)).isoformat() for i in range((stop - start).days)]
    if source == "live":
        by_day: dict[str, list[dict]] = {}
        for row in indexed_market(path, (start, stop), with_team=True, with_oracle=True):
            by_day.setdefault(row["delivery_utc"][:10], []).append(row)
        days_out = [{"day": day, "rows": by_day.get(day, [])} for day in dates]
    else:
        by_day = market_days(history_dirs)
        root = find_history(history_dirs)
        fund_ctx = _archive_fundamentals_by_hour(root, dates) if root is not None else {}
        outlook_map = fund_ctx.get("outlook", {}) if fund_ctx else {}
        realised_map = fund_ctx.get("realised", {}) if fund_ctx else {}
        days_out = []
        for day in dates:
            enriched = []
            for row in by_day.get(day, []):
                ts = row["delivery_utc"]
                spread = row.get("spread_eur_mwh")
                if spread is not None:
                    fund = decompose_fundamentals(spread, outlook_map.get(ts), realised_map.get(ts))
                    orc = oracle_hour_result(spread, cap_buy_mw=DEFAULT_ARCHIVE_CAP_MW, fundamentals=fund)
                    enriched.append({**row, **({"oracle_result": orc} if orc is not None else {})})
                else:
                    enriched.append(row)
            days_out.append({"day": day, "rows": enriched})

    all_rows = [row for entry in days_out for row in entry["rows"]]
    return {
        "source": source,
        "days": days_out,
        "oracle_summary": summarize_oracle_window(all_rows),
    }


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
