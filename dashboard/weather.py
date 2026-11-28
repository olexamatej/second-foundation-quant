"""Weather forecasts, realised fundamentals, implied spread impact, and next-round bias estimate."""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

if __package__:
    from .market import _archive_fundamentals_by_hour, _canonical_hour_iso, find_history, market_days
else:
    from market import _archive_fundamentals_by_hour, _canonical_hour_iso, find_history, market_days

PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")
TECHS = ("wind", "solar", "load")
COMPONENTS = ("wind", "solar", "load", "thermal")
TRUTH_COLS = {"wind": "wind_mw", "solar": "solar_mw", "load": "demand_mw"}

# Matches bot/features.py DA_WEIGHTS and SPREAD_PER_MW (kept self-contained, no bot imports).
DA_WEIGHTS: dict[str, tuple[float, float, float, float]] = {
    "solar": (0.366, 0.069, 0.377, 0.188),
    "wind": (0.664, 0.212, 0.054, 0.070),
    "load": (0.25, 0.25, 0.25, 0.25),
}
SPREAD_PER_MW: dict[str, float] = {
    "wind": -0.0191,
    "solar": -0.0195,
    "load": 0.0211,
    "thermal": -0.0100,
}

ROLLING_DAYS = 7
# Thermal shortfall (available - announced) is a steady bias with an hourly shape; 7 samples per hour
# are too noisy for it, so the estimate averages each hour over the last THERMAL_DAYS realised days.
THERMAL_DAYS = 60


def _finite(value: Any) -> float | None:
    if value is None:
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _round_opt(value: float | None, digits: int = 2) -> float | None:
    if value is None:
        return None
    rounded = round(value, digits)
    return 0.0 if rounded == 0.0 else rounded


def _da_blend(outlook: dict[str, Any] | None, tech: str) -> tuple[list[float | None], float | None]:
    if not outlook:
        return [None, None, None, None], None
    vals = [_finite(outlook.get(f"{tech}_{p}")) for p in PROVIDERS]
    if any(v is None for v in vals):
        return vals, None
    total = sum(w * v for w, v in zip(DA_WEIGHTS[tech], vals) if v is not None)
    return vals, total


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _by_hour(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = _canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc"))
        if key:
            out[key] = row
    return out


def _active_game(db) -> tuple[str, int] | None:
    row = db.execute(
        "SELECT g.game_id, g.history_revision FROM games g"
        " LEFT JOIN (SELECT game_id, MAX(id) AS max_id FROM releases GROUP BY game_id) r USING (game_id)"
        " ORDER BY r.max_id DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return None
    return row["game_id"], row["history_revision"]


def _load_live_window(
    path: Path, start: date, stop: date
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, float]]:
    """Read outlook, realised fundamentals, and settled spreads for [start, stop) from live SQLite."""
    if not path.is_file():
        return {}, {}, {}

    from sf_harness.market_index import CURRENT_RELEASE_SQL, connect

    outlook_map: dict[str, dict[str, Any]] = {}
    realised_map: dict[str, dict[str, Any]] = {}
    spread_map: dict[str, float] = {}

    with connect(path) as db:
        db.execute("BEGIN")
        active = _active_game(db)
        if active is None:
            return {}, {}, {}
        game_id, revision = active

        releases = db.execute(
            f"SELECT r.id, r.delivery_day, r.payload_json {CURRENT_RELEASE_SQL}"
            " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
            (game_id, start.isoformat(), stop.isoformat()),
        ).fetchall()

        release_ids = [r["id"] for r in releases]
        for rel in releases:
            payload = json.loads(rel["payload_json"])
            for row in payload.get("outlook") or []:
                key = _canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc"))
                if key:
                    outlook_map[key] = row
            for row in payload.get("realised_fundamentals") or []:
                if not row.get("realised_available", True):
                    continue
                key = _canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc"))
                if key:
                    realised_map[key] = row

        # Overlay briefs outlook (covers upcoming rounds before any release exists, or cleaner gate outlook).
        briefs = db.execute(
            "SELECT b.delivery_day, b.payload_json FROM briefs b"
            " JOIN (SELECT delivery_day, MAX(id) AS id FROM briefs"
            "       WHERE game_id = ? AND history_revision = ? AND delivery_day >= ? AND delivery_day < ?"
            "       GROUP BY delivery_day) latest ON latest.id = b.id",
            (game_id, revision, start.isoformat(), stop.isoformat()),
        ).fetchall()
        for brief_row in briefs:
            payload = json.loads(brief_row["payload_json"])
            for row in payload.get("outlook") or []:
                key = _canonical_hour_iso(row.get("delivery_start") or row.get("delivery_utc"))
                if key:
                    outlook_map[key] = row

        if release_ids:
            placeholders = ",".join("?" for _ in release_ids)
            hourly_rows = db.execute(
                f"SELECT delivery_utc, spread_eur_mwh FROM hourly"
                f" WHERE release_id IN ({placeholders}) AND realised_available = 1",
                release_ids,
            ).fetchall()
            for hrow in hourly_rows:
                key = _canonical_hour_iso(hrow["delivery_utc"])
                sp = _finite(hrow["spread_eur_mwh"])
                if key and sp is not None:
                    spread_map[key] = sp

    return outlook_map, realised_map, spread_map


def _load_archive_window(
    history_dirs: tuple[Path, ...], dates: list[str]
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]], dict[str, float]]:
    root = find_history(history_dirs)
    if root is None:
        return {}, {}, {}
    fund = _archive_fundamentals_by_hour(root, dates)
    outlook_map: dict[str, dict[str, Any]] = fund.get("outlook", {}) if fund else {}
    realised_map: dict[str, dict[str, Any]] = fund.get("realised", {}) if fund else {}

    spread_map: dict[str, float] = {}
    by_day = market_days(history_dirs)
    for day in dates:
        for row in by_day.get(day, []):
            key = _canonical_hour_iso(row.get("delivery_utc"))
            sp = _finite(row.get("spread_eur_mwh"))
            if key and sp is not None:
                spread_map[key] = sp
    return outlook_map, realised_map, spread_map


