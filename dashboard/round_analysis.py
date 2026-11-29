"""Joined live-market analytics, explicit R2 bounds, and auditable hour explanations.

This is a read-only ex-post diagnostic view. It does not execute the bot, infer its
hidden state, or replace harness evidence. Fundamentals are decomposed by the same
core as the market Oracle; nowcasts are simple public-forecaster transforms.
"""

from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from statistics import median
from urllib.parse import urlencode

from sf_harness.oracle_core import DEFAULT_LIVE_CAP_MW, K_TOTAL_DEFAULT

if __package__:
    from .market import indexed_market
    from .rounds import round_context, round_execution
    from .weather import DA_WEIGHTS, SPREAD_PER_MW, _da_blend, _finite
else:
    from market import indexed_market
    from rounds import round_context, round_execution
    from weather import DA_WEIGHTS, SPREAD_PER_MW, _da_blend, _finite

R1_START = date(2025, 1, 1)
R2_START = date(2025, 7, 31)
MAX_RANGE_DAYS = 1500
TECHS = ("wind", "solar", "load")
COMPONENTS = (*TECHS, "thermal", "residual")
STATUS_ORDER = ("wrong_side", "flat", "below_oracle_size", "at_or_above_oracle_size", "unpaired", "unknown_position", "zero_spread")


def _finite_or_none(value) -> float | None:
    result = _finite(value)
    return result if result is not None and math.isfinite(result) else None


def _safe(value):
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: _safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe(item) for item in value]
    return value


def _round(value: float | None, digits: int = 6) -> float | None:
    return round(value, digits) if value is not None else None


