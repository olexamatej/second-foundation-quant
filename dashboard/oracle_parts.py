"""Oracle Per-Parts Diagnostics backend for Strategy Lab (`GET /api/oracle/parts`).

Combines:
  1. Live VM SQLite (`live.sqlite3`) Oracle per-parts breakdown (computed on the fly in <50ms
     using pure-Python `sf_harness.oracle_core` + `sf_harness.market_index`, zero numpy/pandas
     dependency).
  2. Saved historical per-parts scorecards from `<runs_dir>/oracle_parts*.json` (produced by
     `uv run python -m bot.oracle_eval --json-out runs/oracle_parts.json`).
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from sf_harness.market_index import connect, latest_market, latest_oracle_context, latest_own_results

# Round 2 of the game: first 60 MW delivery day (leaderboard round 212).
try:  # package import (tests, container) or script run (python dashboard/server.py)
    from .teams_analysis import ROUND2_START
except ImportError:
    from teams_analysis import ROUND2_START
from sf_harness.oracle_core import (
    COMPONENTS,
    DEFAULT_LIVE_CAP_MW,
    K_TOTAL_DEFAULT,
    decompose_fundamentals,
    oracle_hour_result,
    summarize_oracle_window,
)


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _pearson(xs: list[float], ys: list[float]) -> float | None:
    n = len(xs)
    if n < 3:
        return None
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = sum((x - mx) ** 2 for x in xs) ** 0.5
    dy = sum((y - my) ** 2 for y in ys) ** 0.5
    if dx <= 1e-12 or dy <= 1e-12:
        return None
    return round(num / (dx * dy), 3)


def _std(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return round((sum((x - m) ** 2 for x in xs) / n) ** 0.5, 2)


def _live_oracle_parts(market_db: Path, *, days: int | None = None, end: str | None = None, strategy: str | None = None, start: str | None = None) -> dict[str, Any] | None:
    """Compute paired live Oracle attribution for a current or mixed-strategy window."""
    if not market_db.is_file():
        return None

    with connect(market_db) as db:
        db.execute("BEGIN")
        game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
        if game is None:
            return None
        game_id = str(game[0])
        bounds_row = db.execute(
            "SELECT MIN(r.delivery_day) AS lo, MAX(r.delivery_day) AS hi"
            " FROM releases r JOIN games g USING (game_id)"
            " WHERE r.game_id = ? AND r.history_revision = g.history_revision"
            " AND r.available AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL",
            (game_id,),
        ).fetchone()
        if bounds_row is None or not bounds_row["lo"] or not bounds_row["hi"]:
            return None
        latest_complete = db.execute(
            "SELECT MAX(delivery_day) AS day FROM releases r JOIN games g USING (game_id)"
            " WHERE r.game_id=? AND r.history_revision=g.history_revision AND r.available AND r.complete"
            " AND r.voided_by IS NULL AND r.source_round_id IS NOT NULL", (game_id,),
        ).fetchone()["day"]
        if latest_complete is None:
            return None
        end_d = date.fromisoformat(end) + timedelta(days=1) if end else date.fromisoformat(latest_complete) + timedelta(days=1)
        if end_d > date.fromisoformat(latest_complete) + timedelta(days=1):
            raise ValueError(f"end must not be later than latest complete day {latest_complete}")
        start_d = date.fromisoformat(bounds_row["lo"])
        if start:
            # A pinned window start (round=r2): clamp it to the live game bounds.
            start_d = max(start_d, date.fromisoformat(start))
        if days is not None:
            start_d = max(start_d, end_d - timedelta(days=days))
        if start_d >= end_d:
            raise ValueError("The requested window is outside the live game")

        hours = latest_market(db, game_id, start_d, end_d)
        own = latest_own_results(db, game_id, start_d, end_d)
        oracle_ctx = latest_oracle_context(db, game_id, start_d, end_d)

    if not hours:
        return None
    day_list = [(start_d + timedelta(days=i)).isoformat() for i in range((end_d - start_d).days)]
    try:
        from .live_pair import _live_logs_path, settled_strategy_labels
    except ImportError:
        from live_pair import _live_logs_path, settled_strategy_labels
    live_logs = _live_logs_path(market_db)
    labels = settled_strategy_labels(market_db, live_logs, day_list)
    if strategy is not None and not strategy.strip():
        raise ValueError("strategy must be a non-empty exact label")

    oracle_rows: list[dict[str, Any]] = []
    settled_records: list[dict[str, Any]] = []

    for h in hours:
        if not h.get("realised_available"):
            continue
        sp = h.get("spread_eur_mwh")
        if sp is None:
            continue
        t = h["delivery_utc"]
        day_str = t[:10]
        cap_buy, cap_sell = oracle_ctx["caps_by_day"].get(day_str, (DEFAULT_LIVE_CAP_MW, DEFAULT_LIVE_CAP_MW))
        comps = decompose_fundamentals(
            float(sp),
            oracle_ctx["outlook"].get(t),
            oracle_ctx["realised"].get(t),
        )
        ores = oracle_hour_result(
            float(sp),
            cap_buy_mw=cap_buy,
            cap_sell_mw=cap_sell,
            k_eff=K_TOTAL_DEFAULT,
            fundamentals=comps,
        )
        if ores is None:
            continue

        team = own.get(t)
        label = labels.get(day_str)
        if strategy and label != strategy:
            continue
        own_pnl = None if team is None else float(team["pnl_eur"])
        own_mw = None if (team is None or team.get("net_energy_mwh") is None) else float(team["net_energy_mwh"])
        if own_pnl is None or own_mw is None:
            continue  # all summary, breakdown and trend values use identical paired hours

        oracle_rows.append({
            "delivery_utc": t,
            "spread_eur_mwh": float(sp),
            "oracle_result": ores,
            "team_result": {"pnl_eur": own_pnl, "net_energy_mwh": own_mw, "strategy": label},
        })
        settled_records.append({
            "delivery_utc": t,
            "day": day_str,
            "hour": int(t[11:13]),
            "cap_mw": float(ores["cap_mw"]),
            "spread": float(sp),
            "oracle_pnl": float(ores["pnl_eur"]),
            "oracle_mw": float(ores["net_energy_mwh"]),
            "team_pnl": own_pnl,
            "team_mw": own_mw,
            "strategy": label,
            "comps": comps,
        })

    if not settled_records:
        return None
    covered_days = sorted({r["day"] for r in settled_records})
    expected_days = sorted(set(day_list) & set(labels)) if strategy else covered_days
    coverage_denominator = 24 * max(1, len(expected_days))

    base = summarize_oracle_window(oracle_rows) or {}
    start_day = settled_records[0]["day"]
    end_day = settled_records[-1]["day"]

    # Per-fundamental correlation + dominant-driver capture
    comp_rows: list[dict[str, Any]] = []
    dom_stats: dict[str, dict[str, float]] = {
        c: {"hours": 0, "orc_pnl": 0.0, "team_pnl": 0.0, "filled": 0, "hits": 0}
        for c in COMPONENTS
    }
    for r in settled_records:
        comps = r["comps"]
        if not comps:
            continue
        dom_c = max(COMPONENTS, key=lambda name: abs(float(comps.get(name, 0.0))))
        st = dom_stats[dom_c]
        st["hours"] += 1
        st["orc_pnl"] += r["oracle_pnl"]
        if r["team_pnl"] is not None:
            st["team_pnl"] += r["team_pnl"]
            if abs(r["team_mw"] or 0.0) > 1e-6:
                st["filled"] += 1
                if (r["team_mw"] or 0.0) * r["spread"] > 0:
                    st["hits"] += 1

    base_comp_map = {c["component"]: c for c in base.get("components", [])}
    for c in COMPONENTS:
        s_vals: list[float] = []
        sp_vals: list[float] = []
        tm_vals: list[float] = []
        s_for_tm: list[float] = []
        for r in settled_records:
            comps = r["comps"]
            if not comps or c not in comps:
                continue
            sv = float(comps[c])
            s_vals.append(sv)
            sp_vals.append(r["spread"])
            if r["team_mw"] is not None:
                s_for_tm.append(sv)
                tm_vals.append(r["team_mw"])
        b = base_comp_map.get(c, {})
        ds = dom_stats[c]
        dom_cap = round(100.0 * ds["team_pnl"] / ds["orc_pnl"], 1) if ds["orc_pnl"] > 0 else 0.0
        dom_hit = round(100.0 * ds["hits"] / ds["filled"], 1) if ds["filled"] > 0 else 0.0
        comp_rows.append({
            "component": c,
            "share_pct": b.get("share_pct", 0.0),
            "contrib_eur": round(float(b.get("contribution_eur", 0.0))),
            "standalone_eur": round(float(b.get("standalone_eur", 0.0))),
            "std_eur": _std(s_vals),
            "corr_spread": _pearson(s_vals, sp_vals),
            "corr_team_mw": _pearson(s_for_tm, tm_vals),
            "dom_hours": int(ds["hours"]),
            "dom_capture_pct": dom_cap,
            "dom_hit_pct": dom_hit,
            "dom_gap_eur": round(ds["orc_pnl"] - ds["team_pnl"]),
        })

    # Signed tails & asymmetry
    tail_bins = [
        ("<-60 crash", lambda s: s < -60.0),
        ("-60..-20 neg", lambda s: -60.0 <= s < -20.0),
        ("-20..0 mild neg", lambda s: -20.0 <= s < 0.0),
        ("0..+20 mild pos", lambda s: 0.0 <= s < 20.0),
        ("+20..+60 pos", lambda s: 20.0 <= s < 60.0),
        (">+60 spike", lambda s: s >= 60.0),
    ]
    signed_tails: list[dict[str, Any]] = []
    for label, pred in tail_bins:
        sub = [r for r in settled_records if pred(r["spread"])]
        if not sub:
            continue
        op = sum(r["oracle_pnl"] for r in sub)
        tp = sum(r["team_pnl"] for r in sub if r["team_pnl"] is not None)
        filled = [r for r in sub if abs(r["team_mw"] or 0.0) > 1e-6]
        hits = sum(1 for r in filled if (r["team_mw"] or 0.0) * r["spread"] > 0)
        signed_tails.append({
            "bucket": label,
            "hours": len(sub),
            "avg_abs_spread": round(sum(abs(r["spread"]) for r in sub) / len(sub), 1),
            "oracle_pnl_eur": round(op),
            "team_pnl_eur": round(tp),
            "capture_pct": round(100.0 * tp / op, 1) if op > 0 else 0.0,
            "hit_pct": round(100.0 * hits / len(filled), 1) if filled else 0.0,
        })

    # Mutually exclusive execution attribution.  These are the primary live lacks;
    # fundamentals/time slices below overlap with them and must not be added.
    for r in settled_records:
        r["fill_status"] = (
            "wrong_side" if r["team_mw"] * r["spread"] < 0
            else "flat" if abs(r["team_mw"]) < 1e-6
            else "below_oracle_size" if r["team_mw"] * r["spread"] > 0 and abs(r["team_mw"]) < abs(r["oracle_mw"]) - 0.001
            else "at_or_above_oracle_size"
        )
    execution_status = []
    for status in ("wrong_side", "flat", "below_oracle_size", "at_or_above_oracle_size"):
        subset = [r for r in settled_records if r["fill_status"] == status]
        if not subset:
            continue
        op = sum(r["oracle_pnl"] for r in subset)
        tp = sum(r["team_pnl"] for r in subset)
        execution_status.append({
            "fill_status": status,
            "hours": len(subset),
            "oracle_pnl_eur": round(op),
            "team_pnl_eur": round(tp),
            "capture_pct": round(100 * tp / op, 1) if op > 0 else None,
            "gap_eur": round(op - tp),
        })
    # Daily trend (only fully paired settled hours)
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in settled_records:
        by_day[r["day"]].append(r)
    daily_trend: list[dict[str, Any]] = []
    cum_orc = 0.0
    cum_team = 0.0
    for day in sorted(by_day):
        rows_d = by_day[day]
        op = sum(r["oracle_pnl"] for r in rows_d)
        has_team = any(r["team_pnl"] is not None for r in rows_d)
        tp = sum(r["team_pnl"] for r in rows_d if r["team_pnl"] is not None) if has_team else None
        cum_orc += op
        if tp is not None:
            cum_team += tp
        daily_trend.append({
            "day": day,
            "hours": len(rows_d),
            "cap_mw": max(r["cap_mw"] for r in rows_d),
            "avg_abs_spread": round(sum(abs(r["spread"]) for r in rows_d) / len(rows_d), 1),
            "oracle_pnl_eur": round(op),
            "team_pnl_eur": None if tp is None else round(tp),
            "capture_pct": None if (tp is None or op <= 0) else round(100.0 * tp / op, 1),
            "cum_oracle_eur": round(cum_orc),
            "cum_team_eur": round(cum_team),
        })

    # Automated live lacks. Execution is disjoint; all later slices overlap.
    n_days = max(1, len(by_day))
    total_gap = sum(r["oracle_pnl"] - r["team_pnl"] for r in settled_records)
    live_lacks: list[dict[str, Any]] = []
    for row in execution_status:
        if row["fill_status"] in ("wrong_side", "flat") and row["gap_eur"] > 0:
            live_lacks.append({
                "severity": "HIGH",
                "part": "execution",
                "label": "Wrong-side hodiny" if row["fill_status"] == "wrong_side" else "Flat / missed fills",
                "impact_eur_day": round(row["gap_eur"] / n_days),
                "evidence": f"{row['hours']} h, gap {row['gap_eur']:,} EUR, {100 * row['gap_eur'] / total_gap:.1f}% celkového gapu" if total_gap else f"{row['hours']} h",
            })
    for c in comp_rows:
        if c["component"] == "residual":
            continue
        if c["share_pct"] >= 10.0 and c["dom_capture_pct"] < 35.0:
            gap_d = round(c["dom_gap_eur"] / n_days)
            live_lacks.append({
                "severity": "HIGH" if c["share_pct"] >= 25.0 else "MEDIUM",
                "part": "fundamentals",
                "label": f"Ex-post {c['component'].upper()}-dominantné hodiny ({c['share_pct']:.0f}% stropu)",
                "impact_eur_day": gap_d,
                "evidence": f"dom capture {c['dom_capture_pct']:.1f}%, corr(team_mw)={c['corr_team_mw']}, gap {c['dom_gap_eur']:,} EUR",
            })
    hr_blocks = base.get("hour_blocks", [])
    covered_blocks = [block for block in hr_blocks if block["capture_pct"] is not None]
    if covered_blocks:
        worst_h = min(covered_blocks, key=lambda b: b["capture_pct"])
        best_h = max(covered_blocks, key=lambda b: b["capture_pct"])
        if best_h["capture_pct"] - worst_h["capture_pct"] >= 6.0:
            gap_h = round((float(worst_h["oracle_pnl_eur"]) - float(worst_h["team_pnl_eur"])) / n_days)
            live_lacks.append({
                "severity": "MEDIUM",
                "part": "time_calendar",
                "label": f"Slabé nočné/hodinové okno {worst_h['block']} UTC",
                "impact_eur_day": gap_h,
                "evidence": f"{worst_h['block']} capture {worst_h['capture_pct']:.1f}% vs najlepšie {best_h['block']} {best_h['capture_pct']:.1f}%",
            })
    vol_regs = base.get("vol_regimes", [])
    if vol_regs:
        q1 = vol_regs[0]
        if q1["capture_pct"] is not None and q1["capture_pct"] < 10.0:
            live_lacks.append({
                "severity": "MEDIUM",
                "part": "volatility",
                "label": "Nízky capture v pokojných hodinách (Q1 calm)",
                "impact_eur_day": round((float(q1["oracle_pnl_eur"]) - float(q1["team_pnl_eur"])) / n_days),
                "evidence": f"Q1 calm capture {q1['capture_pct']:.1f}% ({round(q1['team_pnl_eur']):,} / {round(q1['oracle_pnl_eur']):,} EUR)",
            })
    pos_o = sum(r["oracle_pnl"] for r in settled_records if r["spread"] > 0)
    pos_t = sum(r["team_pnl"] for r in settled_records if r["spread"] > 0 and r["team_pnl"] is not None)
    neg_o = sum(r["oracle_pnl"] for r in settled_records if r["spread"] < 0)
    neg_t = sum(r["team_pnl"] for r in settled_records if r["spread"] < 0 and r["team_pnl"] is not None)
    pos_cap = round(100.0 * pos_t / pos_o, 1) if pos_o > 0 else 0.0
    neg_cap = round(100.0 * neg_t / neg_o, 1) if neg_o > 0 else 0.0
    if abs(pos_cap - neg_cap) >= 6.0:
        weak = "záporné spready (sell)" if pos_cap > neg_cap else "kladné spready (buy)"
        live_lacks.append({
            "severity": "MEDIUM",
            "part": "volatility",
            "label": f"Asymetria na live trhu: slabšie {weak}",
            "impact_eur_day": None,
            "evidence": f"pos {pos_cap:.1f}% vs neg {neg_cap:.1f}% ({pos_cap - neg_cap:+.1f} pp)",
        })

    sev_ord = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
    live_lacks.sort(key=lambda x: (sev_ord.get(x["severity"], 9), -(x["impact_eur_day"] or 0)))

    return {
        "meta": {
            "game_id": game_id,
            "start": start_day,
            "end": end_day,
            "days": len(by_day),
            "settled_hours": len(settled_records),
            "paired_hours": len(settled_records),
            "position_hours": len(settled_records),
            "coverage_pct": round(100 * len(settled_records) / coverage_denominator, 1),
            "strategy_filter": strategy,
            "scope": "current" if strategy else "mixed_strategies",
            "oracle_model": "impact_aware",
            "k_eur_per_mwh_per_mw": K_TOTAL_DEFAULT,
            "diagnostic_note": "Ex-post slices overlap; only execution statuses are disjoint. Not a causal ablation.",
            "pos_capture_pct": pos_cap,
            "neg_capture_pct": neg_cap,
        },
        "execution": execution_status,
        "summary": {k: v for k, v in base.items() if not isinstance(v, list)},
        "fundamentals": comp_rows,
        "vol_regimes": vol_regs,
        "signed_tails": signed_tails,
        "hour_blocks": hr_blocks,
        "daily_trend": daily_trend,
        "lacks": live_lacks,
    }


def _load_saved_historical_reports(runs_dir: Path) -> list[dict[str, Any]]:
    """Load saved per-parts historical JSON scorecards from `<runs_dir>/oracle_parts*.json`."""
    candidates: list[Path] = []
    for base_dir in (runs_dir, runs_dir / "oracle_eval"):
        if base_dir.is_dir():
            candidates.extend(sorted(base_dir.glob("oracle_parts*.json"), key=lambda p: p.stat().st_mtime, reverse=True))

    seen: set[str] = set()
    reports: list[dict[str, Any]] = []
    for path in candidates:
        key = str(path.resolve())
        if key in seen:
            continue
        seen.add(key)
        data = _read_json(path)
        if not data or not isinstance(data.get("strategies"), dict):
            continue
        reports.append({
            "id": path.stem,
            "file": path.name,
            "updated_ts": int(path.stat().st_mtime),
            "parts_requested": data.get("parts_requested", []),
            "comparison": data.get("comparison", []),
            "strategies": data["strategies"],
        })
    return reports


def oracle_parts_payload(runs_dir: Path, market_db: Path, *, query: str = "") -> dict[str, Any]:
    """Unified payload; `strategy=current` resolves to the latest reconciled label."""
    from urllib.parse import parse_qs

    params = parse_qs(query, keep_blank_values=True, max_num_fields=4)
    if set(params) - {"days", "end", "strategy", "round"}:
        raise ValueError("Expected optional days=1..3650, end=YYYY-MM-DD, round=r2 and strategy=current|<exact label>")
    round_q = (params.get("round") or [""])[0]
    start = None
    if round_q:
        if round_q != "r2":
            raise ValueError("round must be r2")
        start = ROUND2_START.isoformat()
    days_raw = (params.get("days") or [""])[0]
    days = None
    if days_raw:
        if not days_raw.isascii() or not days_raw.isdecimal() or not 1 <= int(days_raw) <= 3650:
            raise ValueError("days must be 1..3650")
        days = int(days_raw)
    end = (params.get("end") or [""])[0]
    if end:
        if date.fromisoformat(end).isoformat() != end:
            raise ValueError("end must be YYYY-MM-DD")
    strategy = (params.get("strategy") or [""])[0] or None
    if strategy == "current":
        try:
            from .live_pair import _live_logs_path, settled_strategy_labels
        except ImportError:
            from live_pair import _live_logs_path, settled_strategy_labels
        with connect(market_db) as db:
            game = db.execute("SELECT game_id FROM releases ORDER BY id DESC LIMIT 1").fetchone()
            latest = end or db.execute(
                "SELECT MAX(r.delivery_day) FROM releases r JOIN games g USING (game_id)"
                " WHERE r.game_id=? AND r.history_revision=g.history_revision AND r.available AND r.complete AND r.voided_by IS NULL",
                (game[0],),
            ).fetchone()[0]
        if latest is None:
            return {"live": None, "historical_reports": _load_saved_historical_reports(runs_dir)}
        live_logs = _live_logs_path(market_db)
        strategy = settled_strategy_labels(market_db, live_logs, [latest]).get(latest)
        if strategy is None:
            # No bot log on this host (e.g. the bot runs elsewhere): show all strategies, say so in meta.
            live = _live_oracle_parts(market_db, days=days, end=end or None, strategy=None, start=start)
            if live and isinstance(live.get("meta"), dict):
                live["meta"]["warning"] = "No bot log on this host, so the current strategy is unknown: showing all strategies."
            return {"live": live, "historical_reports": _load_saved_historical_reports(runs_dir)}
    return {
        "live": _live_oracle_parts(market_db, days=days, end=end or None, strategy=strategy, start=start),
        "historical_reports": _load_saved_historical_reports(runs_dir),
    }