def _build_hour_record(
    ts: str,
    day: str,
    hour: int,
    outlook: dict[str, Any] | None,
    realised: dict[str, Any] | None,
    spread: float | None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "delivery_utc": ts,
        "day": day,
        "hour": hour,
    }
    implied_parts: list[float] = []
    for tech in TECHS:
        forecasters, da_val = _da_blend(outlook, tech)
        real_val = _finite(realised.get(TRUTH_COLS[tech])) if realised else None
        err = (real_val - da_val) if (real_val is not None and da_val is not None) else None
        eur = (SPREAD_PER_MW[tech] * err) if err is not None else None
        if eur is not None:
            implied_parts.append(eur)
        record[tech] = {
            "forecasters": [_round_opt(v, 1) for v in forecasters],
            "da_view": _round_opt(da_val, 1),
            "realised": _round_opt(real_val, 1),
            "error_mw": _round_opt(err, 1),
            "implied_eur": _round_opt(eur, 2),
        }

    th_ann = _finite(outlook.get("thermal_announced_mw")) if outlook else None
    th_avail = _finite(realised.get("thermal_available_mw")) if realised else None
    th_err = (th_avail - th_ann) if (th_avail is not None and th_ann is not None) else None
    th_eur = (SPREAD_PER_MW["thermal"] * th_err) if th_err is not None else None
    if th_eur is not None:
        implied_parts.append(th_eur)

    record["thermal"] = {
        "announced": _round_opt(th_ann, 1),
        "available": _round_opt(th_avail, 1),
        "error_mw": _round_opt(th_err, 1),
        "implied_eur": _round_opt(th_eur, 2),
    }
    record["implied_total_eur"] = _round_opt(sum(implied_parts), 2) if len(implied_parts) == 4 else None
    record["spread_eur_mwh"] = _round_opt(spread, 2)
    return record


def _daily_stats(
    day: str,
    outlook_map: dict[str, dict[str, Any]],
    realised_map: dict[str, dict[str, Any]],
    spread_map: dict[str, float],
) -> dict[str, Any]:
    outlook_hours = 0
    realised_hours = 0
    errs: dict[str, list[float]] = {c: [] for c in COMPONENTS}
    spreads: list[float] = []

    for h in range(24):
        ts = f"{day}T{h:02d}:00:00+00:00"
        out = outlook_map.get(ts)
        real = realised_map.get(ts)
        if out:
            outlook_hours += 1
        if real and _finite(real.get("wind_mw")) is not None:
            realised_hours += 1
        if out and real:
            for tech in TECHS:
                _, da_val = _da_blend(out, tech)
                real_val = _finite(real.get(TRUTH_COLS[tech]))
                if da_val is not None and real_val is not None:
                    errs[tech].append(real_val - da_val)
            th_ann = _finite(out.get("thermal_announced_mw"))
            th_avail = _finite(real.get("thermal_available_mw"))
            if th_ann is not None and th_avail is not None:
                errs["thermal"].append(th_avail - th_ann)
        sp = spread_map.get(ts)
        if sp is not None:
            spreads.append(sp)

    mean_err: dict[str, float | None] = {}
    implied_eur: dict[str, float | None] = {}
    eur_parts: list[float] = []
    for comp in COMPONENTS:
        m = _mean(errs[comp])
        mean_err[comp] = _round_opt(m, 1)
        eur = (SPREAD_PER_MW[comp] * m) if m is not None else None
        implied_eur[comp] = _round_opt(eur, 2)
        if eur is not None:
            eur_parts.append(eur)
    implied_eur["total"] = _round_opt(sum(eur_parts), 2) if len(eur_parts) == 4 else None

    return {
        "day": day,
        "outlook_hours": outlook_hours,
        "realised_hours": realised_hours,
        "mean_error_mw": mean_err,
        "implied_eur": implied_eur,
        "mean_spread_eur_mwh": _round_opt(_mean(spreads), 2),
        # Unrounded raw values used for rolling averages before stripping.
        "_raw_eur": {
            comp: (SPREAD_PER_MW[comp] * _mean(errs[comp])) if errs[comp] else None  # type: ignore[operator]
            for comp in COMPONENTS
        },
    }


