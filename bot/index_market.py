"""Read-only market feed polling and snapshot export."""

from __future__ import annotations

import argparse
import fcntl
import logging
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kit"))
sys.path.insert(0, str(ROOT))

from sf_hackathon_client import APIError, GameClient, download_history
from sf_harness.market_index import (
    LATEST_RELEASE_SQL,
    connect,
    export_snapshot,
    has_brief,
    read_archive,
    record_brief,
    record_game,
    record_market,
    record_order_book,
    record_round_status,
    register_archive,
)

LOG = logging.getLogger("market-index")
DAY = timedelta(days=1)
ORDER_POLL_SECONDS = 5
DEFAULT_INDEX = ROOT / "data" / "market_index" / "live.sqlite3"


def fetch_archive(url: str, key: str, history: Path, local_archive: Path | None, game_id: str):
    if local_archive is not None:
        return read_archive(local_archive)
    with GameClient(url, key, timeout=5, max_retries=0) as client:
        summary = download_history(client, history)
    if summary.game_id != game_id:
        raise ValueError("The active game changed during history download")
    return read_archive(summary.destination)


def catchup_window(db, game_id: str, revision: int, archive_start: date | None,
                   recent: set[date], after: date | None) -> tuple[date, date] | None:
    """Find a bounded window of missing, incomplete or superseded dates."""
    bounds = db.execute(
        "SELECT MIN(delivery_day), MAX(delivery_day) FROM releases WHERE game_id = ?", (game_id,)
    ).fetchone()
    if bounds[0] is None:
        return None
    earliest, latest = map(date.fromisoformat, bounds)
    start = min(earliest, archive_start) if archive_start is not None else earliest
    end = latest + DAY
    indexed = {
        date.fromisoformat(row["delivery_day"]): row
        for row in db.execute(
            f"SELECT delivery_day, history_revision, available, complete, voided_by FROM ({LATEST_RELEASE_SQL})",
            (game_id, start.isoformat(), end.isoformat()),
        )
    }
    pending = []
    while start < end:
        row = indexed.get(start)
        if start not in recent and (
            row is None or row["history_revision"] < revision
            or (row["available"] and not row["complete"] and row["voided_by"] is None)
        ):
            pending.append(start)
        start += DAY
    if not pending:
        return None

    start = next((day for day in pending if after is None or day >= after), pending[0])
    stop = start + DAY
    while stop < min(start + 3 * DAY, end) and stop not in recent:
        stop += DAY
    return start, stop


class Poller:
    def __init__(self, db, client: GameClient):
        self.db = db
        self.client = client
        self.game_id = None
        self.archive_start = None
        self.after = None
        self.book_round = None
        self.next_book_poll = 0.0

    def poll(self, status: dict) -> None:
        game = status.get("game")
        if not game:
            return
        game_id = str(game["id"])
        revision = game["history_revision"]
        if self.game_id != game_id:
            self.after = None
            saved = self.db.execute(
                "SELECT json_extract(archive_json, '$.visibility_cutoff_utc') FROM games WHERE game_id = ?",
                (game_id,),
            ).fetchone()
            self.archive_start = date.fromisoformat(saved[0][:10]) if saved and saved[0] else None
            LOG.info("Capturing published data for game %s", game_id)
        self.game_id = game_id
        record_game(self.db, game_id, revision)
        record_round_status(self.db, game_id, status, datetime.now(timezone.utc))
        current = status.get("current_round")
        if current and current["state"] == "open":
            round_id = str(current["id"])
            if not has_brief(self.db, game_id, round_id, revision):
                try:
                    brief = self.client.get_round_brief(round_id)
                except APIError as error:
                    if error.retry_after is not None or error.status_code not in (404, 409):
                        raise
                else:
                    record_brief(self.db, game_id, round_id, revision, brief, datetime.now(timezone.utc))
        response = self.client.get_round_data()
        self.record_response(game_id, revision, response)
        recent = {date.fromisoformat(str(row["delivery_day"])) for row in response["days"]}
        window = catchup_window(self.db, game_id, revision, self.archive_start, recent, self.after)
        if window:
            start, stop = window
            response = self.client.get_round_data(delivery_from=start, delivery_to=stop)
            self.record_response(game_id, revision, response)
            self.after = stop

        target = (game_id, str(current["id"]), revision) if current and current["state"] == "open" else None
        previous = self.book_round
        if target:
            self.poll_book(target)
        else:
            self.book_round = None
        if previous and previous != target and previous[0] == game_id and previous[2] == revision:
            self.capture_book(previous)

    def poll_book(self, target: tuple[str, str, int]) -> None:
        now = time.monotonic()
        if target == self.book_round and now < self.next_book_poll:
            return
        self.book_round = target
        self.next_book_poll = now + ORDER_POLL_SECONDS
        self.capture_book(target)

    def capture_book(self, target: tuple[str, str, int]) -> None:
        try:
            book = self.client.get_orders(target[1])
        except APIError as error:
            if error.retry_after is not None or error.status_code not in (404, 409):
                raise
        else:
            record_order_book(self.db, *target, book, datetime.now(timezone.utc))

    def record_response(self, game_id: str, revision: int, response: dict) -> None:
        if response.get("game_id") is not None and str(response["game_id"]) != game_id:
            raise ValueError("Active game changed while fetching market data")
        record_market(self.db, game_id, revision, response, datetime.now(timezone.utc))