def _mean(values: list[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def _total(rows: list[dict]) -> dict:
    paired = [row for row in rows if row["team"]["pnl_eur"] is not None and row["oracle"]["pnl_eur"] is not None]
    oracle = math.fsum(row["oracle"]["pnl_eur"] for row in paired)
    team = math.fsum(row["team"]["pnl_eur"] for row in paired)
    frictionless = math.fsum(row["oracle"]["frictionless_pnl_eur"] for row in paired)
    return {
        "rows": len(rows),
        "paired_hours": len(paired),
        "position_hours": sum(row["team"]["net_energy_mwh"] is not None for row in paired),
        "team_pnl_eur": _round(team, 2) if paired else None,
        "oracle_pnl_eur": _round(oracle, 2) if paired else None,
        "frictionless_oracle_pnl_eur": _round(frictionless, 2) if paired else None,
        "gap_eur": _round(oracle - team, 2) if paired else None,
        "capture_pct": _round(100 * team / oracle, 2) if oracle > 0 else None,
        "wrong_side_hours": sum(row["fill_status"] == "wrong_side" for row in paired),
        "wrong_side_gap_eur": _round(math.fsum(row["gap_eur"] for row in paired if row["fill_status"] == "wrong_side"), 2),
        "flat_hours": sum(row["fill_status"] == "flat" for row in paired),
        "flat_gap_eur": _round(math.fsum(row["gap_eur"] for row in paired if row["fill_status"] == "flat"), 2),
        "below_oracle_size_hours": sum(row["fill_status"] == "below_oracle_size" for row in paired),
        "below_oracle_size_gap_eur": _round(math.fsum(row["gap_eur"] for row in paired if row["fill_status"] == "below_oracle_size"), 2),
        "spread_positive_hours": sum(row["market"]["spread_eur_mwh"] > 0 for row in rows if row["market"]["spread_eur_mwh"] is not None),
        "spread_negative_hours": sum(row["market"]["spread_eur_mwh"] < 0 for row in rows if row["market"]["spread_eur_mwh"] is not None),
    }


def _r3_start(path: Path) -> date | None:
    """Use the actual 20-second / 180 MW brief, not the calendar of simulated delivery dates."""
    from sf_harness.market_index import connect

    if not path.is_file():
        return None
    with connect(path) as db:
        row = db.execute(
            "SELECT MIN(b.delivery_day) FROM briefs b JOIN games g USING (game_id)"
            " WHERE b.game_id = (SELECT game_id FROM releases ORDER BY id DESC LIMIT 1)"
            " AND b.history_revision = g.history_revision"
            " AND json_extract(b.payload_json, '$.voided_by') IS NULL"
            " AND json_extract(b.payload_json, '$.round_interval_seconds') = 20"
            " AND json_extract(b.payload_json, '$.order_constraints.max_buy_mw_per_product') = 180"
            " AND json_extract(b.payload_json, '$.order_constraints.max_sell_mw_per_product') = 180"
        ).fetchone()
    return date.fromisoformat(row[0]) if row[0] else None


def _phase(day: date, r3_start: date | None) -> str:
    if day < R2_START:
        return "r1"
    return "r3" if r3_start is not None and day >= r3_start else "r2"


def _round_windows(path: Path, *, settled_only: bool = False) -> dict[str, tuple[date, date]]:
    r3_start = _r3_start(path)
    latest = {}
    for value, _, complete in indexed_market(path):
        if not settled_only or complete:
            day = date.fromisoformat(value)
            latest[_phase(day, r3_start)] = day
    starts = {"r1": R1_START, "r2": R2_START, "r3": r3_start}
    return {name: (start, latest[name]) for name, start in starts.items() if start is not None and name in latest}


def _hour_key(value) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0).isoformat(timespec="seconds")


def _live_context(path: Path, start: date, stop: date) -> tuple[dict, dict, dict, dict]:
    """Read one snapshot: the same current releases, latest briefs and gate constraints."""
    from sf_harness.market_index import CURRENT_RELEASE_SQL, connect

    if not path.is_file():
        return {}, {}, {}, {}
    with connect(path) as db:
        db.execute("BEGIN")
        game = db.execute(
            "SELECT g.game_id, g.history_revision FROM games g"
            " LEFT JOIN (SELECT game_id, MAX(id) AS max_id FROM releases GROUP BY game_id) r USING (game_id)"
            " ORDER BY r.max_id DESC LIMIT 1"
        ).fetchone()
        if game is None:
            return {}, {}, {}, {}
        releases = db.execute(
            f"SELECT r.delivery_day, r.payload_json, r.source_round_id, r.history_revision, r.complete {CURRENT_RELEASE_SQL}"
            " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
            (game[0], start.isoformat(), stop.isoformat()),
        ).fetchall()
        briefs = db.execute(
            "SELECT b.delivery_day, b.round_id, b.gate_utc, b.payload_json FROM briefs b"
            " JOIN (SELECT delivery_day, MAX(id) AS id FROM briefs"
            "       WHERE game_id=? AND history_revision=? AND delivery_day>=? AND delivery_day<? GROUP BY delivery_day)"
            " latest ON latest.id=b.id ORDER BY b.delivery_day",
            (game[0], game[1], start.isoformat(), stop.isoformat()),
        ).fetchall()
        outlook, realised, rounds, constraints = {}, {}, {}, {}
        for release in releases:
            payload = json.loads(release["payload_json"])
            day = release["delivery_day"]
            rounds[day] = {
                "round_id": release["source_round_id"] or payload.get("round") or payload.get("round_id"),
                "day": day,
                "gate_utc": payload.get("gate_utc"),
                "order_constraints": payload.get("order_constraints"),
                "complete": bool(release["complete"]),
            }
            for row in payload.get("outlook") or []:
                key = _hour_key(row.get("delivery_start") or row.get("delivery_utc"))
                if key:
                    outlook[(release["source_round_id"], key)] = row
            for row in payload.get("realised_fundamentals") or []:
                if row.get("realised_available", True):
                    key = _hour_key(row.get("delivery_start") or row.get("delivery_utc"))
                    if key:
                        realised[(release["source_round_id"], key)] = row
        for brief in briefs:
            payload = json.loads(brief["payload_json"])
            day = brief["delivery_day"]
            # A replacement day's newest brief may belong to another round. Only
            # overlay it when its identity matches the current indexed release.
            if rounds.get(day, {}).get("round_id") == brief["round_id"]:
                rounds[day] = {**rounds.get(day, {}), "gate_utc": brief["gate_utc"],
                               "order_constraints": payload.get("order_constraints") or rounds[day].get("order_constraints"),
                               "brief_first_seen_utc": payload.get("first_seen_utc")}
                constraints[day] = payload.get("order_constraints")
                for row in payload.get("outlook") or []:
                    key = _hour_key(row.get("delivery_start") or row.get("delivery_utc"))
                    if key:
                        outlook[(brief["round_id"], key)] = row
    return outlook, realised, rounds, constraints


def _cap(meta: dict, oracle: dict) -> tuple[float, float]:
    rules = meta.get("order_constraints") or {}
    fallback = float(oracle.get("cap_mw") or DEFAULT_LIVE_CAP_MW)
    return float(rules.get("max_buy_mw_per_product") or fallback), float(rules.get("max_sell_mw_per_product") or fallback)


def _hour(market: dict, outlook: dict | None, realised: dict | None, meta: dict, r3_start: date | None) -> dict:
    ts = _hour_key(market["delivery_utc"])
    day = ts[:10]
    oracle = market.get("oracle_result") or {}
    team = market.get("team_result") or {}
    spread = _finite_or_none(market.get("spread_eur_mwh"))
    position = _finite_or_none(team.get("net_energy_mwh"))
    pnl = _finite_or_none(team.get("pnl_eur"))
    oracle_pnl = _finite_or_none(oracle.get("pnl_eur"))
    cap_buy, cap_sell = _cap(meta, oracle)
    if spread is None:
        status = "unsettled"
    elif pnl is None:
        status = "unpaired"
    elif position is None:
        status = "unknown_position"
    elif spread == 0:
        status = "zero_spread"
    elif abs(position) < 1e-6:
        status = "flat"
    elif position * spread < 0:
        status = "wrong_side"
    elif abs(position) < abs(_finite_or_none(oracle.get("net_energy_mwh")) or 0) - 0.001:
        status = "below_oracle_size"
    else:
        status = "at_or_above_oracle_size"
    fundamentals, nowcast_parts, forecaster_mae = {}, {}, {}
    for tech in TECHS:
        forecasters, da_view = _da_blend(outlook, tech)
        real = _finite_or_none((realised or {}).get("demand_mw" if tech == "load" else f"{tech}_mw"))
        error = real - da_view if real is not None and da_view is not None else None
        fundamentals[tech] = {
            "forecasters_mw": [_round(_finite_or_none(value), 3) for value in forecasters],
            "da_weights": list(DA_WEIGHTS[tech]),
            "da_view_mw": _round(da_view, 3),
            "realised_mw": _round(real, 3),
            "error_mw": _round(error, 3),
            "spread_per_mw_eur": SPREAD_PER_MW[tech],
            "implied_spread_eur_mwh": _round(SPREAD_PER_MW[tech] * error if error is not None else None),
        }
        values = [_finite_or_none(value) for value in forecasters]
        mean_forecast = _mean([value for value in values if value is not None])
        nowcast_parts[tech] = SPREAD_PER_MW[tech] * (da_view - mean_forecast) if da_view is not None and mean_forecast is not None else None
        forecaster_mae[tech] = _mean([abs(value - real) for value in values if value is not None]) if real is not None and any(value is not None for value in values) else None
    announced = _finite_or_none((outlook or {}).get("thermal_announced_mw"))
    available = _finite_or_none((realised or {}).get("thermal_available_mw"))
    thermal_error = available - announced if available is not None and announced is not None else None
    fundamentals["thermal"] = {
        "announced_mw": _round(announced, 3), "available_mw": _round(available, 3),
        "error_mw": _round(thermal_error, 3), "spread_per_mw_eur": SPREAD_PER_MW["thermal"],
        "implied_spread_eur_mwh": _round(SPREAD_PER_MW["thermal"] * thermal_error if thermal_error is not None else None),
    }
    components = {key: _finite_or_none(value) for key, value in (oracle.get("components_eur") or {}).items()}
    for name in COMPONENTS:
        components.setdefault(name, None)
    oracle_eur = _finite_or_none(oracle.get("pnl_eur"))
    return {
        "delivery_utc": ts,
        "round_id": market.get("round_id") or meta.get("round_id"),
        "history_revision": market.get("history_revision"),
        "data_version": market.get("data_version"),
        "first_seen_utc": market.get("first_seen_utc"),
        "gate_utc": meta.get("gate_utc"),
        "phase": _phase(date.fromisoformat(day), r3_start),
        "capacity_phase_mw": cap_buy if cap_buy == cap_sell else None,
        "hour_utc": int(ts[11:13]),
        "weekday_utc": date.fromisoformat(day).weekday(),
        "strategy": team.get("strategy"),
        "order_constraints": meta.get("order_constraints"),
        "realised_available": bool(market.get("realised_available")),
        "market": {key: _finite_or_none(market.get(key)) for key in ("day_ahead_price_eur_mwh", "realised_price_eur_mwh", "spread_eur_mwh", "day_ahead_volume_mw")},
        "forecasts": fundamentals,
        "forecaster_mae_mw": {key: _round(value, 3) for key, value in forecaster_mae.items()},
        "team": {"pnl_eur": _round(pnl, 6), "net_energy_mwh": _round(position, 6)},
        "oracle": {
            "pnl_eur": _round(oracle_pnl, 6), "frictionless_pnl_eur": _round(_finite_or_none(oracle.get("frictionless_pnl_eur")), 6),
            "net_energy_mwh": _round(_finite_or_none(oracle.get("net_energy_mwh")), 6), "cap_mw": _round(_finite_or_none(oracle.get("cap_mw")), 3),
            "cap_buy_mw": cap_buy, "cap_sell_mw": cap_sell, "impact_tax_eur": _round(_finite_or_none(oracle.get("impact_tax_eur")), 6),
            "components_eur": {key: _round(value, 6) for key, value in components.items()},
            "standalone_eur": _safe(oracle.get("standalone_eur") or {}),
        },
        "fill_status": status,
        "spread_side": "buy" if spread is not None and spread > 0 else ("sell" if spread is not None and spread < 0 else "flat"),
        "dominant_driver": max(components, key=lambda key: abs(components[key] or 0)) if any(value is not None for value in components.values()) else "unknown",
        "gap_eur": _round(oracle_eur - pnl if oracle_eur is not None and pnl is not None else None, 6),
        "diagnostic_nowcast": {
            "name": "forecaster_deviation_v1",
            "spread_eur_mwh": _round(math.fsum(value for value in nowcast_parts.values() if value is not None)),
            "components_eur_mwh": {key: _round(value) for key, value in nowcast_parts.items()},
            "recommended_mw": cap_buy if math.fsum(value for value in nowcast_parts.values() if value is not None) > 0 else (-cap_sell if math.fsum(value for value in nowcast_parts.values() if value is not None) < 0 else 0),
            "is_actual_bot_signal": False,
            "description": "Signed weighted-provider deviation from the unweighted provider mean. Deterministic diagnostic, not a trained or deployed strategy.",
        },
    }


@lru_cache(maxsize=24)
def _rows_cached(path: Path, fingerprint: tuple, start: date, stop: date) -> tuple[dict, ...]:
    del fingerprint  # invalidates on commits to the SQLite file or its WAL
    r3_start = _r3_start(path)
    outlook, realised, metas, _ = _live_context(path, start, stop)
    rows = []
    for market in indexed_market(path, (start, stop), with_team=True, with_oracle=True):
        ts = _hour_key(market["delivery_utc"])
        round_id = market.get("round_id")
        rows.append(_hour(market, outlook.get((round_id, ts)), realised.get((round_id, ts)), metas.get(ts[:10], {}), r3_start))
    return tuple(rows)


def joined_rows(path: Path, start: date, stop: date) -> list[dict]:
    if not path.is_file():
        return []
    path = path.resolve()
    fingerprint = []
    for file in (path, path.with_name(path.name + "-wal")):
        try:
            stat = file.stat()
        except FileNotFoundError:
            fingerprint.append(None)
        else:
            fingerprint.append((stat.st_ino, stat.st_size, stat.st_mtime_ns))
    return [dict(row) for row in _rows_cached(path, tuple(fingerprint), start, stop)]


def resolve_bounds(path: Path, query: dict[str, list[str]], *, settled_only: bool = False) -> tuple[date, date, dict]:
    allowed = {"round", "start", "end", "stop"}
    if set(query) - allowed or any(len(values) != 1 for values in query.values()):
        raise ValueError(f"Expected one each of {', '.join(sorted(allowed))}")
    selected = query.get("round", [None])[0]
    if selected is not None:
        if selected not in {"r1", "r2", "r3"}:
            raise ValueError("round must be r1, r2, or r3")
        window = _round_windows(path, settled_only=settled_only).get(selected)
        if window is None:
            raise ValueError(f"No {'settled ' if settled_only else ''}indexed delivery days for {selected.upper()}")
        default_start, default_end = (day.isoformat() for day in window)
    else:
        if "start" not in query or not ({"end", "stop"} & query.keys()):
            raise ValueError("Specify start and end (or stop) for a date window without a round")
        default_start, default_end = "", ""
    if "stop" in query and "end" in query:
        raise ValueError("Use either inclusive end or exclusive stop, not both")
    try:
        start = date.fromisoformat(query.get("start", [default_start])[0])
        stop = (date.fromisoformat(query["stop"][0]) if "stop" in query else
                date.fromisoformat(query.get("end", [default_end])[0]) + timedelta(days=1))
    except (ValueError, OverflowError) as error:
        raise ValueError("start, end and stop must be YYYY-MM-DD") from error
    if not 1 <= (stop - start).days <= MAX_RANGE_DAYS:
        raise ValueError(f"Window must contain 1..{MAX_RANGE_DAYS} days")
    if selected is not None and not (window[0] <= start and stop - timedelta(days=1) <= window[1]):
        raise ValueError("Window must be inside the selected indexed round")
    return start, stop, {"round": selected, "start": start.isoformat(), "end": (stop - timedelta(days=1)).isoformat(), "stop_exclusive": stop.isoformat(), "days": (stop - start).days}


def _oracle_meta() -> dict:
    return {"name": "impact_aware", "impact_eur_per_mwh_per_mw": K_TOTAL_DEFAULT, "fallback_cap_mw": DEFAULT_LIVE_CAP_MW}


def analysis(path: Path, bounds: dict, start: date, stop: date, query: dict[str, list[str]]) -> dict:
    rows = joined_rows(path, start, stop)
    return {"window": bounds, "source": "live", "oracle_model": _oracle_meta(), "provenance": _provenance(rows),
            "coverage": {**_coverage(rows, bounds), "missing_team_pnl_days": sorted({row["delivery_utc"][:10] for row in rows if row["team"]["pnl_eur"] is None}),
                         "unsettled_days": sorted({row["delivery_utc"][:10] for row in rows if not row["realised_available"]})},
            "summary": _total(rows), "rows": rows}


def _provenance(rows: list[dict]) -> dict:
    return {"round_ids": sorted({row["round_id"] for row in rows if row["round_id"]}),
            "history_revisions": sorted({row["history_revision"] for row in rows if row["history_revision"] is not None}),
            "data_versions": sorted({row["data_version"] for row in rows if row["data_version"]}),
            "team_strategies": sorted({row["strategy"] for row in rows if row["strategy"]})}


def _coverage(rows: list[dict], bounds: dict) -> dict:
    return {"expected_hours": bounds["days"] * 24, "indexed_hours": len(rows), "settled_hours": sum(row["realised_available"] for row in rows),
            "team_pnl_hours": sum(row["team"]["pnl_eur"] is not None for row in rows), "team_position_hours": sum(row["team"]["net_energy_mwh"] is not None for row in rows),
            "forecast_hours": sum(row["forecasts"]["wind"]["da_view_mw"] is not None for row in rows),
            "realised_fundamental_hours": sum(row["forecasts"]["wind"]["realised_mw"] is not None for row in rows)}


def _daily(rows: list[dict], start: date, stop: date) -> list[dict]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["delivery_utc"][:10]].append(row)
    return [{"day": (start + timedelta(days=index)).isoformat(),
             "coverage": {"indexed_hours": len(grouped.get((start + timedelta(days=index)).isoformat(), [])),
                          "settled_hours": sum(item["realised_available"] for item in grouped.get((start + timedelta(days=index)).isoformat(), [])),
                          "team_pnl_hours": sum(item["team"]["pnl_eur"] is not None for item in grouped.get((start + timedelta(days=index)).isoformat(), []))},
             **_total(grouped.get((start + timedelta(days=index)).isoformat(), []))}
            for index in range((stop - start).days)]


