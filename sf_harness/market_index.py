"""Transactional live capture and immutable Parquet replay snapshots."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

SCHEMA_VERSION = 1
# Round 2 starts with the first 60 MW delivery day (leaderboard round 212).
ROUND2_START = date(2025, 7, 31)
# Round 3 starts with the first 180 MW delivery day in the captured briefs.
ROUND3_START = date(2026, 11, 23)
COMPETITION_ROUNDS = {
    "r1": (date.min, ROUND2_START),
    "r2": (ROUND2_START, ROUND3_START),
    "r3": (ROUND3_START, date.max),
}
PRICE_COLUMNS = (
    "day_ahead_price_eur_mwh",
    "realised_price_eur_mwh",
    "spread_eur_mwh",
    "day_ahead_volume_mw",
)
TIMESTAMP = pa.timestamp("us", tz="UTC")
RELEASE_FIELDS = [
    ("release_id", pa.int64()),
    ("delivery_day", pa.date32()),
    ("source_round_id", pa.string()),
    ("history_revision", pa.int64()),
    ("data_version", pa.string()),
    ("available", pa.bool_()),
    ("complete", pa.bool_()),
    ("voided_by", pa.string()),
    ("first_seen_utc", TIMESTAMP),
]
EXPORTS = {
    "releases": (
        "SELECT id AS release_id, delivery_day, source_round_id, history_revision, data_version,"
        " available, complete, voided_by, first_seen_utc, payload_json"
        " FROM releases WHERE game_id = ? AND delivery_day >= ? AND delivery_day < ?"
        " ORDER BY delivery_day, id",
        pa.schema([*RELEASE_FIELDS, ("payload_json", pa.large_string())]),
    ),
    "hourly": (
        "SELECT " + ", ".join(f"r.{name}" if name != "release_id" else "r.id AS release_id"
                              for name, _ in RELEASE_FIELDS)
        + ", h.delivery_utc, h.delivery_end, h.realised_available, "
        + ", ".join(f"h.{column}" for column in PRICE_COLUMNS)
        + " FROM hourly h JOIN releases r ON r.id = h.release_id"
        " WHERE r.game_id = ? AND r.delivery_day >= ? AND r.delivery_day < ?"
        " ORDER BY r.delivery_day, r.id, h.delivery_utc",
        pa.schema([
            *RELEASE_FIELDS,
            ("delivery_utc", TIMESTAMP),
            ("delivery_end", TIMESTAMP),
            ("realised_available", pa.bool_()),
            *((column, pa.float64()) for column in PRICE_COLUMNS),
        ]),
    ),
    "briefs": (
        "SELECT round_id, delivery_day, gate_utc, history_revision, first_seen_utc, payload_json"
        " FROM briefs WHERE game_id = ? AND delivery_day >= ? AND delivery_day < ?"
        " ORDER BY delivery_day, id",
        pa.schema([
            ("round_id", pa.string()),
            ("delivery_day", pa.date32()),
            ("gate_utc", TIMESTAMP),
            ("history_revision", pa.int64()),
            ("first_seen_utc", TIMESTAMP),
            ("payload_json", pa.large_string()),
        ]),
    ),
}
DDL = """
CREATE TABLE IF NOT EXISTS games (
    game_id TEXT PRIMARY KEY,
    history_revision INTEGER NOT NULL,
    archive_json TEXT
);
CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY,
    game_id TEXT NOT NULL REFERENCES games,
    delivery_day TEXT NOT NULL,
    source_round_id TEXT,
    history_revision INTEGER NOT NULL,
    data_version TEXT,
    available INTEGER NOT NULL,
    complete INTEGER NOT NULL,
    voided_by TEXT,
    first_seen_utc TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS release_day ON releases(game_id, delivery_day, id DESC);