def watch(args) -> None:
    key = os.environ.get("SF_HACKATHON_API_KEY")
    if not key:
        raise ValueError("Set SF_HACKATHON_API_KEY, for example with uv run --env-file .env")
    url = os.environ.get("SF_HACKATHON_API_URL", "https://hackathon.ana.secfo.dev")
    path = args.db.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("An indexer is already watching this database") from None
        with (
            connect(path, write=True) as db,
            GameClient(url, key, timeout=5, max_retries=0) as client,
            ThreadPoolExecutor(max_workers=1) as worker,
        ):
            poller = Poller(db, client)
            archive_task = None
            archive_game = None
            archive_retry_at = 0.0
            while True:
                delay = args.interval
                try:
                    status = client.get_game_status()
                    game = status.get("game")
                    if game:
                        game_id = str(game["id"])
                        if archive_game != game_id and (archive_task is None or archive_task.done()):
                            archive_game, archive_task, archive_retry_at = game_id, None, 0.0
                        if archive_game == game_id and archive_task is None and time.monotonic() >= archive_retry_at:
                            archive_task = worker.submit(fetch_archive, url, key, args.history, args.archive, game_id)
                    poller.poll(status)
                except APIError as error:
                    if args.once or error.status_code in (401, 403):
                        raise
                    delay = max(delay, error.retry_after or 0)
                    LOG.warning("API read deferred (status=%s code=%s)", error.status_code, error.code)
                if archive_task is not None and (args.once or archive_task.done()):
                    try:
                        archive = archive_task.result()
                    except (APIError, OSError, ValueError) as error:
                        archive_task = None
                        if args.once:
                            raise
                        retry_after = getattr(error, "retry_after", None) or 0
                        archive_retry_at = time.monotonic() + max(30, retry_after)
                        LOG.warning("Historical archive registration deferred (%s)", type(error).__name__)
                    else:
                        register_archive(db, archive_game, archive)
                        if poller.game_id == archive_game:
                            poller.archive_start = date.fromisoformat(archive["visibility_cutoff_utc"][:10])
                        # History is registered until the active game changes.
                        archive_retry_at = math.inf
                        archive_task = None
                        LOG.info("Registered history %s for game %s", archive["archive_sha256"], archive_game)
                if args.once:
                    if not poller.game_id:
                        raise ValueError("The API did not report an active game")
                    print(poller.game_id)
                    return
                time.sleep(delay)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_INDEX)
    commands = parser.add_subparsers(dest="command", required=True)
    live = commands.add_parser("watch", help="Poll the game API with read-only requests")
    live.add_argument("--history", type=Path, default=ROOT / "data" / "history")
    live.add_argument("--archive", type=Path, help="Explicit checksum-named archive to use for this game")
    live.add_argument("--interval", type=float, default=2.0)
    live.add_argument("--once", action="store_true", help="Poll once and wait for archive registration")
    snapshot = commands.add_parser("snapshot", help="Export an immutable Parquet snapshot")
    snapshot.add_argument("--game", required=True)
    snapshot.add_argument("--output", type=Path, default=DEFAULT_INDEX.parent / "snapshots")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        if args.command == "watch":
            if not math.isfinite(args.interval) or args.interval < 1:
                raise ValueError("The polling interval must be at least one second")
            watch(args)
        else:
            with connect(args.db) as db:
                print(export_snapshot(db, args.output, args.game))
    except APIError as error:
        LOG.error("API request failed (status=%s code=%s type=%s)",
                  error.status_code, error.code, type(error).__name__)
        return 1
    except (OSError, ValueError) as error:
        LOG.error("%s", error)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