def diagnosis(path: Path, bounds: dict, start: date, stop: date, query: dict[str, list[str]]) -> dict:
    rows = joined_rows(path, start, stop)
    sides_by_day = defaultdict(set)
    for row in rows:
        sides_by_day[row["delivery_utc"][:10]].add(row["spread_side"])
    allowed = {"hour", "weekday", "driver", "regime", "day", "strategy", "phase", "fill_status"}
    requested = query.get("group_by", ["hour,weekday,driver,regime"])[0].split(",")
    if set(requested) - allowed or len(set(requested)) != len(requested) or not all(requested):
        raise ValueError(f"group_by must be a comma-separated subset of {','.join(sorted(allowed))}")
    key_functions = {
        "hour": lambda row: str(row["hour_utc"]), "weekday": lambda row: str(row["weekday_utc"]),
        "driver": lambda row: row["dominant_driver"],
        "regime": lambda row: "mixed" if sides_by_day[row["delivery_utc"][:10]] >= {"buy", "sell"} else row["spread_side"],
        "day": lambda row: row["delivery_utc"][:10], "strategy": lambda row: row["strategy"] or "unknown",
        "phase": lambda row: f"{row['phase']}:{row['capacity_phase_mw']}MW", "fill_status": lambda row: row["fill_status"],
    }
    groups = defaultdict(list)
    for row in rows:
        for key in requested:
            groups[(key, key_functions[key](row))].append(row)
    ranked = sorted(rows, key=lambda row: row["gap_eur"] if row["gap_eur"] is not None else -math.inf, reverse=True)
    coverage = {**_coverage(rows, bounds), "missing_team_pnl_days": sorted({row["delivery_utc"][:10] for row in rows if row["team"]["pnl_eur"] is None}),
                "unsettled_days": sorted({row["delivery_utc"][:10] for row in rows if not row["realised_available"]})}
    return {"window": bounds, "source": "live", "oracle_model": _oracle_meta(), "coverage": coverage, "provenance": _provenance(rows),
            "summary": _total(rows), "daily": _daily(rows, start, stop),
            "breakdowns": {key: [{key: value, **_total(group)} for (kind, value), group in sorted(groups.items()) if kind == key] for key in requested},
            "execution": [{"fill_status": status, **_total([row for row in rows if row["fill_status"] == status])} for status in STATUS_ORDER if any(row["fill_status"] == status for row in rows)],
            "top_gap_hours": ranked[:10], "top_gap_days": sorted(_daily(rows, start, stop), key=lambda row: row["gap_eur"] or -math.inf, reverse=True)[:10],
            "diagnostic_note": "Ex-post slices overlap and are not causal ablations. Only fill_status partitions hours. Harness gates decide strategy performance."}