CREATE TABLE IF NOT EXISTS hourly (
    release_id INTEGER NOT NULL REFERENCES releases,
    delivery_utc TEXT NOT NULL,
    delivery_end TEXT NOT NULL,
    realised_available INTEGER NOT NULL,
    day_ahead_price_eur_mwh REAL,
    realised_price_eur_mwh REAL,
    spread_eur_mwh REAL,
    day_ahead_volume_mw REAL,
    PRIMARY KEY (release_id, delivery_utc)
);
CREATE TABLE IF NOT EXISTS briefs (
    id INTEGER PRIMARY KEY,
    game_id TEXT NOT NULL REFERENCES games,
    round_id TEXT NOT NULL,
    delivery_day TEXT NOT NULL,
    gate_utc TEXT NOT NULL,
    history_revision INTEGER NOT NULL,
    first_seen_utc TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    UNIQUE (game_id, round_id, history_revision)
);
"""


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str, allow_nan=False)


def _utc(value: datetime | str) -> str:
    timestamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if timestamp.utcoffset() is None:
        raise ValueError("Expected a timezone-aware timestamp")
    return timestamp.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _day(value: date | str) -> str:
    return date.fromisoformat(str(value)).isoformat()


def competition_round_bounds(competition_round: str | None = None) -> tuple[date, date]:
    """Return the half-open UTC delivery window for a competition round."""
    if competition_round is None:
        return date.min, date.max
    try:
        return COMPETITION_ROUNDS[competition_round]
    except KeyError:
        choices = ", ".join(COMPETITION_ROUNDS)
        raise ValueError(f"Unknown competition round {competition_round!r}. Choose {choices}.") from None


def _delivery_bounds(start: date, end: date, competition_round: str | None) -> tuple[str, str]:
    round_start, round_end = competition_round_bounds(competition_round)
    return max(_day(start), round_start.isoformat()), min(_day(end), round_end.isoformat())


def read_archive(root: Path) -> dict:
    """Register the inventory of a previously verified, checksum-named kit download."""
    root = root.resolve()
    if not re.fullmatch(r"[0-9a-f]{64}", root.name):
        raise ValueError("Expected the checksum-named directory from download_history")
    content = (root / "manifest.json").read_bytes()
    manifest = json.loads(content)
    files = manifest["files"]
    if not files or not any(entry["category"] == "prices_hourly" for entry in files):
        raise ValueError("Historical manifest has no hourly price shards")
    for entry in files:
        relative = Path(entry["path"])
        path = (root / relative).resolve()
        if relative.parts != (entry["category"], relative.name) or not path.is_relative_to(root):
            raise ValueError("Invalid shard path in historical manifest")
        if path.stat().st_size != entry["bytes"]:
            raise ValueError(f"Historical shard size differs from manifest: {relative}")
    return {
        "root": str(root),
        "archive_sha256": root.name,
        "manifest_sha256": hashlib.sha256(content).hexdigest(),
        "visibility_cutoff_utc": _utc(manifest["visibility_cutoff_utc"]),
        "files": files,
    }


@contextmanager
def connect(path: Path, *, write: bool = False):
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
    target = path.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
    with closing(sqlite3.connect(target, uri=True)) as db:
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version != SCHEMA_VERSION:
            if not write or version != 0:
                raise ValueError(f"Unsupported market index schema version {version}")
            db.executescript(f"{DDL}\nPRAGMA user_version = {SCHEMA_VERSION};")
        if write:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA foreign_keys = ON")
        yield db


def record_game(db: sqlite3.Connection, game_id: str, revision: int) -> None:
    with db:
        db.execute(
            "INSERT INTO games(game_id, history_revision) VALUES (?, ?)"
            " ON CONFLICT(game_id) DO UPDATE SET history_revision = excluded.history_revision"
            " WHERE excluded.history_revision > games.history_revision",
            (game_id, revision),
        )


def register_archive(db: sqlite3.Connection, game_id: str, archive: dict) -> None:
    with db:
        cursor = db.execute("UPDATE games SET archive_json = ? WHERE game_id = ?", (_json(archive), game_id))
        if cursor.rowcount != 1:
            raise ValueError("Unknown game")


def has_brief(db: sqlite3.Connection, game_id: str, round_id: str, revision: int) -> bool:
    return db.execute(
        "SELECT 1 FROM briefs WHERE game_id = ? AND round_id = ? AND history_revision = ?",
        (game_id, round_id, revision),
    ).fetchone() is not None


def record_brief(db: sqlite3.Connection, game_id: str, round_id: str, revision: int,
                 payload: dict, seen: datetime) -> None:
    with db:
        db.execute(
            "INSERT INTO briefs(game_id, round_id, delivery_day, gate_utc, history_revision,"
            " first_seen_utc, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(game_id, round_id, history_revision) DO NOTHING",
            (game_id, round_id, _day(payload["delivery_day"]), _utc(payload["simulated_gate_at"]),
             revision, _utc(seen), _json(payload)),
        )


DAY_SECTIONS = ("outlook", "market", "realised_fundamentals", "own_results")


def record_market(db: sqlite3.Connection, game_id: str, revision: int,
                  response: dict, seen: datetime) -> None:
    """Commit a whole response. Deduplicate repeated observations of each delivery day."""
    days = {_day(row["delivery_day"]): {"day": row, **{section: [] for section in DAY_SECTIONS}}
            for row in response["days"]}
    for section in DAY_SECTIONS:
        for row in response.get(section, ()):
            product = _utc(row["delivery_start"])
            days[product[:10]][section].append(row)
        for payload in days.values():
            payload[section].sort(key=lambda row: _utc(row["delivery_start"]))
    observed = _utc(seen)
    with db:
        for day, payload in sorted(days.items()):
            raw = _json(payload)
            previous = db.execute(
                "SELECT history_revision, payload_json FROM releases"
                " WHERE game_id = ? AND delivery_day = ? ORDER BY id DESC LIMIT 1",
                (game_id, day),
            ).fetchone()
            if previous and (previous["history_revision"] > revision or tuple(previous) == (revision, raw)):
                continue
            meta = payload["day"]
            source_round = meta.get("source_round_id")
            data_version = meta.get("data_version")
            voided_by = meta.get("voided_by")
            release = db.execute(
                "INSERT INTO releases(game_id, delivery_day, source_round_id, history_revision,"
                " data_version, available, complete, voided_by, first_seen_utc, payload_json)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (game_id, day, str(source_round) if source_round else None, revision,
                 str(data_version) if data_version is not None else None, bool(meta["available"]),
                 bool(meta["complete"]), str(voided_by) if voided_by else None, observed, raw),
            ).lastrowid
            db.executemany(
                "INSERT INTO hourly VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ((release, _utc(row["delivery_start"]), _utc(row["delivery_end"]),
                  bool(row["realised_available"]), row.get(PRICE_COLUMNS[0]), row.get("settlement_price_eur_mwh"),
                  row.get(PRICE_COLUMNS[2]), row.get(PRICE_COLUMNS[3])) for row in payload["market"]),
            )


LATEST_RELEASE_SQL = """
    SELECT r.* FROM releases r
    JOIN (
        SELECT delivery_day, MAX(id) AS id FROM releases
        WHERE game_id = ? AND delivery_day >= ? AND delivery_day < ?
        GROUP BY delivery_day
    ) latest ON latest.id = r.id