def _compute_provider_mae(
    dates: list[str],
    outlook_map: dict[str, dict[str, Any]],
    realised_map: dict[str, dict[str, Any]],
) -> dict[str, dict[str, float | int | None]]:
    result: dict[str, dict[str, float | int | None]] = {}
    for tech in TECHS:
        abs_errors: dict[str, list[float]] = {p: [] for p in PROVIDERS}
        abs_errors["da_view"] = []
        for day in dates:
            for h in range(24):
                ts = f"{day}T{h:02d}:00:00+00:00"
                out = outlook_map.get(ts)
                real = realised_map.get(ts)
                if not out or not real:
                    continue
                real_val = _finite(real.get(TRUTH_COLS[tech]))
                if real_val is None:
                    continue
                vals, da_val = _da_blend(out, tech)
                for p, v in zip(PROVIDERS, vals):
                    if v is not None:
                        abs_errors[p].append(abs(real_val - v))
                if da_val is not None:
                    abs_errors["da_view"].append(abs(real_val - da_val))
        result[tech] = {
            **{p: _round_opt(_mean(abs_errors[p]), 1) for p in PROVIDERS},
            "da_view": _round_opt(_mean(abs_errors["da_view"]), 1),
            "hours": len(abs_errors["da_view"]),
        }
    return result