def _nowcast_explanation(row: dict) -> dict:
    nowcast = row["diagnostic_nowcast"]
    target = nowcast["recommended_mw"]
    actual = row["team"]["net_energy_mwh"]
    spread = row["market"]["spread_eur_mwh"]
    return {"name": nowcast["name"], "description": nowcast["description"], "is_actual_bot_signal": False,
            "spread_eur_mwh": nowcast["spread_eur_mwh"], "components_eur_mwh": nowcast["components_eur_mwh"],
            "recommended_mw": target, "actual_team_mw": actual,
            "direction_matches_position": None if actual is None or not target or not actual else target * actual > 0,
            "counterfactual_fixed_price_pnl_eur": _round(target * spread if spread is not None else None, 6),
            "counterfactual_caveat": "Fixed observed-spread calculation, without auction clearing or self-impact. Not an eval."}


def explain(path: Path, logs: Path, timestamp: str) -> dict | None:
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("timestamp must be an ISO datetime, e.g. 2025-08-14T07:00:00Z") from error
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a UTC offset or Z")
    key = _hour_key(timestamp)
    day = parsed.astimezone(timezone.utc).date()
    rows = joined_rows(path, day, day + timedelta(days=1))
    row = next((row for row in rows if row["delivery_utc"] == key), None)
    if row is None:
        return None
    context = round_context(path, logs, row["round_id"]) if row["round_id"] else None
    execution = round_execution(path, logs, row["round_id"]) if row["round_id"] else None
    brief = (context or {}).get("brief") or {}
    release = (context or {}).get("release") or {}
    availability = {
        "known_at_gate": {"forecasts.*.forecasters_mw": "four provider forecasts", "forecasts.*.da_view_mw": "fixed DA blend",
                          "forecasts.thermal.announced_mw": "announced thermal availability", "market.day_ahead_price_eur_mwh": "day-ahead clearing price",
                          "gate_utc": brief.get("gate_utc") or row["gate_utc"], "order_constraints": brief.get("order_constraints") or row["order_constraints"]},
        "observed_ex_post": {"team": "published team result; actual submission and settlement are separately linked when bot logs are available",
                             "forecasts.*.realised_mw": "realised fundamentals", "forecasts.*.error_mw": "forecast error", "forecasts.*.implied_spread_eur_mwh": "ex-post modelled contribution",
                             "market.realised_price_eur_mwh": "realised price", "market.spread_eur_mwh": "realised spread", "oracle": "hindsight impact-aware ceiling"},
        "availability_note": "The brief's published outlook is known at its gate. Exact source capture timestamps and the bot's hidden decision state are not reconstructed here.",
    }
    return {"delivery_utc": key, "source": "live", "availability": availability, "joined_hour": row,
            "diagnostic_forecast_to_decision": _nowcast_explanation(row),
            "actual_bot": {"strategy": row["strategy"], "submission": (context or {}).get("submission"),
                           "internal_signal": None, "internal_signal_status": "not_persisted",
                           "execution_status": (execution or {}).get("status", "unavailable"),
                           "execution_path": f"api/agent/v1/rounds/{row['round_id']}/execution" if row["round_id"] else None},
            "settlement": (execution or {}).get("settlement"), "release": release,
            "note": "Ex-post forecast errors and Oracle are not causes of the gate decision. The simple nowcast is a diagnostic, not the bot's signal."}


