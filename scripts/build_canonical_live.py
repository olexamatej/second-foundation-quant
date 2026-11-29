#!/usr/bin/env python3
"""Build one canonical read-only live dataset from local disk sources + optional live screen data.

Inputs (strictly read-only):
  - data/market_index/live.sqlite3   (opened with ?mode=ro so live indexer is never locked)
  - data/orders_decode/curves/       (curves_YYYY-MM-DD.json, local DA curves with all teams)
  - https://hackathon.ana.secfo.dev/screen/data  (optional, --fetch-teams, or --screen-json PATH)

Outputs (default: data/canonical/):
  - live_hourly.parquet : one row per settled live hour with market prices, spreads,
      realised fundamentals, all 12 provider outlooks, frozen DA_WEIGHTS blend & implied
      fundamental spread/residual, own_results, cap_mw, and curve-derived slope / order stats.
  - team_daily.parquet  : one row per (day, team_id) published daily PnL for all teams.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DA_WEIGHTS = {
    "solar": (0.366, 0.069, 0.377, 0.188),
    "wind": (0.664, 0.212, 0.054, 0.070),
    "load": (0.25, 0.25, 0.25, 0.25),
}
SPREAD_PER_MW = {"solar": -0.0195, "wind": -0.0191, "load": 0.0211, "thermal": -0.0100}
PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")


def _ts(val: str | None) -> pd.Timestamp:
    return pd.Timestamp(val).tz_convert("UTC")


def _curve_metrics(curve_path: Path, cap_mw: float) -> dict[pd.Timestamp, dict[str, Any]]:
    if not curve_path.exists():
        return {}
    try:
        raw = json.loads(curve_path.read_text())
    except Exception:
        return {}
    out: dict[pd.Timestamp, dict[str, Any]] = {}
    max_step = max(cap_mw, 60.0) + 0.1
    for pr in raw.get("products") or []:
        t = _ts(pr.get("delivery_start") or pr.get("delivery_utc"))
        px = np.asarray(pr.get("price_eur_mwh") or [], dtype=float)
        sup = np.asarray(pr.get("cumulative_supply_mw") or [], dtype=float)
        dem = np.asarray(pr.get("cumulative_demand_mw") or [], dtype=float)
        if len(px) == 0:
            continue
        net_sd = sup - dem
        idx0 = int(np.searchsorted(net_sd, 0.0))
        idx0 = min(idx0, len(px) - 1)
        cp = float(px[idx0])
        if idx0 > 0 and sup[idx0 - 1] >= dem[idx0]:
            cp = float(px[idx0 - 1])
        idx_b180 = min(len(px) - 1, int(np.searchsorted(net_sd, 180.0)))
        idx_s180 = max(0, int(np.searchsorted(net_sd, -180.0)))
        d_sup = np.diff(np.insert(sup, 0, 0.0))
        d_dem = -np.diff(np.append(dem, 0.0))
        near = np.abs(px - cp) <= 50.0
        s_near = d_sup[near & (d_sup > 0.1) & (d_sup <= max_step)]
        d_near = d_dem[near & (d_dem > 0.1) & (d_dem <= max_step)]
        out[t] = {
            "curve_has_file": True,
            "curve_clear_px": cp,
            "da_shift_buy180": float(px[idx_b180] - cp),
            "da_shift_sell180": float(px[idx_s180] - cp),
            "floor_supply_mw": float(d_sup[px <= -490.0].sum()),
            "cap_demand_mw": float(d_dem[px >= 1190.0].sum()),
            "near50_team_sup_mw": float(s_near.sum()),
            "near50_team_dem_mw": float(d_near.sum()),
            "near50_team_sup_ord": int(len(s_near)),
            "near50_team_dem_ord": int(len(d_near)),
        }
    return out


def build_hourly(db_path: Path, curves_dir: Path) -> pd.DataFrame:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        # Cap per delivery day from latest brief
        caps: dict[str, float] = {}
        n_orders: dict[str, int] = {}
        for day, pjson in con.execute("SELECT delivery_day, payload_json FROM briefs ORDER BY id ASC"):
            b = json.loads(pjson)
            lim = b.get("order_constraints") or {}
            if lim.get("max_buy_mw_per_product") is not None:
                caps[day] = float(lim["max_buy_mw_per_product"])
            if lim.get("max_orders_per_side_per_product") is not None:
                n_orders[day] = int(lim["max_orders_per_side_per_product"])

        # Latest complete, non-voided release per delivery_day
        rel_rows = con.execute(
            """
            SELECT r.delivery_day, r.payload_json
            FROM releases r
            INNER JOIN (
                SELECT delivery_day, MAX(id) AS max_id
                FROM releases
                WHERE complete = 1 AND voided_by IS NULL
                GROUP BY delivery_day
            ) latest ON r.id = latest.max_id
            ORDER BY r.delivery_day ASC
            """
        ).fetchall()
    finally:
        con.close()

    records: list[dict[str, Any]] = []
    for day, pjson in rel_rows:
        p = json.loads(pjson)
        cap_mw = caps.get(day, 60.0 if day >= "2025-07-31" else 20.0)
        mkt = {_ts(r["delivery_start"]): r for r in (p.get("market") or [])}
        out = {_ts(r.get("delivery_utc") or r["delivery_start"]): r for r in (p.get("outlook") or [])}
        fun = {_ts(r["delivery_start"]): r for r in (p.get("realised_fundamentals") or [])}
        own = {_ts(r["delivery_start"]): r for r in (p.get("own_results") or [])}
        crv = _curve_metrics(curves_dir / f"curves_{day}.json", cap_mw)

        for t in sorted(mkt.keys()):
            m = mkt[t]
            o = out.get(t, {})
            f = fun.get(t, {})
            w = own.get(t, {})
            c = crv.get(t, {"curve_has_file": False})

            rec: dict[str, Any] = {
                "delivery_utc": t,
                "day": day,
                "hour": t.hour,
                "dow": t.day_of_week,
                "cap_mw": cap_mw,
                "max_orders_per_side": n_orders.get(day, 10 if cap_mw >= 60 else 1),
                "day_ahead_price_eur_mwh": m.get("day_ahead_price_eur_mwh"),
                "realised_price_eur_mwh": m.get("settlement_price_eur_mwh"),
                "spread_eur_mwh": m.get("spread_eur_mwh"),
                "day_ahead_volume_mw": m.get("day_ahead_volume_mw"),
                "solar_mw": f.get("solar_mw"),
                "wind_mw": f.get("wind_mw"),
                "demand_mw": f.get("demand_mw"),
                "thermal_available_mw": f.get("thermal_available_mw"),
                "solar_installed_mw": o.get("solar_installed_mw"),
                "wind_installed_mw": o.get("wind_installed_mw"),
                "thermal_announced_mw": o.get("thermal_announced_mw"),
                "own_net_mwh": w.get("net_energy_mwh"),
                "own_pnl_eur": w.get("pnl_eur"),
            }
            for tech in ("solar", "wind", "load"):
                for prov in PROVIDERS:
                    rec[f"{tech}_{prov}"] = o.get(f"{tech}_{prov}")
                vals = [rec[f"{tech}_{prov}"] for prov in PROVIDERS]
                if all(v is not None for v in vals):
                    rec[f"{tech}_da_frozen"] = float(sum(wi * vi for wi, vi in zip(DA_WEIGHTS[tech], vals)))
                else:
                    rec[f"{tech}_da_frozen"] = np.nan

            # Implied fundamental spread (under frozen DA_WEIGHTS) and residual
            if all(
                rec.get(k) is not None and pd.notna(rec.get(k))
                for k in (
                    "solar_mw", "wind_mw", "demand_mw", "thermal_available_mw",
                    "solar_da_frozen", "wind_da_frozen", "load_da_frozen", "thermal_announced_mw",
                )
            ):
                rec["e_solar_mw"] = rec["solar_mw"] - rec["solar_da_frozen"]
                rec["e_wind_mw"] = rec["wind_mw"] - rec["wind_da_frozen"]
                rec["e_load_mw"] = rec["demand_mw"] - rec["load_da_frozen"]
                rec["e_thermal_mw"] = rec["thermal_available_mw"] - rec["thermal_announced_mw"]
                imp = (
                    SPREAD_PER_MW["solar"] * rec["e_solar_mw"]
                    + SPREAD_PER_MW["wind"] * rec["e_wind_mw"]
                    + SPREAD_PER_MW["load"] * rec["e_load_mw"]
                    + SPREAD_PER_MW["thermal"] * rec["e_thermal_mw"]
                )
                rec["implied_fund_eur"] = float(imp)
                rec["resid_spread_eur"] = (
                    float(rec["spread_eur_mwh"] - imp) if rec["spread_eur_mwh"] is not None else np.nan
                )
            rec.update(c)
            records.append(rec)

    df = pd.DataFrame(records).sort_values("delivery_utc", ignore_index=True)
    return df


def build_team_daily(screen_json: Path | None, fetch_teams: bool) -> pd.DataFrame | None:
    data: dict[str, Any] | None = None
    if screen_json and screen_json.exists():
        data = json.loads(screen_json.read_text())
    elif fetch_teams:
        raw = subprocess.check_output(
            ["curl", "-fsS", "https://hackathon.ana.secfo.dev/screen/data"],
            timeout=15,
        )
        data = json.loads(raw)
    if not data or "pnl" not in data:
        return None
    pnl = data["pnl"]
    tmap = {t["team_id"]: t["team_name"] for t in pnl.get("teams") or []}
    rows = []
    for rnd in pnl.get("rounds") or []:
        day = rnd.get("delivery_day")
        num = rnd.get("number")
        for tid, val in (rnd.get("cash") or {}).items():
            rows.append({
                "round_number": num,
                "day": day,
                "team_id": tid,
                "team_name": tmap.get(tid, tid),
                "pnl_eur": float(val) if val is not None else np.nan,
            })
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description="Build canonical live parquet tables from local data.")
    ap.add_argument("--db", type=Path, default=ROOT / "data/market_index/live.sqlite3")
    ap.add_argument("--curves-dir", type=Path, default=ROOT / "data/orders_decode/curves")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "data/canonical")
    ap.add_argument("--screen-json", type=Path, default=None, help="Optional cached /screen/data JSON")
    ap.add_argument("--fetch-teams", action="store_true", help="Fetch live /screen/data for team_daily.parquet")
    args = ap.parse_args()

    if not args.db.exists():
        print(f"error: live index not found at {args.db}", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    hourly = build_hourly(args.db, args.curves_dir)
    hourly_out = args.out_dir / "live_hourly.parquet"
    hourly.to_parquet(hourly_out, index=False)
    n_curves = int(hourly["curve_has_file"].sum()) if "curve_has_file" in hourly else 0
    print(
        f"wrote {hourly_out}: {len(hourly)} hours ({hourly['day'].nunique()} days, "
        f"{hourly['day'].min()}..{hourly['day'].max()}), curves={n_curves} h"
    )

    teams = build_team_daily(args.screen_json, args.fetch_teams)
    if teams is not None:
        teams_out = args.out_dir / "team_daily.parquet"
        teams.to_parquet(teams_out, index=False)
        print(
            f"wrote {teams_out}: {len(teams)} rows ({teams['day'].nunique()} days, "
            f"{teams['team_id'].nunique()} teams)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
