"""Read the latest live delivery day and attribute actual team PnL by hour."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from sf_harness.core import compute_data_fingerprint
from sf_harness.market_index import CURRENT_RELEASE_SQL, connect
from sf_harness.oracle_core import decompose_fundamentals
from sf_harness.store import load_artifact, load_summary

if __package__:
    from .live_pair import _live_logs_path, settled_strategy_labels
    from .market import DEPLOYED_STRATEGIES, _canonical_hour_iso
else:
    from live_pair import _live_logs_path, settled_strategy_labels
    from market import DEPLOYED_STRATEGIES, _canonical_hour_iso


def live_day_analysis(path: Path, day: date | None, replay_dir: Path | None = None) -> dict | None:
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

    oracle_run_id, oracle_hours = _oracle_eval(replay_dir, release, brief_row, rows)
    for row in rows:
        result = oracle_hours.get(_canonical_hour_iso(row["delivery_utc"]))
        row["oracle_eval"] = result
        row["oracle_eval_gap_eur"] = (
            round(result["pnl_eur"] - row["pnl_eur"], 2)
            if result is not None and row["pnl_eur"] is not None else None
        )
    return {
        "day": release["delivery_day"],
        "oracle_eval_run_id": oracle_run_id,
        "round_id": release["source_round_id"],
        "strategy": settled_strategy_labels(path, live_logs, [release["delivery_day"]]).get(release["delivery_day"]) or DEPLOYED_STRATEGIES.get(release["source_round_id"]),
        "complete": bool(release["complete"]),
        "first_seen_utc": release["first_seen_utc"],
        "gate_utc": brief_row["gate_utc"] if brief_row else None,
        "order_constraints": brief.get("order_constraints"),
        "rows": rows,
    }


def _oracle_eval(replay_dir, release, brief, rows):
    """Read a matching single-day harness run, not a newly calculated ceiling."""
    if replay_dir is None or brief is None or len(rows) != 24:
        return None, {}
    prices = [(row["day_ahead_price_eur_mwh"], row["realised_price_eur_mwh"]) for row in rows]
    if any(da is None or settlement is None for da, settlement in prices):
        return None, {}
    day = release["delivery_day"]
    # Same snapshot fields and label array as LiveMarketProblem.score.
    fingerprint = compute_data_fingerprint("live_market", "dev", [day], np.asarray(prices), {
        "game": release["game_id"], "revision": release["history_revision"],
        "rounds": [[release["source_round_id"], brief["gate_utc"], release["data_version"]]],
    })
    try:
        job = (replay_dir / f"window_{day}_1.id").read_text(encoding="ascii")
        if not re.fullmatch(r"[0-9a-f]{32}", job):
            return None, {}
        status = json.loads((replay_dir / f"{job}.json").read_text(encoding="utf-8"))
        result = next((r for r in status["results"] if r["bot"] == "oracle"), None)
        if result is None:
            return None, {}
        run_id = result["run_id"]
        if not re.fullmatch(r"\d{8}T\d{6}Z_dev_live_oracle_[0-9a-f]{6}", run_id):
            return None, {}
        summary = load_summary(run_id, runs_dir=replay_dir)
        if (summary["run_id"], summary["problem"], summary["zone"], summary["strategy"], summary["data_fingerprint"]) != (
            run_id, "live_market", "dev", "live_oracle", fingerprint
        ):
            return None, {}
        artifact = load_artifact(run_id, runs_dir=replay_dir)
        if artifact["run_id"] != run_id or artifact["data_fingerprint"] != fingerprint:
            return None, {}
        hourly = artifact["hourly_results"]
        hours = {
            _canonical_hour_iso(hour): {"pnl_eur": pnl, "net_energy_mwh": energy}
            for hour, pnl, energy in zip(artifact["timestamps"], hourly["pnl_eur"], hourly["net_energy_mwh"], strict=True)
        }
        if len(artifact["timestamps"]) != 24 or hours.keys() != {
            _canonical_hour_iso(row["delivery_utc"]) for row in rows
        }:
            return None, {}
        return run_id, hours
    except (OSError, ValueError, KeyError, TypeError):
        return None, {}


def _by_hour(rows: list[dict]) -> dict:
    return {_canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc")): row for row in rows}