def schema(path: Path) -> dict:
    fields = {
        "delivery_utc": {"type": "datetime", "unit": "UTC hour", "availability": "key", "description": "Join key. Market timestamps are normalized to whole UTC hours."},
        "round_id": {"type": "string", "availability": "gate", "description": "Captured round identity; use with delivery_utc and history_revision for round context."},
        "history_revision": {"type": "integer", "availability": "provenance", "description": "Release history revision."},
        "data_version": {"type": "string", "availability": "provenance", "description": "Indexed release version."},
        "market.day_ahead_price_eur_mwh": {"type": "number", "unit": "EUR/MWh", "availability": "gate", "description": "Day-ahead clearing price."},
        "market.realised_price_eur_mwh": {"type": "number", "unit": "EUR/MWh", "availability": "ex_post", "description": "Realised price; null before settlement."},
        "market.spread_eur_mwh": {"type": "number", "unit": "EUR/MWh", "availability": "ex_post", "description": "realised minus day-ahead price; positive means long/buy is favourable."},
        "market.day_ahead_volume_mw": {"type": "number", "unit": "MW", "availability": "gate", "description": "Day-ahead market volume."},
        "forecasts.wind.forecasters_mw": {"type": "array[4]", "unit": "MW", "availability": "known_at_gate", "description": "Published provider forecasts in provider order."},
        "forecasts.wind.da_view_mw": {"type": "number", "unit": "MW", "availability": "known_at_gate", "description": "DA_WEIGHTS blend of provider forecasts."},
        "forecasts.wind.realised_mw": {"type": "number", "unit": "MW", "availability": "ex_post", "description": "Realised wind."},
        "forecasts.wind.error_mw": {"type": "number", "unit": "MW", "availability": "ex_post", "description": "realised minus da_view."},
        "forecasts.wind.implied_spread_eur_mwh": {"type": "number", "unit": "EUR/MWh", "availability": "ex_post", "description": "Model coefficient times error; not a causal contribution."},
        "team.net_energy_mwh": {"type": "number", "unit": "MWh", "availability": "ex_post", "description": "Our published net position; positive is long."},
        "team.pnl_eur": {"type": "number", "unit": "EUR", "availability": "ex_post", "description": "Our published hourly PnL."},
        "oracle.pnl_eur": {"type": "number", "unit": "EUR", "availability": "ex_post", "description": "Impact-aware hindsight model PnL."},
        "oracle.components_eur": {"type": "object", "unit": "EUR", "availability": "ex_post", "description": "Ex-post fundamental attribution; overlapping diagnostic, not additive across slices."},
        "diagnostic_nowcast": {"type": "object", "unit": "EUR/MWh and MW", "availability": "known_at_gate", "description": "Simple forecaster-deviation transform. Explicitly not the actual bot signal."},
        "fill_status": {"type": "enum", "availability": "ex_post", "values": [*STATUS_ORDER, "unsettled"], "description": "Team position compared with the realised spread and Oracle size."},
    }
    for tech in ("solar", "load"):
        fields.update({key.replace("wind", tech): {**value, "description": value["description"].replace("wind", tech)}
                       for key, value in list(fields.items()) if key.startswith("forecasts.wind.")})
    capacities = {"r1": 20, "r2": 60, "r3": 180}
    datasets = {name: {"start": start.isoformat(), "end": end.isoformat(), "capacity_mw": capacities[name],
                       "days": (end - start).days + 1, "expected_hours": ((end - start).days + 1) * 24}
                for name, (start, end) in _round_windows(path).items()}
    return {"version": 1, "datasets": datasets,
            "timezone": "UTC; delivery_utc is the start of the delivery hour; end is inclusive, stop is exclusive",
            "oracle_model": _oracle_meta(), "forecast_constants": {"da_weights": {key: list(value) for key, value in DA_WEIGHTS.items()}, "spread_per_mw": SPREAD_PER_MW},
            "join": "Use delivery_utc; for exact release or execution provenance also match round_id and history_revision. Daily team PnL is keyed by UTC delivery day and team_id.",
            "fields": fields, "coverage_rule": "Check expected/indexed/settled/team/forecast hours before comparing windows. Null means unavailable, not zero.",
            "endpoints": {"analysis": "api/agent/v1/rounds/r2/analysis", "diagnosis": "api/agent/v1/rounds/r2/diagnosis",
                          "explain": "api/agent/v1/rounds/r2/hours/{ISO timestamp}/explain", "competitors": "api/agent/v1/rounds/r2/competitors", "schema": "api/agent/v1/schema?dataset=round2"}}