def _live_prediction(path: Path) -> dict[str, Any] | None:
    """Estimate the latest upcoming live day (outlook present, no realised data yet).

    Uses DA view + trailing mean error per tech per hour-of-day bucket from realised days only:
    the last ROLLING_DAYS days for wind/solar/load, the last THERMAL_DAYS days for thermal.
    """
    if not path.is_file():
        return None

    from sf_harness.market_index import CURRENT_RELEASE_SQL, connect

    with connect(path) as db:
        db.execute("BEGIN")
        active = _active_game(db)
        if active is None:
            return None
        game_id, revision = active

        # Sort after reading so SQLite does not spill large payloads to disk
        # in the read-only dashboard container.
        brief_rows = db.execute(
            "SELECT b.delivery_day, b.gate_utc, b.payload_json FROM briefs b"
            " JOIN (SELECT delivery_day, MAX(id) AS id FROM briefs"
            "       WHERE game_id = ? AND history_revision = ?"
            "       GROUP BY delivery_day) latest ON latest.id = b.id",
            (game_id, revision),
        ).fetchall()
        if not brief_rows:
            return None
        brief_rows.sort(key=lambda row: row["delivery_day"], reverse=True)

        # Check latest release per day to see which days have realised fundamentals.
        rel_rows = db.execute(
            f"SELECT r.delivery_day, r.payload_json {CURRENT_RELEASE_SQL}"
            " WHERE r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
            (game_id, "0001-01-01", "9999-12-31"),
        ).fetchall()
        releases_by_day: dict[str, dict[str, Any]] = {
            r["delivery_day"]: json.loads(r["payload_json"]) for r in rel_rows
        }

        target_day: str | None = None
        target_gate: str | None = None
        target_outlook: dict[str, dict[str, Any]] = {}

        for brow in brief_rows:
            day_str = brow["delivery_day"]
            brief_payload = json.loads(brow["payload_json"])
            out_rows = brief_payload.get("outlook") or []
            if not out_rows:
                continue
            rel_payload = releases_by_day.get(day_str)
            realised_count = 0
            if rel_payload:
                for rrow in rel_payload.get("realised_fundamentals") or []:
                    if rrow.get("realised_available", True) and _finite(rrow.get("wind_mw")) is not None:
                        realised_count += 1
            if realised_count == 0:
                target_day = day_str
                target_gate = brow["gate_utc"]
                target_outlook = _by_hour(out_rows)
                break

        if target_day is None or not target_outlook:
            return None

        # Collect realised days strictly before target_day, preferring complete 24-hour realised days.
        brief_outlook_by_day: dict[str, dict[str, dict[str, Any]]] = {}
        for brow in brief_rows:
            if brow["delivery_day"] < target_day:
                bp = json.loads(brow["payload_json"])
                if bp.get("outlook"):
                    brief_outlook_by_day[brow["delivery_day"]] = _by_hour(bp["outlook"])

        full_realised: list[str] = []
        partial_realised: list[str] = []
        for day_str in sorted((d for d in releases_by_day if d < target_day), reverse=True):
            rel_payload = releases_by_day[day_str]
            reals = [
                rrow for rrow in (rel_payload.get("realised_fundamentals") or [])
                if rrow.get("realised_available", True) and _finite(rrow.get("wind_mw")) is not None
            ]
            if len(reals) >= 24:
                full_realised.append(day_str)
                if len(full_realised) >= THERMAL_DAYS:
                    break
            elif reals:
                partial_realised.append(day_str)

        thermal_days = sorted(full_realised[:THERMAL_DAYS]) or sorted(partial_realised[:THERMAL_DAYS])
        basis_days = thermal_days[-ROLLING_DAYS:]
        if not basis_days:
            return None

        # Per hour-of-day (0..23) trailing error buckets.
        hourly_errors: dict[str, list[list[float]]] = {
            comp: [[] for _ in range(24)] for comp in COMPONENTS
        }
        recent = set(basis_days)
        for day_str in thermal_days:
            rel_payload = releases_by_day[day_str]
            out_by_h = brief_outlook_by_day.get(day_str) or _by_hour(rel_payload.get("outlook") or [])
            real_by_h = _by_hour([
                rrow for rrow in (rel_payload.get("realised_fundamentals") or [])
                if rrow.get("realised_available", True)
            ])
            for h in range(24):
                ts = f"{day_str}T{h:02d}:00:00+00:00"
                out = out_by_h.get(ts)
                real = real_by_h.get(ts)
                if not out or not real:
                    continue
                for tech in TECHS if day_str in recent else ():
                    _, da_val = _da_blend(out, tech)
                    real_val = _finite(real.get(TRUTH_COLS[tech]))
                    if da_val is not None and real_val is not None:
                        hourly_errors[tech][h].append(real_val - da_val)
                th_ann = _finite(out.get("thermal_announced_mw"))
                th_avail = _finite(real.get("thermal_available_mw"))
                if th_ann is not None and th_avail is not None:
                    hourly_errors["thermal"][h].append(th_avail - th_ann)

    hours_out: list[dict[str, Any]] = []
    da_acc: dict[str, list[float]] = {c: [] for c in COMPONENTS}
    est_acc: dict[str, list[float]] = {c: [] for c in COMPONENTS}
    bias_acc: dict[str, list[float]] = {c: [] for c in COMPONENTS}
    eur_acc: dict[str, list[float]] = {c: [] for c in COMPONENTS}
    total_eur_acc: list[float] = []

    for h in range(24):
        ts = f"{target_day}T{h:02d}:00:00+00:00"
        out = target_outlook.get(ts)
        row: dict[str, Any] = {"delivery_utc": ts, "hour": h}
        parts_eur: list[float] = []

        for tech in TECHS:
            _, da_val = _da_blend(out, tech)
            raw_bias = _mean(hourly_errors[tech][h])
            if da_val is not None and raw_bias is not None:
                est_val = max(0.0, da_val + raw_bias)
                eff_bias = est_val - da_val
                eur_val = SPREAD_PER_MW[tech] * eff_bias
                da_acc[tech].append(da_val)
                est_acc[tech].append(est_val)
                bias_acc[tech].append(eff_bias)
                eur_acc[tech].append(eur_val)
                parts_eur.append(eur_val)
            else:
                est_val = None
                eff_bias = raw_bias
                eur_val = None
            row[tech] = {
                "da_view": _round_opt(da_val, 1),
                "bias_mw": _round_opt(eff_bias, 1),
                "estimate_mw": _round_opt(est_val, 1),
                "implied_eur": _round_opt(eur_val, 2),
            }

        th_ann = _finite(out.get("thermal_announced_mw")) if out else None
        th_raw_bias = _mean(hourly_errors["thermal"][h])
        if th_ann is not None and th_raw_bias is not None:
            th_est = max(0.0, th_ann + th_raw_bias)
            th_eff_bias = th_est - th_ann
            th_eur = SPREAD_PER_MW["thermal"] * th_eff_bias
            da_acc["thermal"].append(th_ann)
            est_acc["thermal"].append(th_est)
            bias_acc["thermal"].append(th_eff_bias)
            eur_acc["thermal"].append(th_eur)
            parts_eur.append(th_eur)
        else:
            th_est = None
            th_eff_bias = th_raw_bias
            th_eur = None

        row["thermal"] = {
            "announced": _round_opt(th_ann, 1),
            "bias_mw": _round_opt(th_eff_bias, 1),
            "estimate_mw": _round_opt(th_est, 1),
            "implied_eur": _round_opt(th_eur, 2),
        }
        tot_eur = sum(parts_eur) if len(parts_eur) == 4 else None
        if tot_eur is not None:
            total_eur_acc.append(tot_eur)
        row["implied_total_eur"] = _round_opt(tot_eur, 2)
        hours_out.append(row)

    return {
        "day": target_day,
        "gate_utc": target_gate,
        "basis_days": basis_days,
        "thermal_basis_days": len(thermal_days),
        "summary": {
            "mean_da_view_mw": {c: _round_opt(_mean(da_acc[c]), 1) for c in COMPONENTS},
            "mean_estimate_mw": {c: _round_opt(_mean(est_acc[c]), 1) for c in COMPONENTS},
            "mean_bias_mw": {c: _round_opt(_mean(bias_acc[c]), 1) for c in COMPONENTS},
            "mean_implied_eur": {
                **{c: _round_opt(_mean(eur_acc[c]), 2) for c in COMPONENTS},
                "total": _round_opt(_mean(total_eur_acc), 2),
            },
        },
        "hours": hours_out,
    }


