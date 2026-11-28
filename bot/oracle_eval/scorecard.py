"""Automated Lack / Bottleneck Scorecard & Multi-Strategy Per-Parts Runner."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from bot import oracle as orc
from bot.impact import REALISED_K_IMBALANCE
from bot.oracle_eval.parts import (
    ALL_PARTS,
    PartContext,
    PartResult,
    build_context,
    eval_crowd_part,
    eval_execution_mm_part,
    eval_fundamentals_part,
    eval_live_part,
    eval_time_calendar_part,
    eval_volatility_part,
    eval_waterfall_part,
)


@dataclass
class BottleneckFinding:
    """One ranked gap where the current model lacks relative to the Oracle."""

    rank: int
    part: str
    severity: str       # HIGH / MEDIUM / LOW / INFO
    label: str
    impact_eur_day: float | None
    metric: str
    diagnosis: str


def diagnose_lacks(parts: dict[str, PartResult], n_days: int) -> list[BottleneckFinding]:
    """Turn the per-part diagnostic results into a ranked list of concrete model lacks."""
    findings: list[BottleneckFinding] = []
    days_div = max(1, n_days)

    # 1. Waterfall lacks (signal vs DA vs execution)
    wf = parts.get("waterfall")
    if wf is not None:
        s = wf.summary
        if "direction_gap_daily_eur" in s and s["direction_gap_daily_eur"] > 5000:
            findings.append(BottleneckFinding(
                rank=0, part="waterfall", severity="HIGH",
                label="Direction signal gap (wrong side of spread)",
                impact_eur_day=s["direction_gap_daily_eur"],
                metric=f"+{s['direction_gap_daily_eur']:,.0f} EUR/d if true sign at bot's own sizing",
                diagnosis="Largest single bottleneck: improving spread direction accuracy beats any execution tweak.",
            ))
        if "da_error_at_L0_daily_eur" in s and abs(s["da_error_at_L0_daily_eur"]) >= 500:
            sev = "MEDIUM" if s["da_error_at_L0_daily_eur"] > 1500 else "LOW"
            findings.append(BottleneckFinding(
                rank=0, part="waterfall", severity=sev,
                label="DA clearing-price forecast error in limit book",
                impact_eur_day=s["da_error_at_L0_daily_eur"],
                metric=f"{s['da_error_at_L0_daily_eur']:+,.0f} EUR/d at L0 ({s.get('da_error_at_L1_daily_eur', 0):+,.0f}/d at L1)",
                diagnosis="Errors in d_hat shift limit tranches away from the clearing price, causing missed fills or adverse fills.",
            ))
        if "vol_sizing_gap_daily_eur" in s and s["vol_sizing_gap_daily_eur"] >= 500:
            findings.append(BottleneckFinding(
                rank=0, part="waterfall", severity="MEDIUM" if s["vol_sizing_gap_daily_eur"] > 2000 else "LOW",
                label="Volatility / magnitude sizing gap",
                impact_eur_day=s["vol_sizing_gap_daily_eur"],
                metric=f"{s['vol_sizing_gap_daily_eur']:+,.0f} EUR/d with true |spread| sizing at bot's own sign",
                diagnosis="Sizing trades too uniformly across calm vs volatile hours.",
            ))

    # 2. Fundamental signal lacks
    fund = parts.get("fundamentals")
    if fund is not None and "fundamentals" in fund.tables:
        df = fund.tables["fundamentals"]
        for r in df.itertuples(index=False):
            if r.component == "residual":
                continue
            share = float(getattr(r, "_1")) if hasattr(r, "_1") else float(df.loc[df["component"] == r.component, "share%"].iloc[0])
            row = df[df["component"] == r.component].iloc[0]
            share = float(row["share%"])
            dom_cap = float(row["dom_capture%"])
            dom_gap_d = float(row["dom_gap_EUR"]) / days_div
            corr_net = float(row["corr_net_mw"])
            if share >= 8.0 and (dom_cap < 25.0 or corr_net < 0.15):
                sev = "HIGH" if dom_gap_d > 15000 else "MEDIUM"
                findings.append(BottleneckFinding(
                    rank=0, part="fundamentals", severity=sev,
                    label=f"Weak {r.component.upper()} imbalance capture ({share:.0f}% of ceiling)",
                    impact_eur_day=round(dom_gap_d, 1),
                    metric=f"dom capture {dom_cap:.1f}%, corr(net_mw)={corr_net:+.3f}, gap {dom_gap_d:,.0f}/d",
                    diagnosis=f"{r.component} drives {share:.1f}% of the oracle ceiling but bot only captures {dom_cap:.1f}% when {r.component} dominates.",
                ))

    # 3. Volatility / calm-regime bleed & asymmetry
    vol = parts.get("volatility")
    if vol is not None:
        s = vol.summary
        if s["q1_calm_bot_pnl"] < 0:
            bleed_d = -s["q1_calm_bot_pnl"] / days_div
            findings.append(BottleneckFinding(
                rank=0, part="volatility", severity="HIGH" if bleed_d > 1000 else "MEDIUM",
                label="Negative PnL bleed in Q1 calm hours",
                impact_eur_day=round(bleed_d, 1),
                metric=f"Q1 calm PnL {s['q1_calm_bot_pnl']:+,.0f} EUR ({s['q1_calm_capture_pct']:.1f}% capture)",
                diagnosis="Bot over-trades low-spread hours where impact tax exceeds directional edge; needs confidence / deadzone gate.",
            ))
        if abs(s["pos_neg_asymmetry_pp"]) >= 8.0:
            weak_side = "negative spreads (sell)" if s["pos_neg_asymmetry_pp"] > 0 else "positive spreads (buy)"
            findings.append(BottleneckFinding(
                rank=0, part="volatility", severity="MEDIUM",
                label=f"Directional asymmetry: weak on {weak_side}",
                impact_eur_day=None,
                metric=f"pos capture {s['pos_spread_capture_pct']:.1f}% vs neg {s['neg_spread_capture_pct']:.1f}% ({s['pos_neg_asymmetry_pp']:+.1f} pp)",
                diagnosis="Check bias in s_hat or asymmetric error in supply/demand forecasts.",
            ))

    # 4. Time & Calendar lacks
    tc = parts.get("time_calendar")
    if tc is not None:
        s = tc.summary
        if s["hour_block_spread_pp"] >= 6.0:
            t_hr = tc.tables["hour_blocks"]
            worst = t_hr.sort_values("capture%").iloc[0]
            gap_d = float(worst["gap_eur"]) / days_div
            findings.append(BottleneckFinding(
                rank=0, part="time_calendar", severity="MEDIUM",
                label=f"Weak UTC hour block: {s['worst_hour_block']}",
                impact_eur_day=round(gap_d, 1),
                metric=f"{s['worst_hour_block']} capture {s['worst_hour_capture_pct']:.1f}% vs best {s['best_hour_block']} {s['best_hour_capture_pct']:.1f}%",
                diagnosis="Per-hour model error or fill rate drops during this window; inspect hour-specific features & shrinkage.",
            ))
        if abs(s["weekend_gap_pp"]) >= 5.0:
            findings.append(BottleneckFinding(
                rank=0, part="time_calendar", severity="MEDIUM",
                label="Weekday vs weekend capture gap",
                impact_eur_day=None,
                metric=f"weekday {s['weekday_capture_pct']:.1f}% vs weekend {s['weekend_capture_pct']:.1f}% ({s['weekend_gap_pp']:+.1f} pp)",
                diagnosis="Calendar / load-profile difference between weekdays and weekends is under-modeled.",
            ))

    # 5. Execution & Market Making lacks
    ex = parts.get("execution_mm")
    if ex is not None:
        s = ex.summary
        adv = s.get("adverse_selection_edge_gap_eur_mwh")
        if adv is not None and adv > 2.0:
            findings.append(BottleneckFinding(
                rank=0, part="execution_mm", severity="MEDIUM",
                label="Limit-order adverse selection (unfilled hours are better than filled)",
                impact_eur_day=None,
                metric=f"unfilled edge exceeds filled edge by {adv:+.2f} EUR/MWh (fill rate {s['fill_rate_hrs_pct']:.1f}%)",
                diagnosis="Limit prices miss strong directional moves while getting filled on reversals; widen aggressiveness or calibrate d_hat.",
            ))
        if s.get("limit_vs_taker_daily_eur") is not None and s["limit_vs_taker_daily_eur"] < -500:
            findings.append(BottleneckFinding(
                rank=0, part="execution_mm", severity="MEDIUM",
                label="Limit ladder underperforms plain taker",
                impact_eur_day=-s["limit_vs_taker_daily_eur"],
                metric=f"limit - taker = {s['limit_vs_taker_daily_eur']:+,.0f} EUR/d",
                diagnosis="Current limit pricing loses more from missed good fills than it saves in slippage.",
            ))

    # 6. Crowd stress lacks
    cr = parts.get("crowd")
    if cr is not None:
        s = cr.summary
        mm2_edge = s.get("heavy_herd_2sided_mm_edge")
        if mm2_edge is not None and mm2_edge > 2000:
            findings.append(BottleneckFinding(
                rank=0, part="crowd", severity="HIGH" if mm2_edge > 10000 else "MEDIUM",
                label="Under heavy crowd herding, 2-sided MM outperforms single-sided book",
                impact_eur_day=mm2_edge,
                metric=f"2-sided MM gains +{mm2_edge:,.0f} EUR/d over current bot at heavy crowd",
                diagnosis="When 60/180 MW phases bring heavy herding, adding passive contrarian tranches protects and earns spread.",
            ))

    # 7. Live VM market lacks
    lv = parts.get("live")
    if lv is not None and lv.summary.get("settled_hours", 0) > 0:
        s = lv.summary
        cap_pct = s.get("capture_pct")
        if cap_pct is not None:
            findings.append(BottleneckFinding(
                rank=0, part="live", severity="INFO",
                label=f"Live VM market capture: {cap_pct:.1f}% of Oracle",
                impact_eur_day=round(float(s.get("gap_eur", 0.0)) / max(1.0, float(s.get("settled_hours", 24)) / 24.0), 1),
                metric=f"team {s.get('team_pnl_eur', 0):+,.0f} vs oracle {s.get('oracle_pnl_eur', 0):,.0f} EUR ({s.get('settled_hours')}h)",
                diagnosis="Live market ground truth from VM SQLite; compare per-part live capture against historical archive.",
            ))

    # Sort: HIGH -> MEDIUM -> LOW -> INFO, then largest EUR/day impact first
    sev_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}
    findings.sort(key=lambda f: (sev_order.get(f.severity, 9), -(f.impact_eur_day or 0.0)))
    for i, f in enumerate(findings, 1):
        f.rank = i
    return findings


def run_parts_eval(
    strategies: list[str],
    *,
    parts: tuple[str, ...] = ALL_PARTS,
    market: orc.HistoricalMarket | None = None,
    start: str = "2023-07-01",
    end: str | None = None,
    limit_mw: float = 180.0,
    max_orders: int = 10,
    crowd_std_mw: float = 0.0,
    crowd_herd_beta: float = 0.0,
    k_real: float = REALISED_K_IMBALANCE,
    include_live: bool = False,
    market_db: Path | str = orc.DEFAULT_VM_MARKET_DB,
) -> dict[str, Any]:
    """Run modular per-parts Oracle evaluation for one or more strategies (side-by-side)."""
    mkt = market or orc.load_market()
    selected = tuple(p.strip() for p in parts if p.strip())
    need_abl = any(p in selected for p in ("waterfall", "execution_mm", "crowd", "fundamentals", "volatility"))

    shared_oracles: dict[str, orc.EvalResult] = {}
    strategy_results: dict[str, dict[str, Any]] = {}
    comparison_rows: list[dict[str, Any]] = []

    live_part = eval_live_part(market_db) if include_live else None

    for spec in strategies:
        ctx = build_context(
            spec,
            mkt,
            start=start,
            end=end,
            limit_mw=limit_mw,
            max_orders=max_orders,
            crowd_std_mw=crowd_std_mw,
            crowd_herd_beta=crowd_herd_beta,
            k_real=k_real,
            need_ablations=need_abl,
            shared_oracles=shared_oracles,
        )
        part_map: dict[str, PartResult] = {}
        if "waterfall" in selected:
            part_map["waterfall"] = eval_waterfall_part(ctx)
        if "fundamentals" in selected:
            part_map["fundamentals"] = eval_fundamentals_part(ctx)
        if "volatility" in selected:
            part_map["volatility"] = eval_volatility_part(ctx)
        if "time_calendar" in selected:
            part_map["time_calendar"] = eval_time_calendar_part(ctx)
        if "execution_mm" in selected:
            part_map["execution_mm"] = eval_execution_mm_part(ctx)
        if "crowd" in selected:
            part_map["crowd"] = eval_crowd_part(ctx)
        if live_part is not None:
            part_map["live"] = live_part

        findings = diagnose_lacks(part_map, len(ctx.days))
        strategy_results[spec] = {
            "meta": {
                "strategy": spec,
                "start": ctx.start,
                "end": ctx.end,
                "n_days": len(ctx.days),
                "limit_mw": limit_mw,
                "max_orders": max_orders,
            },
            "parts": part_map,
            "findings": findings,
            "bot": ctx.bot,
            "oracle_full": ctx.oracle_full,
        }

        # Build compact per-part comparison row across strategies
        row: dict[str, Any] = {
            "strategy": spec,
            "EUR/d": round(ctx.bot.mean_daily_pnl),
            "cap%": round(100.0 * ctx.bot.mean_daily_pnl / max(1e-9, ctx.oracle_full.mean_daily_pnl), 1),
            "sharpe": round(ctx.bot.sharpe_annual, 2),
        }
        if "fundamentals" in part_map:
            ft = part_map["fundamentals"].tables["fundamentals"].set_index("component")
            row["wind%"] = ft.at["wind", "dom_capture%"]
            row["solar%"] = ft.at["solar", "dom_capture%"]
            row["load%"] = ft.at["load", "dom_capture%"]
            row["s_corr"] = part_map["fundamentals"].summary.get("s_hat_corr")
        if "volatility" in part_map:
            row["Q1_EUR"] = round(part_map["volatility"].summary["q1_calm_bot_pnl"])
            row["Q4%"] = part_map["volatility"].summary["q4_extreme_capture_pct"]
        if "time_calendar" in part_map:
            row["wkd%"] = part_map["time_calendar"].summary["weekday_capture_pct"]
            row["wke%"] = part_map["time_calendar"].summary["weekend_capture_pct"]
            row["minHr%"] = part_map["time_calendar"].summary["worst_hour_capture_pct"]
        if "execution_mm" in part_map:
            row["fill%"] = part_map["execution_mm"].summary["fill_rate_hrs_pct"]
            row["hit%"] = part_map["execution_mm"].summary["hit_rate_pct"]
            row["net/MWh"] = part_map["execution_mm"].summary["net_eur_mwh"]
        if "crowd" in part_map:
            row["herd_EUR/d"] = round(part_map["crowd"].summary["heavy_herd_bot_daily"])
        comparison_rows.append(row)

    return {
        "parts_requested": list(selected),
        "comparison": pd.DataFrame(comparison_rows),
        "strategies": strategy_results,
        "live": live_part,
    }


def format_parts_report(result: dict[str, Any], *, compact: bool = False) -> str:
    """Format the multi-strategy per-parts report + ranked Bottleneck Scorecard."""
    lines: list[str] = []
    comp: pd.DataFrame = result["comparison"]
    if len(comp) > 1:
        lines.append("=" * 104)
        lines.append("STRATEGY COMPARISON SCORECARD (Per-Parts Oracle Capture)")
        lines.append("=" * 104)
        lines.append(comp.to_string(index=False))
        lines.append("")

    for spec, entry in result["strategies"].items():
        meta = entry["meta"]
        lines.append("=" * 104)
        lines.append(
            f"ORACLE PER-PARTS EVALUATION | {spec} | {meta['n_days']}d ({meta['start']}..{meta['end']}) "
            f"| {meta['limit_mw']:g} MW, {meta['max_orders']} ord/side"
        )
        lines.append("=" * 104)

        # Ranked bottleneck / lack scorecard FIRST so you see immediately where the model lacks
        findings: list[BottleneckFinding] = entry["findings"]
        lines.append("\n>>> RANKED MODEL LACKS (Where Our Bot Leaves Money vs Oracle)")
        if findings:
            f_rows = [
                {
                    "#": f.rank,
                    "sev": f.severity,
                    "part": f.part,
                    "lack": f.label,
                    "EUR/d": f"{f.impact_eur_day:+,.0f}" if f.impact_eur_day is not None else "n/a",
                    "evidence": f.metric,
                }
                for f in findings
            ]
            lines.append(pd.DataFrame(f_rows).to_string(index=False))
        else:
            lines.append("  No major bottlenecks flagged.")

        if compact:
            lines.append("")
            continue

        # Detailed per-part sections
        for part_name, part in entry["parts"].items():
            lines.append(f"\n--- {part.title} ---")
            # Compact key-value summary line
            kv = [f"{k}={v}" for k, v in part.summary.items() if v is not None and not isinstance(v, (dict, list))]
            if kv:
                lines.append("  " + " | ".join(kv[:8]))
                if len(kv) > 8:
                    lines.append("  " + " | ".join(kv[8:16]))
            for tbl_name, df in part.tables.items():
                if df is not None and len(df):
                    lines.append(f"\n  [{tbl_name}]")
                    lines.append("  " + df.to_string(index=False).replace("\n", "\n  "))
        lines.append("")

    return "\n".join(lines)


def serialize_parts_result(result: dict[str, Any]) -> dict[str, Any]:
    """Convert a `run_parts_eval` output into clean JSON for saving in `runs/`."""
    out: dict[str, Any] = {
        "parts_requested": result["parts_requested"],
        "comparison": result["comparison"].to_dict(orient="records"),
        "strategies": {},
    }
    for spec, entry in result["strategies"].items():
        out["strategies"][spec] = {
            "meta": entry["meta"],
            "findings": [f.__dict__ for f in entry["findings"]],
            "parts": {
                pname: {
                    "title": part.title,
                    "summary": part.summary,
                    "tables": {tname: df.to_dict(orient="records") for tname, df in part.tables.items()},
                }
                for pname, part in entry["parts"].items()
            },
        }
    return out
