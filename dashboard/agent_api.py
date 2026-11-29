"""Discovery and live-market diagnostics for Strategy Lab analysis clients."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from math import fsum
from pathlib import Path

from sf_harness.oracle_core import DEFAULT_LIVE_CAP_MW, K_TOTAL_DEFAULT

if __package__:
    from .market import indexed_market
else:
    from market import indexed_market


def catalog() -> dict:
    return {
        "version": 1,
        "method": "GET",
        "path_base": "Dashboard root, e.g. http://10.77.42.1/dashboard/",
        "time": "UTC delivery dates. end is inclusive.",
        "units": {"pnl": "EUR", "prices_and_spread": "EUR/MWh", "energy": "MWh", "power": "MW"},
        "missing": "null or omitted means unavailable. Check coverage and stale fields before comparing.",
        "sources": {
            "teams": "Published leaderboard PnL. Rivals' hourly positions and strategies are not published.",
            "live": "Indexed releases for the current game, with actual team results where published.",
            "oracle_gap": "Impact-aware hindsight ceiling, paired with published team PnL on the same hours.",
            "oracle_parts": "Live hindsight attribution and saved historical research scorecards.",
            "runs": "Saved harness metrics and gates. Selected runs expose aggregate summaries only. Holdout is excluded.",
            "replays": "Saved dev harness simulations on captured live briefs, with a fixed-price fill model.",
        },
        "endpoints": {
            "schema": {
                "path": "api/agent/v1/schema",
                "description": "Machine-readable round datasets, UTC bounds, field units, gate-vs-ex-post availability and join keys.",
            },
            "round_analysis": {
                "path": "api/agent/v1/rounds/r2/analysis",
                "alternatives": ["api/agent/v1/rounds/r3/analysis (once 180 MW delivery days are indexed)"],
                "query": {"start": "optional YYYY-MM-DD", "end": "optional inclusive YYYY-MM-DD", "stop": "optional exclusive YYYY-MM-DD", "fields": "optional comma-separated dotted row keys", "format": "json or csv"},
                "description": "Joined hourly market, known-at-gate forecasts, ex-post fundamentals, own results, impact-aware Oracle and simple diagnostic nowcast. No local joining needed. R2 begins on simulated delivery day 2025-07-31 and defaults to the latest indexed R2 day. R3 starts at 04:00 CET on the event clock and is detected from the first 20-second, 180 MW brief.",
            },
            "round_diagnosis": {
                "path": "api/agent/v1/rounds/r2/diagnosis",
                "query": {"start": "optional YYYY-MM-DD", "end": "optional inclusive YYYY-MM-DD", "group_by": "comma-separated hour,weekday,driver,regime,day,strategy,phase,fill_status"},
                "description": "Daily and ranked UTC-hour, weekday, driver, regime and execution gaps; top gap hours/days with coverage. Ex-post overlapping diagnostics, not causal ablations.",
            },
            "round_explain": {
                "path": "api/agent/v1/rounds/r2/hours/2025-07-31T00:00:00Z/explain",
                "path_parameters": {"timestamp": "ISO datetime including Z or UTC offset"},
                "description": "One-hour availability timeline, forecasts/errors, own position, Oracle, gate brief, actual submission and settlement. Internal bot signals are null when not persisted; the labelled nowcast is diagnostic, not the deployed signal.",
            },
            "round_competitors": {
                "path": "api/agent/v1/rounds/r2/competitors",
                "query": {"start": "optional YYYY-MM-DD", "end": "optional inclusive YYYY-MM-DD"},
                "description": "All teams' observed daily PnL and ranks, leaders and clusters. Styles are inferred; rivals' hourly positions and strategies are not published.",
            },
            "run_compare": {
                "path": "api/agent/v1/runs/compare",
                "query": {"candidate": "required dev run ID", "baseline": "required dev run ID", "metric": "period_score or total_PnL; latter scales daily_PnL_per_MW by 60 MW only"},
                "description": "Descriptive paired saved-period deltas, months and drop-top-five sensitivity. Reads dev only, never holdout, does not run a gate or replace sf-harness eval.",
            },
            "rounds": {
                "path": "api/agent/v1/rounds",
                "query": {"day": "required YYYY-MM-DD"},
                "description": "Find captured round IDs for a delivery day in the active game.",
            },
            "round_context": {
                "path": "api/agent/v1/rounds/{round_id}",
                "path_parameters": {"round_id": "UUID from rounds or day_analysis"},
                "description": "Captured gate brief, release/revision provenance, our submission and links to related data.",
            },
            "round_execution": {
                "path": "api/agent/v1/rounds/{round_id}/execution",
                "path_parameters": {"round_id": "UUID from rounds or day_analysis"},
                "description": "Our accepted revision and recorded order-level settlement, with PnL reconciliation and coverage.",
            },
            "teams": {
                "path": "api/agent/v1/teams",
                "query": {"days": ["1", "7", "14", "30", "r2", "all"], "end": "optional YYYY-MM-DD from available_days; r2 anchors the start at Round 2's first 60 MW delivery day (2025-07-31)"},
                "description": "All teams, every published daily PnL in the window, rankings, benchmarks and regime losses.",
            },
            "team_day": {
                "path": "api/teams/day",
                "query": {"day": "optional YYYY-MM-DD; defaults to latest leaderboard day"},
                "description": "All daily team ranks/PnL, frictionless benchmarks, strategy proxies and hourly gaps for our team.",
            },
            "oracle_gap": {
                "path": "api/agent/v1/oracle-gap",
                "query": {"days": "1..30; default 7", "end": "optional YYYY-MM-DD; defaults to latest complete indexed day"},
                "description": "Matched Oracle capture and gap in EUR by day, UTC hour, spread side and size, driver and fill status.",
            },
            "oracle_parts": {
                "path": "api/oracle/parts",
                "query": {"strategy": "current or exact reconciled label; omitted = mixed strategies", "days": "1..3650", "end": "optional YYYY-MM-DD", "round": "r2 pins the window start at Round 2's first 60 MW delivery day (2025-07-31)"},
                "description": "Paired live lacks, disjoint execution gap, overlapping ex-post fundamentals/tails/time and separate saved historical reports.",
            },
            "market_days": {
                "path": "api/market/days",
                "description": "Available live and archive dates, latest settlement, deployed strategy labels and saved bot IDs.",
            },
            "market_range": {
                "path": "api/market/range",
                "query": {"source": ["live", "archive"], "end": "YYYY-MM-DD", "days": "1..1500; or use explicit start/end(/stop)/round=r1|r2|r3"},
                "description": "Hourly market prices, volume, spread, team results, impact-aware Oracle and pre-evaluated bots.",
            },
            "market_day": {
                "path": "api/market/days/{day}",
                "path_parameters": {"day": "YYYY-MM-DD"},
                "description": "Prices, spreads, Oracle and published own results for a single date.",
            },
            "day_analysis": {
                "path": "api/market/analysis",
                "query": {"day": "optional YYYY-MM-DD; defaults to latest day with settlement if available"},
                "description": "Round and gate metadata, order constraints, hourly fills and spread decomposition.",
            },
            "weather": {
                "path": "api/weather",
                "query": {"source": ["live", "archive"], "end": "YYYY-MM-DD", "days": "1..60 legacy; or start/end(/stop)/round, maximum 366 days"},
                "description": "Hourly provider forecasts, realised fundamentals, error metrics and live next-day estimate.",
            },
            "runs": {
                "path": "api/runs",
                "query": {"filters": "problem,zone,strategy,sort=timestamp|score|run_id,limit=1..500,offset,baseline_run_id,gate_passed,reference,git_sha,q", "holdout": "excluded"},
                "description": "Dev/select run summaries, fingerprints, parameters, metrics, gate/baseline and failed attempts, with optional filtering.",
            },
            "run_detail": {
                "path": "api/runs/{run_id}",
                "path_parameters": {"run_id": "ID from runs; dev only"},
                "description": "Harness summary, per-period scores and regimes when saved.",
            },
            "eval_jobs": {
                "path": "api/eval-jobs",
                "methods": ["GET", "POST"],
                "query": {"limit": "optional 1..100 for GET; default 30"},
                "body": {
                    "dataset": "'historical' (archive only -> market_historical) or 'full' (archive + captured live -> market_full)",
                    "problem": "optional override: market_historical, market_full, wind_tail_archive",
                    "strategy": "required; short bot id (e.g. v2rs, v3) or module:callable",
                    "params": "optional JSON object of strategy overrides",
                    "baseline": "optional run_id to gate against",
                    "note": "optional note",
                    "start": "optional YYYY-MM-DD",
                    "stop": "optional YYYY-MM-DD (exclusive)",
                    "timeout": "optional 10..3600 seconds (default 600)",
                    "causality_check": "optional boolean",
                    "bundle_tar_gz_b64": "optional base64 tar.gz code overlay (auto-bundled from server if omitted)",
                },
                "description": "GET MetaCentrum workers, available datasets/strategies and recent dev eval jobs; POST to submit a MetaCentrum dev eval job.",
            },
            "eval_job_detail": {
                "path": "api/eval-jobs/{job_id}",
                "path_parameters": {"job_id": "32-char hex job ID from POST api/eval-jobs"},
                "description": "Read job status, result run_id/summary and stdout/stderr logs from MetaCentrum.",
            },
            "eval_job_cancel": {
                "path": "api/eval-jobs/{job_id}/cancel",
                "method": "POST",
                "path_parameters": {"job_id": "32-char hex job ID"},
                "description": "Cancel a queued MetaCentrum eval job.",
            },
            "replay_settings": {
                "path": "api/market/replay/settings",
                "description": "Configured bots and latest saved replay job, if any.",
            },
            "replay": {
                "path": "api/market/replay/{job}",
                "path_parameters": {"job": "job ID or window_YYYY-MM-DD_N for a saved N-day window (1..30)"},
                "description": "Saved replay status, run IDs, actual paired totals where available, and simulated hourly results including Oracle.",
            },
        },
    }


def _hour_gap(row: dict) -> dict:
    oracle = row["oracle_result"]
    team = row.get("team_result", {})
    pnl = team.get("pnl_eur")
    position = team.get("net_energy_mwh")
    spread = row["spread_eur_mwh"]
    side = "buy" if spread > 0 else ("sell" if spread < 0 else "flat")
    size = "<20" if abs(spread) < 20 else ("20_to_<60" if abs(spread) < 60 else ">=60")
    components = oracle.get("components_eur")
    driver = max(components, key=lambda name: abs(components[name])) if components else "unknown"

    if pnl is None:
        status = "unpaired"
    elif position is None:
        status = "unknown_position"
    elif side == "flat":
        status = "zero_spread"
    elif abs(position) < 1e-6:
        status = "flat"
    elif position * spread < 0:
        status = "wrong_side"
    elif abs(position) < abs(oracle["net_energy_mwh"]) - 0.001:
        status = "below_oracle_size"
    else:
        status = "at_or_above_oracle_size"
    return {
        "delivery_utc": row["delivery_utc"],
        "round_id": row["round_id"],
        "history_revision": row["history_revision"],
        "data_version": row["data_version"],
        "first_seen_utc": row["first_seen_utc"],
        "spread_eur_mwh": spread,
        "spread_side": side,
        "abs_spread_bucket": size,
        "dominant_driver": driver,
        "fill_status": status,
        "oracle_pnl_eur": oracle["pnl_eur"],
        "frictionless_pnl_eur": oracle["frictionless_pnl_eur"],
        "oracle_net_energy_mwh": oracle["net_energy_mwh"],
        "oracle_cap_mw": oracle["cap_mw"],
        "oracle_impact_tax_eur": oracle["impact_tax_eur"],
        "oracle_components_eur": components,
        "team_pnl_eur": pnl,
        "team_net_energy_mwh": position,
        "strategy": team.get("strategy"),
        "gap_eur": round(oracle["pnl_eur"] - pnl, 2) if pnl is not None else None,
    }


def _gap_totals(hours: list[dict]) -> dict:
    paired = [h for h in hours if h["team_pnl_eur"] is not None]
    oracle = fsum(h["oracle_pnl_eur"] for h in paired)
    frictionless = fsum(h["frictionless_pnl_eur"] for h in paired)
    team = fsum(h["team_pnl_eur"] for h in paired)
    return {
        "settled_hours": len(hours),
        "paired_hours": len(paired),
        "position_hours": sum(h["team_net_energy_mwh"] is not None for h in paired),
        "oracle_pnl_all_settled_eur": round(fsum(h["oracle_pnl_eur"] for h in hours), 2) if hours else None,
        "oracle_pnl_eur": round(oracle, 2) if paired else None,
        "frictionless_pnl_eur": round(frictionless, 2) if paired else None,
        "team_pnl_eur": round(team, 2) if paired else None,
        "gap_eur": round(oracle - team, 2) if paired else None,
        "frictionless_gap_eur": round(frictionless - team, 2) if paired else None,
        "capture_pct": round(100 * team / oracle, 2) if oracle > 0 else None,
    }


def oracle_gap(market_db: Path, start: date, stop: date) -> dict:
    """Compare an indexed UTC window with both ceilings on identical published hours."""
    rows = indexed_market(market_db, (start, stop), with_team=True, with_oracle=True)
    hours = [_hour_gap(row) for row in rows if row.get("oracle_result") is not None]
    days = {(start + timedelta(days=i)).isoformat(): [] for i in range((stop - start).days)}
    dimensions = ("spread_side", "abs_spread_bucket", "dominant_driver", "fill_status")
    groups = {key: defaultdict(list) for key in ("hour_utc", *dimensions)}
    for hour in hours:
        delivery = hour["delivery_utc"]
        days[delivery[:10]].append(hour)
        groups["hour_utc"][int(delivery[11:13])].append(hour)
        for key in dimensions:
            groups[key][hour[key]].append(hour)
    return {
        "source": "live",
        "window": {"start": str(start), "end": str(stop - timedelta(days=1)), "days": len(days)},
        "oracle_model": {
            "name": "impact_aware",
            "impact_eur_per_mwh_per_mw": K_TOTAL_DEFAULT,
            "fallback_cap_mw": DEFAULT_LIVE_CAP_MW,
        },
        "summary": {
            "indexed_hours": len(rows),
            "expected_hours": len(days) * 24,
            **_gap_totals(hours),
        },
        "daily": [{"day": day, **_gap_totals(group)} for day, group in days.items()],
        "breakdowns": {
            key: [{key: value, **_gap_totals(group)} for value, group in sorted(buckets.items())]
            for key, buckets in groups.items()
        },
        "hours": hours,
    }