def weather_range(
    market_db: Path,
    history_dirs: tuple[Path, ...],
    source: str,
    start: date,
    stop: date,
) -> dict[str, Any]:
    """Build hourly weather forecasts/realised, daily errors, rolling implied EUR, provider MAE, and live prediction."""
    # Fetch ROLLING_DAYS - 1 extra lead-in days so 7-day rolling averages are warmed up on day 0.
    lead_in = min(ROLLING_DAYS - 1, (start - date.min).days)
    fetch_start = start - timedelta(days=lead_in)
    all_dates = [
        (fetch_start + timedelta(days=i)).isoformat()
        for i in range((stop - fetch_start).days)
    ]
    window_dates = all_dates[lead_in:]

    if source == "live":
        outlook_map, realised_map, spread_map = _load_live_window(market_db, fetch_start, stop)
    else:
        outlook_map, realised_map, spread_map = _load_archive_window(history_dirs, all_dates)

    all_daily = [_daily_stats(day, outlook_map, realised_map, spread_map) for day in all_dates]

    daily_out: list[dict[str, Any]] = []
    for idx in range(lead_in, len(all_daily)):
        current = all_daily[idx]
        if current["realised_hours"] == 0:
            rolling: dict[str, float | None] = {c: None for c in (*COMPONENTS, "total")}
        else:
            window_slice = all_daily[idx - lead_in : idx + 1]
            rolling = {}
            rolling_parts: list[float] = []
            for comp in COMPONENTS:
                vals = [d["_raw_eur"][comp] for d in window_slice if d["_raw_eur"][comp] is not None]
                m = _mean(vals)
                rolling[comp] = _round_opt(m, 2)
                if m is not None:
                    rolling_parts.append(m)
            rolling["total"] = _round_opt(sum(rolling_parts), 2) if len(rolling_parts) == 4 else None

        entry = {k: v for k, v in current.items() if k != "_raw_eur"}
        entry["rolling_7d_implied_eur"] = rolling
        daily_out.append(entry)

    hours_out: list[dict[str, Any]] = []
    for day in window_dates:
        for h in range(24):
            ts = f"{day}T{h:02d}:00:00+00:00"
            out = outlook_map.get(ts)
            real = realised_map.get(ts)
            if not out and not real:
                continue
            hours_out.append(_build_hour_record(ts, day, h, out, real, spread_map.get(ts)))

    return {
        "source": source,
        "start": window_dates[0],
        "end": window_dates[-1],
        "days_requested": len(window_dates),
        "constants": {
            "da_weights": {k: list(v) for k, v in DA_WEIGHTS.items()},
            "spread_per_mw": dict(SPREAD_PER_MW),
        },
        "hours": hours_out,
        "daily": daily_out,
        "provider_mae": _compute_provider_mae(window_dates, outlook_map, realised_map),
        "prediction": _live_prediction(market_db) if source == "live" else None,
    }
