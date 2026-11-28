"""Match replay rounds to the strategy that actually submitted the settled book."""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path

from sf_harness.market_index import CURRENT_RELEASE_SQL, connect


def live_log_records(path: Path):
    try:
        with path.open(encoding="utf-8") as source:
            for line in source:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("round"), str):
                    yield row
    except OSError:
        return


def logged_strategy(book: dict) -> str | None:
    if "resubmitting v0 book" in (book.get("error") or ""):
        return "v0"
    return book.get("strategy")


def settled_bot_results(database: Path, logs: Path, days: list[str], snapshot: dict) -> dict:
    """Require the same round, market release and accepted revision before pairing."""
    submitted = {}
    for row in live_log_records(logs / "bot.jsonl"):
        revision = row.get("revision")
        if type(revision) is int and not row.get("dry_run"):
            previous = submitted.get(row["round"])
            if previous is None or revision >= previous["revision"]:
                submitted[row["round"]] = row
    settled = {row["round"]: row for row in live_log_records(logs / "pnl.jsonl") if type(row.get("revision")) is int}
    replayed = dict(zip(days, snapshot["rounds"], strict=True))
    actual = {}
    with connect(database) as db:
        rows = db.execute(
            f"""SELECT r.delivery_day,r.source_round_id,r.data_version,r.payload_json
                {CURRENT_RELEASE_SQL}
                WHERE r.history_revision=? AND r.available AND r.complete AND r.voided_by IS NULL""",
            (snapshot["game"], days[0], str(date.fromisoformat(days[-1]) + timedelta(days=1)), snapshot["revision"]),
        )
        for day, round_id, version, payload in rows:
            expected = replayed.get(day)
            if expected is None or (round_id, version) != (expected[0], expected[2]):
                continue
            receipt = settled.get(round_id, {})
            book = submitted.get(round_id)
            if book is None or book["revision"] != receipt.get("revision") or receipt.get("voided_by"):
                continue
            strategy = logged_strategy(book)
            own = json.loads(payload).get("own_results", [])
            values = [h["pnl_eur"] for h in own if h.get("pnl_available") and h.get("pnl_eur") is not None]
            total = math.fsum(values)
            reported = receipt.get("pnl_eur")
            if values and strategy and isinstance(reported, (int, float)) and math.isclose(total, reported, rel_tol=0, abs_tol=0.005):
                actual[day] = (strategy, total)
    return actual


def _live_logs_path(market_db: Path) -> Path:
    """Resolve live logs for repo checkouts and the dashboard container."""
    candidates = (
        Path("/runs/live"),
        market_db.parent / "live",
        market_db.parent.parent / "live",
        market_db.parent.parent / "runs" / "live",
    )
    return next((p for p in candidates if (p / "bot.jsonl").is_file()), candidates[-1])


def settled_strategy_labels(database: Path, logs: Path, days: list[str]) -> dict[str, str]:
    """Map delivery days to reconciled strategy names, not deployment-name guesses."""
    submitted = {}
    for row in live_log_records(logs / "bot.jsonl"):
        revision = row.get("revision")
        if type(revision) is int and not row.get("dry_run"):
            previous = submitted.get(row["round"])
            if previous is None or revision >= previous["revision"]:
                submitted[row["round"]] = row
    settled = {
        row["round"]: row for row in live_log_records(logs / "pnl.jsonl")
        if type(row.get("revision")) is int
    }
    if not submitted or not settled:
        return {}
    result = {}
    with connect(database) as db:
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return {}
        for day, round_id, payload in db.execute(
            f"""SELECT r.delivery_day,r.source_round_id,r.payload_json
                {CURRENT_RELEASE_SQL}
                WHERE r.available AND r.complete AND r.voided_by IS NULL""",
            (game[0], days[0], str(date.fromisoformat(days[-1]) + timedelta(days=1))),
        ):
            book = submitted.get(round_id)
            receipt = settled.get(round_id)
            if book is None or receipt is None or book["revision"] != receipt["revision"] or receipt.get("voided_by"):
                continue
            strategy = logged_strategy(book)
            values = [
                h["pnl_eur"] for h in json.loads(payload).get("own_results", [])
                if h.get("pnl_available") and h.get("pnl_eur") is not None
            ]
            reported = receipt.get("pnl_eur")
            if values and strategy and isinstance(reported, (int, float)) and math.isclose(
                math.fsum(values), reported, rel_tol=0, abs_tol=0.005
            ):
                result[day] = strategy
    return result


def paired_result(result: dict, actual: dict) -> dict | None:
    days = [day for day, (bot, _) in actual.items() if bot == result["bot"]]
    if not days:
        return None
    matched = set(days)
    return {
        "days": sorted(days),
        "live_eur": math.fsum(actual[day][1] for day in days),
        "replay_eur": math.fsum(h["pnl_eur"] for h in result["hours"] if h["delivery_utc"][:10] in matched),
    }
