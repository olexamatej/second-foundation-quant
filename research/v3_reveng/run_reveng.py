#!/usr/bin/env python3
"""Reverse-engineer top teams (fritezovane opice, Els, Gaians, 2Good2BeTrue) vs bahnaci.cz
using local live.sqlite3 (read-only), live DA curves, and live /screen/data.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("/home/padak/second-foundation-quant")
DB = ROOT / "data/market_index/live.sqlite3"
CURVES_DIR = ROOT / "data/orders_decode/curves"
SCREEN_JSON = Path("/tmp/screen_data.json")

DA_WEIGHTS = {
    "solar": np.array([0.366, 0.069, 0.377, 0.188]),
    "wind": np.array([0.664, 0.212, 0.054, 0.070]),
    "load": np.array([0.25, 0.25, 0.25, 0.25]),
}
SPREAD_PER_MW = {"solar": -0.0195, "wind": -0.0191, "load": 0.0211, "thermal": -0.0100}
PROVIDERS = ("forecaster_1", "forecaster_2", "forecaster_3", "forecaster_4")


def load_live_hourly() -> pd.DataFrame:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    rows = con.execute(
        """
        SELECT r.delivery_day, r.payload_json
        FROM releases r
        INNER JOIN (
            SELECT delivery_day, MAX(id) AS max_id
            FROM releases WHERE complete=1 AND voided_by IS NULL
            GROUP BY delivery_day
        ) m ON r.id = m.max_id
        ORDER BY r.delivery_day
        """
    ).fetchall()
    con.close()

    recs = []
    for day, pj in rows:
        p = json.loads(pj)
        mkt = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("market") or [])}
        out = {pd.Timestamp(r.get("delivery_utc") or r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("outlook") or [])}
        fun = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("realised_fundamentals") or [])}
        own = {pd.Timestamp(r["delivery_start"]).tz_convert("UTC"): r for r in (p.get("own_results") or [])}
        for t in sorted(mkt):
            m, o, f, w = mkt[t], out.get(t, {}), fun.get(t, {}), own.get(t, {})
            rec = {
                "delivery_utc": t, "day": day, "hour": t.hour, "dow": t.day_of_week,
                "da": m.get("day_ahead_price_eur_mwh"),
                "rt": m.get("settlement_price_eur_mwh"),
                "spread": m.get("spread_eur_mwh"),
                "da_vol": m.get("day_ahead_volume_mw"),
                "solar_mw": f.get("solar_mw"), "wind_mw": f.get("wind_mw"),
                "demand_mw": f.get("demand_mw"), "thermal_mw": f.get("thermal_available_mw"),
                "thermal_ann": o.get("thermal_announced_mw"),
                "solar_inst": o.get("solar_installed_mw"), "wind_inst": o.get("wind_installed_mw"),
                "own_mw": w.get("net_energy_mwh"), "own_pnl": w.get("pnl_eur"),
            }
            for tech in ("solar", "wind", "load"):
                vals = [o.get(f"{tech}_{pr}") for pr in PROVIDERS]
                for i, pr in enumerate(PROVIDERS):
                    rec[f"{tech}_f{i+1}"] = vals[i]
                if all(v is not None for v in vals):
                    rec[f"{tech}_da"] = float(np.dot(DA_WEIGHTS[tech], vals))
                else:
                    rec[f"{tech}_da"] = np.nan
            recs.append(rec)
    df = pd.DataFrame(recs).sort_values("delivery_utc", ignore_index=True)
    df["e_solar"] = df["solar_mw"] - df["solar_da"]
    df["e_wind"] = df["wind_mw"] - df["wind_da"]
    df["e_load"] = df["demand_mw"] - df["load_da"]
    df["e_thermal"] = df["thermal_mw"] - df["thermal_ann"]
    df["fund_spread"] = (
        SPREAD_PER_MW["solar"] * df["e_solar"]
        + SPREAD_PER_MW["wind"] * df["e_wind"]
        + SPREAD_PER_MW["load"] * df["e_load"]
        + SPREAD_PER_MW["thermal"] * df["e_thermal"]
    )
    df["resid"] = df["spread"] - df["fund_spread"]
    return df


def analyze_da_weights_and_curves(df: pd.DataFrame) -> None:
    print("\n================ 1. LIVE DA_WEIGHTS & CURVE STRUCTURE EVOLUTION ================")
    # Sample curves across eras: 2025-08..10, 2025-11..2026-01, 2026-02..04, 2026-05..08
    df_idx = df.set_index("delivery_utc")
    eras = [
        ("2025-08..10", "2025-08-01", "2025-10-31"),
        ("2025-11..01", "2025-11-01", "2026-01-31"),
        ("2026-02..04", "2026-02-01", "2026-04-30"),
        ("2026-05..08", "2026-05-01", "2026-08-05"),
    ]
    curve_files = sorted(CURVES_DIR.glob("curves_*.json"))
    print(f"Found {len(curve_files)} curve files ({curve_files[0].name} .. {curve_files[-1].name})")

    for label, d0, d1 in eras:
        X_ren, y_ren, X_ld, y_ld = [], [], [], []
        near_sup_mw, near_dem_mw, near_sup_ord, near_dem_ord = [], [], [], []
        twoside_hours = 0
        total_h = 0
        floor_sup, cap_dem, da_shift180 = [], [], []
        for cf in curve_files:
            day = cf.stem.replace("curves_", "")
            if not (d0 <= day <= d1):
                continue
            raw = json.loads(cf.read_text())
            for pr in raw.get("products") or []:
                t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
                if t not in df_idx.index:
                    continue
                row = df_idx.loc[t]
                px = np.asarray(pr["price_eur_mwh"], dtype=float)
                sup = np.asarray(pr["cumulative_supply_mw"], dtype=float)
                dem = np.asarray(pr["cumulative_demand_mw"], dtype=float)
                if len(px) == 0:
                    continue
                total_h += 1
                # Renewable supply at <= 0 EUR (excluding floor team orders at <= -490)
                d_sup = np.diff(np.insert(sup, 0, 0.0))
                d_dem = -np.diff(np.append(dem, 0.0))
                sup_ren = float(d_sup[(px > -490) & (px <= 0.01)].sum())
                dem_inflex = float(d_dem[px >= 1199.0].sum())
                vals = [row[f"solar_f{i}"] for i in range(1, 5)] + [row[f"wind_f{i}"] for i in range(1, 5)]
                lvals = [row[f"load_f{i}"] for i in range(1, 5)]
                if all(np.isfinite(vals)):
                    X_ren.append(vals); y_ren.append(sup_ren)
                if all(np.isfinite(lvals)):
                    X_ld.append(lvals); y_ld.append(dem_inflex)

                # Team order book near clearing (+-50 EUR, steps <= 60.1 MW)
                net_sd = sup - dem
                idx0 = min(len(px) - 1, int(np.searchsorted(net_sd, 0.0)))
                cp = float(px[idx0 - 1]) if (idx0 > 0 and sup[idx0 - 1] >= dem[idx0]) else float(px[idx0])
                idx_b = min(len(px) - 1, int(np.searchsorted(net_sd, 180.0)))
                idx_s = max(0, int(np.searchsorted(net_sd, -180.0)))
                da_shift180.append(0.5 * ((px[idx_b] - cp) + (cp - px[idx_s])))

                near = np.abs(px - cp) <= 50.0
                sn = d_sup[near & (d_sup > 0.1) & (d_sup <= 60.1)]
                dn = d_dem[near & (d_dem > 0.1) & (d_dem <= 60.1)]
                near_sup_mw.append(sn.sum()); near_dem_mw.append(dn.sum())
                near_sup_ord.append(len(sn)); near_dem_ord.append(len(dn))
                if sn.sum() >= 60 and dn.sum() >= 60:
                    twoside_hours += 1
                floor_sup.append(d_sup[px <= -490].sum())
                cap_dem.append(d_dem[px >= 1190].sum())

        if not X_ren:
            continue
        Xr, yr = np.asarray(X_ren), np.asarray(y_ren)
        # OLS of sup_ren on [1, s1..s4, w1..w4]
        Xr1 = np.column_stack([np.ones(len(Xr)), Xr])
        b_ren, *_ = np.linalg.lstsq(Xr1, yr, rcond=None)
        rmse_ren = np.sqrt(np.mean((yr - Xr1 @ b_ren) ** 2))
        Xl, yl = np.asarray(X_ld), np.asarray(y_ld)
        Xl1 = np.column_stack([np.ones(len(Xl)), Xl])
        b_ld, *_ = np.linalg.lstsq(Xl1, yl, rcond=None)
        rmse_ld = np.sqrt(np.mean((yl - Xl1 @ b_ld) ** 2))
        print(f"\n--- Era {label} ({total_h} h) ---")
        print(f"  DA_WEIGHTS Solar: [{b_ren[1]:.3f}, {b_ren[2]:.3f}, {b_ren[3]:.3f}, {b_ren[4]:.3f}] (sum={b_ren[1:5].sum():.3f})")
        print(f"  DA_WEIGHTS Wind : [{b_ren[5]:.3f}, {b_ren[6]:.3f}, {b_ren[7]:.3f}, {b_ren[8]:.3f}] (sum={b_ren[5:9].sum():.3f}) | c0={b_ren[0]:+.0f} MW, RMSE={rmse_ren:.0f} MW")
        print(f"  DA_WEIGHTS Load : [{b_ld[1]:.3f}, {b_ld[2]:.3f}, {b_ld[3]:.3f}, {b_ld[4]:.3f}] (sum={b_ld[1:5].sum():.3f}) | c0={b_ld[0]:+.0f} MW, RMSE={rmse_ld:.0f} MW")
        print(f"  Team orders +-50EUR: sup={np.mean(near_sup_mw):.0f}MW ({np.mean(near_sup_ord):.1f} ord) | dem={np.mean(near_dem_mw):.0f}MW ({np.mean(near_dem_ord):.1f} ord) | both>=60MW: {100*twoside_hours/total_h:.1f}%")
        print(f"  Extreme orders: floor_sup={np.mean(floor_sup):.0f}MW | avg |ΔDA(180MW)|={np.mean(da_shift180):.2f} EUR/MWh")


def analyze_leaders_vs_us(df: pd.DataFrame) -> None:
    print("\n================ 2. LEADERS VS US (TOP DIVERGENCE DAYS & SIGNALS) ================")
    scr = json.loads(SCREEN_JSON.read_text())["pnl"]
    tmap = {t["team_id"]: t["team_name"] for t in scr["teams"]}
    id_by_name = {v: k for k, v in tmap.items()}
    us = id_by_name["bahnaci.cz"]
    fritez = id_by_name["fritezovane opice"]
    els = id_by_name["Els Quantre Fantàstics"]
    gaians = id_by_name["Gaians"]
    good2 = id_by_name["2Good2BeTrue"]

    # Daily market aggregates from live.sqlite3
    df60 = df[df["day"] >= "2025-07-31"].copy()
    d_agg = df60.groupby("day").agg(
        spread_mean=("spread", "mean"),
        spread_sum=("spread", "sum"),
        fund_mean=("fund_spread", "mean"),
        resid_mean=("resid", "mean"),
        wind_e=("e_wind", "mean"),
        solar_e=("e_solar", "mean"),
        load_e=("e_load", "mean"),
        therm_e=("e_thermal", "mean"),
        da_mean=("da", "mean"),
        own_pnl=("own_pnl", "sum"),
        own_mw_mean=("own_mw", "mean"),
        own_abs_mw=("own_mw", lambda s: s.abs().mean()),
        n_own=("own_pnl", lambda s: s.notna().sum()),
        # Provider deviations (F2 - DA, F1 - DA, etc.)
        w_f2_da=("wind_f2", lambda s: s.mean()),
        w_da=("wind_da", "mean"),
        s_f2_da=("solar_f2", lambda s: s.mean()),
        s_da=("solar_da", "mean"),
        l_f2_da=("load_f2", lambda s: s.mean()),
        l_da=("load_da", "mean"),
        night_sp=("spread", lambda s: s.iloc[:6].mean() if len(s) >= 6 else np.nan),
        day_sp=("spread", lambda s: s.iloc[6:].mean() if len(s) >= 6 else np.nan),
    ).reset_index()

    # Add D-1 00-11 UTC physical errors (gate-legal!)
    morn = df[df["hour"] < 12].groupby("day").agg(
        morn_ew=("e_wind", "mean"),
        morn_es=("e_solar", "mean"),
        morn_el=("e_load", "mean"),
        morn_sp=("spread", "mean"),
        morn_fund=("fund_spread", "mean"),
        morn_res=("resid", "mean"),
    ).reset_index()
    morn["next_day"] = (pd.to_datetime(morn["day"]) + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    d_agg = d_agg.merge(morn.drop(columns=["day"]), left_on="day", right_on="next_day", how="left")

    # Join team PnLs from screen_data
    trows = []
    for r in scr["rounds"]:
        c = r.get("cash") or {}
        if r["delivery_day"] >= "2025-07-31":
            trows.append({
                "day": r["delivery_day"],
                "us": c.get(us, np.nan),
                "fritez": c.get(fritez, np.nan),
                "els": c.get(els, np.nan),
                "gaians": c.get(gaians, np.nan),
                "good2": c.get(good2, np.nan),
            })
    tdf = pd.DataFrame(trows)
    m = d_agg.merge(tdf, on="day", how="inner")
    m["diff_fritez"] = m["fritez"] - m["us"]
    m["diff_els"] = m["els"] - m["us"]

    print(f"Joined 60 MW days: {len(m)} ({m['day'].min()}..{m['day'].max()})")
    print(f"Totals (k EUR): us={m['us'].sum()/1e3:.0f}, fritez={m['fritez'].sum()/1e3:.0f}, els={m['els'].sum()/1e3:.0f}, gaians={m['gaians'].sum()/1e3:.0f}, 2Good={m['good2'].sum()/1e3:.0f}")

    # Top 15 days where fritezovane opice beat us most
    print("\n--- Top 15 days where fritezovane opice crushed us ---")
    top15 = m.sort_values("diff_fritez", ascending=False).head(15)
    print(f"{'Day':10s} {'Diff':>7s} {'Fritez':>7s} {'Els':>7s} {'Us':>7s} | {'Spr':>6s} {'Fund':>6s} {'Res':>6s} | {'eW':>6s} {'eS':>6s} {'eL':>5s} | {'OwnMW':>6s} {'N_own':>5s}")
    for _, r in top15.iterrows():
        print(f"{r['day']:10s} {r['diff_fritez']/1e3:+6.1f}k {r['fritez']/1e3:+6.1f}k {r['els']/1e3:+6.1f}k {r['us']/1e3:+6.1f}k | "
              f"{r['spread_mean']:+6.1f} {r['fund_mean']:+6.1f} {r['resid_mean']:+6.1f} | "
              f"{r['wind_e']:+6.0f} {r['solar_e']:+6.0f} {r['load_e']:+5.0f} | {r['own_mw_mean']:+6.1f} {int(r['n_own']):5d}")

    # Check NIGHT_OFF impact on 2026-05..08 (days where n_own == 18 vs 24)
    print("\n--- NIGHT_OFF_UTC days (n_own==18) vs Full days (n_own==24) in 2026-04..08 ---")
    m26 = m[m["day"] >= "2026-04-01"]
    for label, sub in [("n_own==18 (night OFF)", m26[m26["n_own"] == 18]), ("n_own==24 (night ON)", m26[m26["n_own"] == 24])]:
        if len(sub) == 0:
            continue
        print(f"  {label:24s}: n={len(sub):3d}d | us={sub['us'].mean():+7,.0f}/d | fritez={sub['fritez'].mean():+7,.0f}/d | els={sub['els'].mean():+7,.0f}/d | night_sp={sub['night_sp'].mean():+5.1f} | diff(fritez-us)={sub['diff_fritez'].mean():+7,.0f}/d | diff(els-us)={sub['diff_els'].mean():+7,.0f}/d")

    # Correlation of gate-legal signals with: (a) next-day physical error, (b) next-day spread, (c) diff_fritez
    print("\n================ 3. GATE-LEGAL SIGNAL DISCOVERY (2025 vs 2026) ================")
    for label, sub in [("2025 60MW (07-31..12-31)", m[m["day"] < "2026-01-01"]), ("2026 60MW (01-01..08-05)", m[m["day"] >= "2026-01-01"])]:
        print(f"\n--- {label} (n={len(sub)} d) ---")
        pairs = [
            ("D-1 morn e_wind -> D e_wind", "morn_ew", "wind_e"),
            ("D-1 morn e_solar -> D e_solar", "morn_es", "solar_e"),
            ("D-1 morn e_load -> D e_load", "morn_el", "load_e"),
            ("D-1 morn fund_spread -> D fund_spread", "morn_fund", "fund_mean"),
            ("D-1 morn fund_spread -> D spread", "morn_fund", "spread_mean"),
            ("D-1 morn spread -> D spread", "morn_sp", "spread_mean"),
            ("D-1 morn resid -> D resid (crowd persist!)", "morn_res", "resid_mean"),
            ("D-1 morn resid -> D spread", "morn_res", "spread_mean"),
            ("D-1 morn e_wind -> D spread", "morn_ew", "spread_mean"),
        ]
        for name, xk, yk in pairs:
            ok = sub[[xk, yk]].dropna()
            if len(ok) > 10:
                c = np.corrcoef(ok[xk], ok[yk])[0, 1]
                tstat = c * np.sqrt((len(ok) - 2) / max(1e-9, 1 - c * c))
                print(f"  {name:44s}: corr={c:+.3f} (t={tstat:+.2f}, n={len(ok)})")

    # Also check hourly-level D-1 morning persistence & F2-DA signal on 2025 vs 2026
    print("\n--- Hourly-level correlation with physical error & spread (2025-08..12 vs 2026-01..08) ---")
    for label, sub in [("2025-08..12", df[(df["day"] >= "2025-08-01") & (df["day"] <= "2025-12-31")]),
                       ("2026-01..08", df[df["day"] >= "2026-01-01"])]:
        print(f"  [{label}, n={len(sub)}h]:")
        for tech, ek in [("wind", "e_wind"), ("solar", "e_solar"), ("load", "e_load")]:
            for i in range(1, 5):
                x = sub[f"{tech}_f{i}"] - sub[f"{tech}_da"]
                y_e = sub[ek]
                y_s = sub["spread"]
                ok = x.notna() & y_e.notna() & y_s.notna()
                ce = np.corrcoef(x[ok], y_e[ok])[0, 1]
                cs = np.corrcoef(x[ok], y_s[ok])[0, 1]
                print(f"    {tech:5s} (F{i}-DA): corr(phys_err)={ce:+.3f} | corr(spread)={cs:+.3f}")


if __name__ == "__main__":
    df = load_live_hourly()
    print(f"Loaded live_hourly: {len(df)} rows ({df['day'].min()}..{df['day'].max()})")
    analyze_da_weights_and_curves(df)
    analyze_leaders_vs_us(df)
