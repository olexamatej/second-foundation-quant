"""Read round provenance and our own order settlement from dashboard data."""

from __future__ import annotations

import json
import math
from pathlib import Path

from sf_harness.market_index import connect

if __package__:
    from .live_pair import live_log_records, logged_strategy
    from .market import DEPLOYED_STRATEGIES
else:
    from live_pair import live_log_records, logged_strategy
    from market import DEPLOYED_STRATEGIES


ROUND_API = "api/agent/v1/rounds"


def _active_game(db) -> str | None:
    row = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        row = db.execute("SELECT game_id FROM briefs ORDER BY id DESC LIMIT 1").fetchone()
    return row["game_id"] if row else None


def rounds_for_day(path: Path, day: str) -> dict:
    """Find indexed and brief-only rounds for a day in the active game."""
    game = None
    rounds = []
    if path.is_file():
        with connect(path) as db:
            db.execute("BEGIN")
            game = _active_game(db)
            rounds = [
                {"round_id": rid, "path": f"{ROUND_API}/{rid}"}
                for (rid,) in db.execute(
                    "SELECT source_round_id FROM releases WHERE game_id=? AND delivery_day=? AND source_round_id IS NOT NULL"
                    " UNION SELECT round_id FROM briefs WHERE game_id=? AND delivery_day=? ORDER BY 1",
                    (game, day, game, day),
                )
            ]
    return {"day": day, "game_id": game, "rounds": rounds}


def _round_index(path: Path, round_id: str) -> dict | None:
    if not path.is_file():
        return None
    with connect(path) as db:
        db.execute("BEGIN")
        identity = db.execute(
            "SELECT game_id, delivery_day, history_revision, first_seen_utc FROM releases WHERE source_round_id=?"
            " UNION ALL SELECT game_id, delivery_day, history_revision, first_seen_utc FROM briefs WHERE round_id=?"
            " ORDER BY history_revision DESC, first_seen_utc DESC LIMIT 1",
            (round_id, round_id),
        ).fetchone()
        if identity is None:
            return None
        game, day, revision, _ = identity
        release = db.execute(
            "SELECT * FROM releases WHERE game_id=? AND source_round_id=? AND history_revision=? ORDER BY id DESC LIMIT 1",
            (game, round_id, revision),
        ).fetchone()
        brief = db.execute(
            "SELECT gate_utc, first_seen_utc, payload_json FROM briefs WHERE game_id=? AND round_id=? AND history_revision=?",
            (game, round_id, revision),
        ).fetchone()
        latest = db.execute(
            "SELECT r.id, g.history_revision FROM releases r JOIN games g USING (game_id)"
            " WHERE r.game_id=? AND r.delivery_day=? ORDER BY r.id DESC LIMIT 1",
            (game, day),
        ).fetchone()
        current = bool(
            release and latest and release["id"] == latest["id"]
            and revision == latest["history_revision"] and release["available"] and not release["voided_by"]
        )
        active_game = game == _active_game(db)

    payload = json.loads(release["payload_json"]) if release else {}
    published = [
        h["pnl_eur"] for h in payload.get("own_results", [])
        if h.get("pnl_available") and h.get("pnl_eur") is not None
    ]
    release_meta = None
    if release:
        release_meta = {
            "data_version": release["data_version"],
            "first_seen_utc": release["first_seen_utc"],
            "available": bool(release["available"]),
            "complete": bool(release["complete"]),
            "voided_by": release["voided_by"],
            "published_team_hours": len(published),
            "published_team_pnl_eur": math.fsum(published) if published else None,
        }
    brief_data = json.loads(brief["payload_json"]) if brief else {}
    return {
        "game_id": game,
        "round_id": round_id,
        "day": day,
        "history_revision": revision,
        "active_game": active_game,
        "current_release": current,
        "brief": {
            "gate_utc": brief["gate_utc"],
            "first_seen_utc": brief["first_seen_utc"],
            "order_constraints": brief_data.get("order_constraints"),
            "products": brief_data.get("products"),
            "outlook": brief_data.get("outlook"),
        } if brief else None,
        "release": release_meta,
    }


def _round_logs(logs: Path, round_id: str) -> tuple[dict | None, dict | None]:
    book = None
    for row in live_log_records(logs / "bot.jsonl"):
        revision = row.get("revision")
        if row["round"] == round_id and type(revision) is int and not row.get("dry_run"):
            if book is None or revision >= book["revision"]:
                book = row
    receipt = None
    for row in live_log_records(logs / "pnl.jsonl"):
        if row["round"] == round_id and type(row.get("revision")) is int:
            receipt = row
    return book, receipt


