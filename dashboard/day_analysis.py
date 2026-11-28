"""Read the latest live delivery day and attribute actual team PnL by hour."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from sf_harness.market_index import CURRENT_RELEASE_SQL, connect
from sf_harness.oracle_core import decompose_fundamentals

if __package__:
    from .live_pair import _live_logs_path, settled_strategy_labels
    from .market import DEPLOYED_STRATEGIES, _canonical_hour_iso
else:
    from live_pair import _live_logs_path, settled_strategy_labels
    from market import DEPLOYED_STRATEGIES, _canonical_hour_iso


def live_day_analysis(path: Path, day: date | None) -> dict | None:
    """Keep prices, fundamentals, and fills on one release and gate limits on its round."""
    if not path.is_file():
        return None
    start, stop = (day, day + timedelta(days=1)) if day else (date.min, date.max)
    with connect(path) as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return None

        release = db.execute(
            f"SELECT r.* {CURRENT_RELEASE_SQL}"
            " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL"
            " ORDER BY EXISTS (SELECT 1 FROM hourly h WHERE h.release_id = r.id AND h.realised_available) DESC,"
            " r.delivery_day DESC LIMIT 1",
            (game["game_id"], start.isoformat(), stop.isoformat()),
        ).fetchone()
        if release is None:
            return None
        brief_row = db.execute(
            "SELECT gate_utc, payload_json FROM briefs WHERE game_id = ? AND round_id = ? AND history_revision = ?",
            (game["game_id"], release["source_round_id"], release["history_revision"]),
        ).fetchone()
        market = db.execute(
            "SELECT delivery_utc, realised_available, spread_eur_mwh, day_ahead_price_eur_mwh,"
            " realised_price_eur_mwh, day_ahead_volume_mw FROM hourly WHERE release_id = ? ORDER BY delivery_utc",
            (release["id"],),
        ).fetchall()

    live_logs = _live_logs_path(path)
    payload = json.loads(release["payload_json"])
    brief = json.loads(brief_row["payload_json"]) if brief_row else {}
    outlook = _by_hour(brief.get("outlook") or payload.get("outlook", []))
    realised = _by_hour([row for row in payload.get("realised_fundamentals", []) if row.get("realised_available")])
    team = _by_hour([row for row in payload.get("own_results", []) if row.get("pnl_available")])

    rows = []
    for hour in market:
        row = dict(hour)
        key = _canonical_hour_iso(row["delivery_utc"])
        row["realised_available"] = bool(row["realised_available"])
        if not row["realised_available"]:
            row["realised_price_eur_mwh"] = row["spread_eur_mwh"] = None
        result = team.get(key, {})
        energy = result.get("net_energy_mwh")
        spread = row["spread_eur_mwh"]
        row.update(
            pnl_eur=result.get("pnl_eur"),
            net_energy_mwh=energy,
            pnl_from_spread_eur=energy * spread if energy is not None and spread is not None else None,
            spread_components_eur_mwh=decompose_fundamentals(spread, outlook.get(key), realised.get(key)),
        )
        rows.append(row)

    return {
        "day": release["delivery_day"],
        "round_id": release["source_round_id"],
        "strategy": settled_strategy_labels(path, live_logs, [release["delivery_day"]]).get(release["delivery_day"]) or DEPLOYED_STRATEGIES.get(release["source_round_id"]),
        "complete": bool(release["complete"]),
        "first_seen_utc": release["first_seen_utc"],
        "gate_utc": brief_row["gate_utc"] if brief_row else None,
        "order_constraints": brief.get("order_constraints"),
        "rows": rows,
    }


def _by_hour(rows: list[dict]) -> dict:
    return {_canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc")): row for row in rows}
