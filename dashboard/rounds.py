"""Join team-only live capture and execution logs by exchange round ID."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from pathlib import Path


def log_rows(path: Path, round_id: str | None = None, *, accepted_only: bool = False) -> dict[str, dict]:
    rows = {}
    try:
        with path.open(encoding="utf-8") as source:
            for line in source:
                # The bot can append while a request is reading the file.
                if not line.endswith("\n"):
                    break
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(row, dict):
                    continue
                rid = row.get("round")
                if rid and (round_id is None or rid == round_id) and not row.get("dry_run") and (
                    not accepted_only or row.get("revision") is not None
                ):
                    rows[rid] = row
    except FileNotFoundError:
        pass
    return rows


def index_rows(path: Path, round_id: str | None) -> tuple[dict | None, dict[str, dict]]:
    if not path.is_file():
        return None, {}

    from sf_harness.market_index import connect

    rounds: dict[str, dict] = {}
    with connect(path) as db:
        db.execute("BEGIN")
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        current = None
        if "round_status" in tables:
            row = db.execute("SELECT * FROM round_status ORDER BY observed_utc DESC LIMIT 1").fetchone()
            if row:
                current = {**json.loads(row["payload_json"]), "observed_utc": row["observed_utc"]}
                active = current["round"]
                if active and (round_id is None or active["id"] == round_id):
                    rounds[active["id"]] = {"day": active.get("delivery_day"), "status": active}

        def read(table: str, id_column: str, fields: str, conditions: str = "1"):
            where = conditions + (f" AND {id_column} = ?" if round_id else "")
            return db.execute(
                f"SELECT {id_column} AS round_id, {fields} FROM {table} WHERE {where}",
                (round_id,) if round_id else (),
            )

        detail = ", payload_json" if round_id else ""
        if "round_windows" in tables:
            for row in read("round_windows", "round_id", "payload_json", "rowid IN ("
                            "SELECT MAX(rowid) FROM round_windows GROUP BY round_id)"):
                status = json.loads(row["payload_json"])
                entry = rounds.setdefault(row["round_id"], {})
                entry.update(day=status.get("delivery_day"))
                if round_id:
                    entry["status"] = status
        for row in read(
            "briefs", "round_id", f"delivery_day, gate_utc, first_seen_utc{detail}",
            "id IN (SELECT MAX(id) FROM briefs GROUP BY round_id)",
        ):
            entry = rounds.setdefault(row["round_id"], {})
            entry.update(day=row["delivery_day"], gate_utc=row["gate_utc"])
            if round_id:
                entry.update(brief=json.loads(row["payload_json"]), brief_seen_utc=row["first_seen_utc"])

        for row in read(
            "releases", "source_round_id",
            "delivery_day, first_seen_utc, voided_by, available, complete, data_version,"
            " history_revision = (SELECT history_revision FROM games WHERE games.game_id = releases.game_id)"
            " AND id = (SELECT MAX(new.id) FROM releases new WHERE new.game_id = releases.game_id"
            f" AND new.delivery_day = releases.delivery_day) AS current_release{detail}",
            "id IN (SELECT MAX(id) FROM releases WHERE source_round_id IS NOT NULL GROUP BY source_round_id)",
        ):
            entry = rounds.setdefault(row["round_id"], {})
            entry.update(day=row["delivery_day"], voided=bool(row["voided_by"]),
                         superseded=not row["current_release"] and not row["voided_by"])
            if round_id and row["current_release"] and row["available"] and not row["voided_by"]:
                entry["release"] = {
                    **json.loads(row["payload_json"]), "seen_utc": row["first_seen_utc"],
                    "complete": bool(row["complete"]), "data_version": row["data_version"],
                }

        if round_id and "order_books" in tables:
            row = db.execute(
                "SELECT * FROM order_books WHERE round_id = ? ORDER BY history_revision DESC LIMIT 1",
                (round_id,),
            ).fetchone()
            if row:
                entry = rounds.setdefault(round_id, {})
                entry["indexed_book"] = {**json.loads(row["payload_json"]), "observed_utc": row["observed_utc"]}
    return current, rounds


def list_rounds(path: Path, logs: Path) -> dict:
    current, rounds = index_rows(path, None)
    for name in ("bot", "pnl"):
        for rid, row in log_rows(logs / f"{name}.jsonl").items():
            entry = rounds.setdefault(rid, {})
            entry["day"] = entry.get("day") or row.get("day")
            entry["voided"] = bool(entry.get("voided") or row.get("voided_by"))
    rows = [{"id": rid, "day": row.get("day"), "voided": bool(row.get("voided"))}
            for rid, row in rounds.items()]
    rows.sort(key=lambda row: (row["day"] or "", row["id"]), reverse=True)
    return {"current": current, "rounds": rows}


def round_detail(path: Path, logs: Path, round_id: str) -> dict | None:
    _, rounds = index_rows(path, round_id)
    bot = log_rows(logs / "bot.jsonl", round_id).get(round_id)
    receipt = bot
    if bot and bot.get("revision") is None:
        receipt = log_rows(logs / "bot.jsonl", round_id, accepted_only=True).get(round_id)
    pnl = log_rows(logs / "pnl.jsonl", round_id).get(round_id)
    indexed = rounds.get(round_id)
    if indexed is None and bot is None and pnl is None:
        return None
    result = indexed or {}
    watcher_book = result.pop("indexed_book", None)
    voided = bool(result.get("voided") or (pnl and pnl.get("voided_by")))
    result.update(id=round_id, day=result.get("day") or (bot or {}).get("day") or (pnl or {}).get("day"),
                  voided=voided)

    # The organizer's current read wins ties. A newer receipt can arrive before the indexer's next poll.
    books = []
    if pnl is not None and pnl.get("revision") is not None:
        books.append({"revision": pnl["revision"], "source": "results"})
    if receipt is not None:
        books.append({**{key: receipt.get(key) for key in ("revision", "accepted_at", "orders")},
                      "observed_utc": receipt.get("utc"), "source": "receipt"})
    if watcher_book is not None:
        books.append({**watcher_book, "source": "index"})
    book = max(reversed(books), key=lambda candidate: candidate["revision"], default=None)
    matching_pnl = pnl and (book is None or book["revision"] == pnl.get("revision"))
    if book and receipt and receipt["revision"] == book["revision"]:
        book["accepted_at"] = book.get("accepted_at") or receipt.get("accepted_at")
        book["strategy_fingerprint"] = receipt.get("strategy_fingerprint")
    if book and book.get("orders") is None and matching_pnl and isinstance(pnl.get("hours"), list):
        book["orders"] = [
            {"delivery_utc": order.get("delivery_utc") or f"{result['day']}T{order['hour']}:00:00+00:00", "side": order.get("side"),
             "price_eur_mwh": order.get("price"), "volume_mw": order.get("mw")}
            for order in pnl["hours"]
        ] if result["day"] else None

    if voided:
        result.pop("release", None)
    usable_pnl = matching_pnl and not voided and not result.get("superseded")
    if usable_pnl and book and book.get("orders"):
        fills = defaultdict(deque)
        for order in pnl.get("hours") or []:
            key = order["hour"], order.get("side"), order.get("price"), order.get("mw")
            fills[key].append(order)
        orders = []
        for order in book["orders"]:
            key = (order["delivery_utc"][11:13], order["side"], order["price_eur_mwh"], order["volume_mw"])
            execution = fills[key].popleft() if fills[key] else None
            orders.append({**order, **{key: execution.get(key) for key in ("filled", "da", "realised", "pnl")}} if execution else order)
        book["orders"] = orders
    return {
        **result, "book": book,
        "bot": {key: bot.get(key) for key in ("utc", "error", "n_orders", "decide_s", "feeds", "revision")} if bot else None,
        "results": {**{key: pnl.get(key) for key in ("pnl_eur", "traded_mwh", "logged_utc")},
                    "complete": pnl.get("complete", True)} if usable_pnl else None,
    }