def _csv(rows: list[dict]) -> str:
    def flatten(value, prefix=""):
        result = {}
        if isinstance(value, dict):
            for key, child in value.items():
                result.update(flatten(child, f"{prefix}{key}."))
        elif isinstance(value, list):
            result[prefix[:-1]] = json.dumps(value, separators=(",", ":"))
        else:
            result[prefix[:-1]] = value
        return result
    flat = [flatten(row) for row in rows]
    names = list(dict.fromkeys(key for row in flat for key in row))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=names, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(flat)
    return out.getvalue()


def competitors(path: Path, bounds: dict, start: date, stop: date) -> dict:
    if __package__:
        from .teams_analysis import teams_overview
    else:
        from teams_analysis import teams_overview
    try:
        overview = teams_overview(path, span="all", end_day=bounds["end"], include_daily_pnl=True)
    except KeyError as error:
        raise ValueError("Competitor leaderboard has no published results for the requested end day") from error
    positions = {day: index for index, day in enumerate(overview["available_days"])}
    if bounds["start"] not in positions or bounds["end"] not in positions:
        raise ValueError("Competitor leaderboard has no published results for the requested boundary days")
    first, last = positions[bounds["start"]], positions[bounds["end"]]
    missing = [day for day in overview["available_days"][first:last + 1] if not start.isoformat() <= day < stop.isoformat()]
    if missing:
        raise ValueError(f"Leaderboard has dates outside the market window: {missing}")
    expected = (stop - start).days
    observed_days = last - first + 1
    daily = [row for row in overview["daily"] if bounds["start"] <= row["day"] <= bounds["end"]]
    teams = []
    published_by_team = defaultdict(list)
    for row in daily:
        for team_id, pnl in row.get("published_pnl_eur", {}).items():
            published_by_team[team_id].append(float(pnl or 0.0))
    leaders = Counter(row["best_team_id"] for row in daily if row.get("best_team_id"))
    for row in overview["teams"]:
        values = published_by_team.get(row["team_id"], [])
        item = {key: row.get(key) for key in ("team_id", "team_name", "is_us", "style_tag")}
        item.update({"window_pnl_eur": math.fsum(values) if values else None, "observed_days": len(values),
                     "positive_days": sum(value > 0.01 for value in values), "active_days": sum(abs(value) >= 0.01 for value in values),
                     "leader_days": leaders.get(row["team_id"], 0), "daily_pnl_status": "observed", "style_status": "inferred",
                     "hourly_positions": "not_published"})
        teams.append(item)
    teams.sort(key=lambda row: row["window_pnl_eur"] if row["window_pnl_eur"] is not None else -math.inf, reverse=True)
    for rank, row in enumerate(teams, start=1):
        row["window_rank"] = rank
    our = next((row for row in teams if row["is_us"]), None)
    our_pnl = our["window_pnl_eur"] if our else None
    for row in teams:
        row["gap_vs_us_eur"] = row["window_pnl_eur"] - our_pnl if our_pnl is not None and row["window_pnl_eur"] is not None else None
    best = teams[0] if teams else None
    daily = [{**{key: row.get(key) for key in ("day", "our_pnl_eur", "our_day_rank", "best_team_id", "best_team_name", "best_pnl_eur", "best_gap_eur", "median_pnl_eur", "oracle_eur", "best_cluster_size", "best_style", "best_match")},
              "published_pnl_eur": row.get("published_pnl_eur", {}), "published_pnl_status": "observed"} for row in daily]
    clusters = []
    for row in daily:
        if (row.get("best_cluster_size") or 1) > 1:
            clusters.append({key: row.get(key) for key in ("day", "best_team_name", "best_cluster_size", "best_style", "best_match")})
    summary = {
        "published_days": observed_days, "expected_market_days": expected, "complete_window": observed_days == expected,
        "our_pnl_eur": our_pnl, "our_window_rank": our["window_rank"] if our else None, "total_teams": len(teams),
        "best_team_name": best["team_name"] if best else None, "best_team_pnl_eur": best["window_pnl_eur"] if best else None,
        "best_gap_eur": best["gap_vs_us_eur"] if best else None,
        "median_team_pnl_eur": median([row["window_pnl_eur"] for row in teams if row["window_pnl_eur"] is not None]) if teams else None,
        "days_we_won": sum(row["beating_us_count"] == 0 for row in overview["daily"] if bounds["start"] <= row["day"] <= bounds["end"]),
        "days_beaten_by_any": sum(row["beating_us_count"] > 0 for row in overview["daily"] if bounds["start"] <= row["day"] <= bounds["end"]),
        "days_positive_us": sum((row["our_pnl_eur"] or 0) > 0 for row in daily),
    }
    return {"window": bounds, "fetched_at_utc": overview["fetched_at_utc"], "stale": overview["stale"], "warning": overview["warning"],
            "our_team": overview["our_team"], "summary": summary,
            "leader_stability": {"distinct_daily_leaders": len(leaders), "leaders": [{"team_id": team_id, "days": count} for team_id, count in leaders.most_common()]},
            "leader_clusters": clusters, "teams": sorted(teams, key=lambda row: row["window_rank"] or math.inf), "daily": daily,
            "observed": ["daily team PnL", "daily rank", "cluster PnL equality"],
            "daily_pnl_convention": "published-round aggregate; teams absent from a day's cash map count as zero for ranking. This is independent of hourly own_results coverage, which may be null even when daily PnL exists.",
            "inferred": ["style_tag", "best_style", "best_match", "Oracle capture when index coverage is incomplete"],
            "not_available": ["rivals' hourly positions", "rivals' order books", "rivals' strategies", "rivals' gate signals"]}