def _submission(book: dict | None, round_id: str) -> dict | None:
    if book is None:
        return None
    return {
        "revision": book["revision"],
        "logged_utc": book.get("utc"),
        "strategy": logged_strategy(book) or DEPLOYED_STRATEGIES.get(round_id),
        "order_count": book.get("n_orders"),
    }


def round_context(path: Path, logs: Path, round_id: str) -> dict | None:
    context = _round_index(path, round_id)
    if context is None:
        return None
    book, receipt = _round_logs(logs, round_id)
    day = context["day"]
    links = {"execution": f"{ROUND_API}/{round_id}/execution"}
    if context["active_game"] and context["current_release"]:
        links.update(
            market=f"api/market/analysis?day={day}",
            oracle_gap=f"api/agent/v1/oracle-gap?end={day}&days=1",
        )
    # These data sources are keyed by delivery date, including when a day was replayed or replaced.
    related_day = {}
    if context["active_game"]:
        related_day = {
            "teams": f"api/teams/day?day={day}",
            "weather": f"api/weather?source=live&end={day}&days=1",
            "saved_replay_window": f"api/market/replay/window_{day}_1",
        }
    return {
        **context,
        "submission": _submission(book, round_id),
        "has_settlement_receipt": receipt is not None,
        "links": links,
        "related_by_delivery_day": related_day,
    }


def _settled_order(order: dict, day: str) -> dict:
    hour = str(order.get("hour"))
    hour_utc = int(hour) if hour.isascii() and hour.isdecimal() and len(hour) <= 2 and int(hour) < 24 else None
    return {
        "hour_utc": hour_utc,
        "delivery_utc": f"{day}T{hour_utc:02d}:00:00.000000+00:00" if hour_utc is not None else None,
        "side": order.get("side"),
        "limit_price_eur_mwh": order.get("price"),
        "submitted_mw": order.get("mw"),
        "filled_mw": order.get("filled"),
        "day_ahead_price_eur_mwh": order.get("da"),
        "realised_price_eur_mwh": order.get("realised"),
        "pnl_eur": order.get("pnl"),
    }


def round_execution(path: Path, logs: Path, round_id: str) -> dict | None:
    context = _round_index(path, round_id)
    if context is None:
        return None
    book, receipt = _round_logs(logs, round_id)
    submission = _submission(book, round_id)
    release = context["release"] or {}
    result = {
        "game_id": context["game_id"],
        "round_id": round_id,
        "day": context["day"],
        "history_revision": context["history_revision"],
        "data_version": release.get("data_version"),
        "index_voided_by": release.get("voided_by"),
        "indexed_team_pnl_eur": release.get("published_team_pnl_eur"),
        "indexed_team_hours": release.get("published_team_hours"),
        "submission": submission,
        "status": "submitted" if submission else "unavailable",
        "settlement": None,
    }
    if result["index_voided_by"]:
        result["status"] = "voided"
    if receipt is None:
        return result

    matched_revision = receipt["revision"] == book["revision"] if book else None
    indexed = result["indexed_team_pnl_eur"]
    recorded = receipt.get("pnl_eur")
    pnl_matches = None
    if context["current_release"] and release["complete"] and indexed is not None and isinstance(recorded, (int, float)):
        pnl_matches = math.isclose(indexed, recorded, rel_tol=0, abs_tol=0.005)
    if receipt.get("voided_by") or result["index_voided_by"]:
        status = "voided"
    elif matched_revision is False:
        status = "revision_mismatch"
    elif matched_revision and pnl_matches:
        status = "reconciled"
    else:
        status = "logged_settlement"

    orders = receipt.get("hours")
    result.update(
        status=status,
        settlement={
            "revision": receipt["revision"],
            "logged_utc": receipt.get("logged_utc"),
            "strategy_label": receipt.get("strategy"),
            "voided_by": receipt.get("voided_by"),
            "matches_submission_revision": matched_revision,
            "pnl_matches_index": pnl_matches,
            "pnl_eur": recorded,
            "traded_mwh": receipt.get("traded_mwh"),
            "hit_rate": receipt.get("hit_rate"),
            "fill_rate": receipt.get("fill_rate"),
            "order_count": receipt.get("n_orders"),
            "orders": [_settled_order(o, context["day"]) for o in orders] if orders is not None else None,
        },
    )
    return result