"""

CURRENT_RELEASE_SQL = f"""
    FROM ({LATEST_RELEASE_SQL}) r
    JOIN games g ON g.game_id = r.game_id AND g.history_revision = r.history_revision
"""


def latest_market(db: sqlite3.Connection, game_id: str, start: date, end: date, *,
                  include_boundary: bool = False, competition_round: str | None = None) -> list[dict]:
    """Read the current hourly view over a half-open UTC delivery range."""
    rows = db.execute(
        f"SELECT h.*, r.source_round_id, r.history_revision, r.data_version, r.first_seen_utc"
        f" {CURRENT_RELEASE_SQL} JOIN hourly h ON h.release_id = r.id"
        " WHERE r.available AND r.voided_by IS NULL AND (? OR r.source_round_id IS NOT NULL)"
        " ORDER BY h.delivery_utc",
        (game_id, *_delivery_bounds(start, end, competition_round), include_boundary),
    )
    return [dict(row) for row in rows]


def latest_own_results(db: sqlite3.Connection, game_id: str, start: date, end: date, *,
                       competition_round: str | None = None) -> dict[str, dict]:
    """Read published team PnL from the latest valid release of each live day."""
    releases = db.execute(
        f"SELECT r.payload_json {CURRENT_RELEASE_SQL}"
        " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
        (game_id, *_delivery_bounds(start, end, competition_round)),
    )
    return {
        _utc(row["delivery_start"]): {"pnl_eur": row["pnl_eur"], "net_energy_mwh": row.get("net_energy_mwh")}
        for (payload,) in releases
        for row in json.loads(payload).get("own_results", [])
        if row.get("pnl_available") and row.get("pnl_eur") is not None
    }


def latest_oracle_context(db: sqlite3.Connection, game_id: str, start: date, end: date, *,
                          competition_round: str | None = None) -> dict:
    """Read per-hour outlook, realised fundamentals, and per-day MW limits from live SQLite."""
    bounds = _delivery_bounds(start, end, competition_round)
    releases = db.execute(
        f"SELECT r.delivery_day, r.payload_json {CURRENT_RELEASE_SQL}"
        " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
        (game_id, *bounds),
    )
    outlook_by_hour: dict[str, dict] = {}
    realised_by_hour: dict[str, dict] = {}
    for _, payload_str in releases:
        payload = json.loads(payload_str)
        for row in payload.get("outlook") or []:
            key = row.get("delivery_start") or row.get("delivery_utc")
            if key:
                outlook_by_hour[_utc(key)] = row
        for row in payload.get("realised_fundamentals") or []:
            key = row.get("delivery_start") or row.get("delivery_utc")
            if key and row.get("realised_available", True):
                realised_by_hour[_utc(key)] = row

    briefs = db.execute(
        "SELECT b.delivery_day, b.payload_json FROM briefs b"
        " JOIN (SELECT delivery_day, MAX(id) AS id FROM briefs"
        "       WHERE game_id = ? AND delivery_day >= ? AND delivery_day < ?"
        "       GROUP BY delivery_day) latest ON latest.id = b.id",
        (game_id, *bounds),
    )
    caps_by_day: dict[str, tuple[float, float]] = {}
    for delivery_day, payload_str in briefs:
        lim = json.loads(payload_str).get("order_constraints") or {}
        buy = lim.get("max_buy_mw_per_product")
        sell = lim.get("max_sell_mw_per_product")
        if buy is not None or sell is not None:
            b = float(buy if buy is not None else sell)
            s = float(sell if sell is not None else buy)
            caps_by_day[delivery_day] = (b, s)

    return {
        "outlook": outlook_by_hour,
        "realised": realised_by_hour,
        "caps_by_day": caps_by_day,
    }


def _arrow_rows(rows: list[sqlite3.Row], schema: pa.Schema) -> pa.Table:
    # SQLite stores UTC timestamps as sortable ISO strings. Export native Arrow types.
    converters = {TIMESTAMP: datetime.fromisoformat, pa.date32(): date.fromisoformat, pa.bool_(): bool}
    values = {}
    for field in schema:
        convert = converters.get(field.type)
        values[field.name] = [
            convert(row[field.name]) if convert and row[field.name] is not None else row[field.name]
            for row in rows
        ]
    return pa.Table.from_pydict(values, schema=schema)


def export_snapshot(db: sqlite3.Connection, target: Path, game_id: str, *,
                    competition_round: str | None = None) -> Path:
    """Publish an immutable snapshot of committed data using one SQLite read transaction."""
    start, end = competition_round_bounds(competition_round)
    target.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".export-", dir=target) as staging:
        stage = Path(staging)
        db.execute("BEGIN")
        try:
            game = db.execute("SELECT * FROM games WHERE game_id = ?", (game_id,)).fetchone()
            if game is None:
                raise ValueError("Unknown game")
            archive = json.loads(game["archive_json"]) if game["archive_json"] else None
            for name, (query, schema) in EXPORTS.items():
                rows = db.execute(query, (game_id, start.isoformat(), end.isoformat()))
                with pq.ParquetWriter(stage / f"{name}.parquet", schema, compression="zstd") as writer:
                    while batch := rows.fetchmany(16_384):
                        writer.write_table(_arrow_rows(batch, schema))
        finally:
            db.rollback()
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "game_id": game_id,
            "history_revision": game["history_revision"],
            "archive": archive,
            "live_files": {name: f"{name}.parquet" for name in EXPORTS},
        }
        if competition_round is not None:
            manifest["competition_round"] = {
                "id": competition_round,
                "delivery_from": start.isoformat(),
                "delivery_to_exclusive": end.isoformat(),
            }
        (stage / "manifest.json").write_text(_json(manifest) + "\n", encoding="utf-8")
        published = target / uuid4().hex
        stage.rename(published)
    return published


class MarketSnapshot:
    """Projected Arrow scans of the pinned historical archive and live observations."""

    def __init__(self, root: Path):
        self.root = root
        self.manifest = json.loads((root / "manifest.json").read_bytes())
        if self.manifest["schema_version"] != SCHEMA_VERSION:
            raise ValueError("Unsupported market snapshot schema version")

    def history(self, category: str, *, columns: list[str] | None = None,
                where: ds.Expression | None = None, archive_root: Path | None = None):
        """Scan one original category, optionally using a relocated copy of the archive."""
        archive = self.manifest["archive"]
        if archive is None:
            raise ValueError("Snapshot was exported before the archive was registered")
        root = archive_root or Path(archive["root"])
        digest = hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest()
        if digest != archive["manifest_sha256"]:
            raise ValueError("Historical manifest differs from the pinned snapshot")
        paths = [str(root / entry["path"]) for entry in archive["files"] if entry["category"] == category]
        if not paths:
            raise ValueError(f"Unknown archive category {category!r}")
        return ds.dataset(paths, format="parquet").to_batches(columns=columns, filter=where)

    def live(self, table: str, *, columns: list[str] | None = None, where: ds.Expression | None = None,
             competition_round: str | None = None):
        """Scan captured versions, including pending and voided releases."""
        path = self.root / self.manifest["live_files"][table]
        if competition_round is not None:
            start, end = competition_round_bounds(competition_round)
            window = (ds.field("delivery_day") >= start) & (ds.field("delivery_day") < end)
            where = window if where is None else where & window
        return ds.dataset(path, format="parquet").to_batches(columns=columns, filter=where)

    def live_market(self, start: date, end: date, *, seen_by: datetime | None = None,
                    include_boundary: bool = False, columns: list[str] | None = None,
                    competition_round: str | None = None):
        """Scan the latest eligible release per day, then project its hourly rows."""
        round_start, round_end = competition_round_bounds(competition_round)
        start, end = max(start, round_start), min(end, round_end)
        days = (ds.field("delivery_day") >= start) & (ds.field("delivery_day") < end)
        eligible = days
        if seen_by is not None:
            eligible = eligible & (ds.field("first_seen_utc") <= datetime.fromisoformat(_utc(seen_by)))
        latest = {}
        fields = ["release_id", "delivery_day", "available", "voided_by", "history_revision", "source_round_id"]
        for batch in self.live("releases", columns=fields, where=eligible):
            for row in batch.to_pylist():
                day = row["delivery_day"]
                if day not in latest or row["release_id"] > latest[day]["release_id"]:
                    latest[day] = row
        release_ids = [
            row["release_id"] for row in latest.values()
            if row["available"] and row["voided_by"] is None
            and (include_boundary or row["source_round_id"] is not None)
            and (seen_by is not None or row["history_revision"] == self.manifest["history_revision"])
        ]
        if not release_ids:
            return iter(())
        return self.live("hourly", columns=columns, where=days & ds.field("release_id").isin(release_ids))
