"""Analysis script for spring calibration & solar seasonality checks (items 1-6).

Reads wf_v2rb_feeds.parquet and wf_v2rb_nofeeds.parquet, runs monthly/seasonal refits of the solar
coefficients (structural SPREAD_PER_MW, solar imbalance ridge, final spread ridge), checks DA_WEIGHTS
stability, checks over-confidence / scaling with solar deviation size, and writes full text/CSV reports.

Usage:
  nice -n 19 .venv/bin/python research/spring_check/analyze_spring.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1  # noqa: E402
from bot import _v2_core as core  # noqa: E402
from bot import strategy_v2 as v2  # noqa: E402

OUT = Path(__file__).parent


def season_met(m: int) -> str:
    if m in (12, 1, 2):
        return "Winter(DJF)"
    if m in (3, 4, 5):
        return "Spring(MAM)"
    if m in (6, 7, 8):
        return "Summer(JJA)"
    return "Autumn(SON)"


def season_spring4(m: int) -> str:
    if m in (3, 4, 5, 6):
        return "Spring(Mar-Jun)"
    if m in (7, 8):
        return "LateSum(Jul-Aug)"
    if m in (9, 10, 11):
        return "Autumn(Sep-Nov)"
    return "Winter(Dec-Feb)"


def metrics(g: pd.DataFrame, col: str = "s_hat") -> dict:
    sub = g.dropna(subset=[col, "spread"])
    s = sub["spread"].to_numpy(float)
    sh = sub[col].to_numpy(float)
    n = len(sub)
    if n < 2:
        return {"n": n, "pnl": g["pnl"].sum(), "corr": np.nan, "sign_acc": np.nan,
                "mae": np.nan, "rmse": np.nan, "mean_shat": np.nan, "mean_s": np.nan, "slope": np.nan}
    corr = float(np.corrcoef(sh, s)[0, 1]) if np.std(sh) > 0 and np.std(s) > 0 else np.nan
    nz = (s != 0) & (sh != 0)
    sign_acc = float(np.mean(np.sign(sh[nz]) == np.sign(s[nz]))) if nz.any() else np.nan
    mae = float(np.mean(np.abs(sh - s)))
    rmse = float(np.sqrt(np.mean((sh - s) ** 2)))
    var_sh = float(np.var(sh))
    slope = float(np.cov(sh, s, ddof=0)[0, 1] / var_sh) if var_sh > 1e-12 else np.nan
    return {
        "n": n,
        "pnl": float(g["pnl"].sum()),
        "pnl_per_day": float(g["pnl"].sum() / max(1, g["day"].nunique())),
        "fill_pct": float(g["filled"].mean() * 100.0),
        "corr": corr,
        "sign_acc": sign_acc,
        "mae": mae,
        "rmse": rmse,
        "mean_shat": float(np.mean(sh)),
        "mean_abs_shat": float(np.mean(np.abs(sh))),
        "mean_s": float(np.mean(s)),
        "mean_abs_s": float(np.mean(np.abs(s))),
        "bias_s_minus_shat": float(np.mean(s - sh)),
        "slope_s_on_shat": slope,
    }


def section_1_and_4(df_f: pd.DataFrame, df_nf: pd.DataFrame) -> None:
    print("=" * 110)
    print("ITEM 1 & ITEM 4: PER-CALENDAR-MONTH WALK-FORWARD LIVE v2rb @ 20 MW (2023-01 .. 2024-12)")
    print("=" * 110)
    rows = []
    for ym, gf in df_f.groupby("ym", sort=True):
        gnf = df_nf[df_nf["ym"] == ym]
        mf = metrics(gf, "s_hat")
        mnf = metrics(gnf, "s_hat")
        mf_v2 = metrics(gf, "s_v2")
        mnf_v2 = metrics(gnf, "s_v2")
        mf_v2r = metrics(gf, "s_v2r")
        mnf_v2r = metrics(gnf, "s_v2r")
        m_num = int(ym.split("-")[1])
        mark = "SPRING" if m_num in (3, 4, 5, 6) else ""
        rows.append({
            "ym": ym, "mark": mark, "n": mf["n"],
            "pnl_feeds": round(mf["pnl"]),
            "corr_f": round(mf["corr"], 3),
            "sign_f": round(mf["sign_acc"], 3),
            "mae_f": round(mf["mae"], 2),
            "slope_f": round(mf["slope_s_on_shat"], 2),
            "pnl_nofeeds": round(mnf["pnl"]),
            "corr_nf": round(mnf["corr"], 3),
            "sign_nf": round(mnf["sign_acc"], 3),
            "mae_nf": round(mnf["mae"], 2),
            "corr_v2_f": round(mf_v2["corr"], 3),
            "corr_v2_nf": round(mnf_v2["corr"], 3),
            "corr_v2r_f": round(mf_v2r["corr"], 3),
            "corr_v2r_nf": round(mnf_v2r["corr"], 3),
        })
    tbl = pd.DataFrame(rows)
    tbl.to_csv(OUT / "item1_monthly.csv", index=False)
    print(tbl.to_string(index=False))

    # Summary: Spring (Mar-Jun) vs Non-Spring (excluding 2023-01 warmup AND including all)
    for label, sub_f, sub_nf in [
        ("ALL 2023-01..2024-12", df_f, df_nf),
        ("POST-WARMUP 2023-02..2024-12", df_f[df_f["ym"] >= "2023-02"], df_nf[df_nf["ym"] >= "2023-02"]),
        ("2024 ONLY (full expanding fit)", df_f[df_f["year"] == 2024], df_nf[df_nf["year"] == 2024]),
    ]:
        print(f"\n--- Summary ({label}) ---")
        srows = []
        for grp_name, mask_fn in [
            ("Spring (Mar-Jun)", lambda d: d["month"].isin([3, 4, 5, 6])),
            ("Non-Spring (Jul-Feb)", lambda d: ~d["month"].isin([3, 4, 5, 6])),
            ("All months", lambda d: pd.Series(True, index=d.index)),
        ]:
            mf = metrics(sub_f[mask_fn(sub_f)], "s_hat")
            mnf = metrics(sub_nf[mask_fn(sub_nf)], "s_hat")
            srows.append({
                "group": grp_name, "n": mf["n"],
                "pnl_f": round(mf["pnl"]), "pnl/d_f": round(mf["pnl_per_day"], 1),
                "corr_f": round(mf["corr"], 3), "sign_f": round(mf["sign_acc"], 3),
                "mae_f": round(mf["mae"], 2), "slope_f": round(mf["slope_s_on_shat"], 2),
                "pnl_nf": round(mnf["pnl"]), "pnl/d_nf": round(mnf["pnl_per_day"], 1),
                "corr_nf": round(mnf["corr"], 3), "sign_nf": round(mnf["sign_acc"], 3),
                "mae_nf": round(mnf["mae"], 2), "slope_nf": round(mnf["slope_s_on_shat"], 2),
            })
        print(pd.DataFrame(srows).to_string(index=False))

    # Claim (b) specific check
    print("\n--- Claim (b) Check: Weakest correlation months (2023-02..2024-12) ---")
    t2 = tbl[tbl["ym"] >= "2023-02"]
    print("Bottom 5 corr (v2rb with feeds):")
    print(t2.nsmallest(5, "corr_f")[["ym", "mark", "corr_f", "corr_v2_f", "corr_v2r_f", "pnl_feeds"]].to_string(index=False))
    print("Bottom 5 corr (v2rb without feeds):")
    print(t2.nsmallest(5, "corr_nf")[["ym", "mark", "corr_nf", "corr_v2_nf", "corr_v2r_nf", "pnl_nofeeds"]].to_string(index=False))


def section_2(df_f: pd.DataFrame, df_nf: pd.DataFrame) -> None:
    print("\n" + "=" * 110)
    print("ITEM 2: BY UTC HOUR & SOLAR WINDOW (09-15 UTC vs REST) PER SEASON")
    print("=" * 110)
    # Use all hours (and also check post-warmup 2023-02+)
    rows_h = []
    for h in range(24):
        gf = df_f[df_f["hour"] == h]
        gnf = df_nf[df_nf["hour"] == h]
        mf = metrics(gf, "s_hat")
        mnf = metrics(gnf, "s_hat")
        gf_sp = gf[gf["month"].isin([3, 4, 5, 6])]
        gnf_sp = gnf[gnf["month"].isin([3, 4, 5, 6])]
        mf_sp = metrics(gf_sp, "s_hat")
        mnf_sp = metrics(gnf_sp, "s_hat")
        rows_h.append({
            "utc_h": h,
            "solar_win": "SOLAR" if 9 <= h <= 15 else "",
            "pnl_f_all": round(mf["pnl"]),
            "corr_f_all": round(mf["corr"], 3),
            "sign_f_all": round(mf["sign_acc"], 3),
            "mae_f_all": round(mf["mae"], 2),
            "pnl_f_spr": round(mf_sp["pnl"]),
            "corr_f_spr": round(mf_sp["corr"], 3),
            "sign_f_spr": round(mf_sp["sign_acc"], 3),
            "mae_f_spr": round(mf_sp["mae"], 2),
            "pnl_nf_spr": round(mnf_sp["pnl"]),
            "corr_nf_spr": round(mnf_sp["corr"], 3),
            "mean_solar_da_spr": round(gf_sp["solar_da"].mean()),
        })
    th = pd.DataFrame(rows_h)
    th.to_csv(OUT / "item2_by_hour.csv", index=False)
    print(th.to_string(index=False))

    # Solar window 09-15 UTC (inclusive: 7 hours 09,10,11,12,13,14,15) AND 09-14 (6 hours) vs rest, per season
    for tag, df in [("WITH FEEDS (extras=True)", df_f), ("WITHOUT FEEDS (extras=False)", df_nf)]:
        print(f"\n--- Season x Solar Window [{tag}] (all history 2023-01..2024-12) ---")
        d = df.copy()
        d["s_met"] = d["month"].map(season_met)
        d["s_sp4"] = d["month"].map(season_spring4)
        for col_s, title in [("s_met", "Meteorological Seasons (DJF/MAM/JJA/SON)"),
                             ("s_sp4", "4-Month Spring (Mar-Jun) Grouping")]:
            print(f"\n  {title} (09-15 UTC inclusive = 7h vs Rest = 17h):")
            srows = []
            for sname in d[col_s].unique():
                gs = d[d[col_s] == sname]
                for wname, mask in [("09-15 UTC (7h)", gs["hour"].between(9, 15)),
                                    ("10-14 UTC (5h)", gs["hour"].between(10, 14)),
                                    ("Rest (00-08,16-23)", ~gs["hour"].between(9, 15))]:
                    g = gs[mask]
                    m = metrics(g, "s_hat")
                    srows.append({
                        "season": sname, "window": wname, "n_hrs": m["n"],
                        "pnl": round(m["pnl"]),
                        "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                        "fill%": round(m["fill_pct"], 1),
                        "corr": round(m["corr"], 3),
                        "sign_acc": round(m["sign_acc"], 3),
                        "mae": round(m["mae"], 2),
                        "slope": round(m["slope_s_on_shat"], 2),
                        "bias": round(m["bias_s_minus_shat"], 2),
                    })
            res = pd.DataFrame(srows)
            if tag.startswith("WITH"):
                res.to_csv(OUT / f"item2_season_{col_s}_feeds.csv", index=False)
            else:
                res.to_csv(OUT / f"item2_season_{col_s}_nofeeds.csv", index=False)
            print(res.to_string(index=False))

    # Also 2024-only Spring midday check (cleanest proxy for 2025 with full training history)
    print("\n--- 2024 ONLY (full training history) Season x 09-15 UTC (WITH FEEDS vs WITHOUT FEEDS) ---")
    srows = []
    for tag, df in [("feeds", df_f), ("nofeeds", df_nf)]:
        d24 = df[df["year"] == 2024].copy()
        d24["s_sp4"] = d24["month"].map(season_spring4)
        for sname in ["Winter(Dec-Feb)", "Spring(Mar-Jun)", "LateSum(Jul-Aug)", "Autumn(Sep-Nov)"]:
            gs = d24[d24["s_sp4"] == sname]
            for wname, mask in [("09-15 UTC", gs["hour"].between(9, 15)), ("Rest", ~gs["hour"].between(9, 15))]:
                m = metrics(gs[mask], "s_hat")
                srows.append({
                    "variant": tag, "season": sname, "window": wname, "n": m["n"],
                    "pnl": round(m["pnl"]), "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                    "corr": round(m["corr"], 3), "sign_acc": round(m["sign_acc"], 3),
                    "mae": round(m["mae"], 2), "slope": round(m["slope_s_on_shat"], 2),
                })
    print(pd.DataFrame(srows).to_string(index=False))


def section_3(df_f: pd.DataFrame, df_nf: pd.DataFrame) -> None:
    print("\n" + "=" * 110)
    print("ITEM 3: CLAIM (a) — WORST 1% OF HOURS BY LOSS (SHARE OF TOTAL LOSSES, HOUR & MONTH DISTRIBUTION)")
    print("=" * 110)
    for tag, df in [("WITH FEEDS (all 2023-01..2024-12)", df_f),
                    ("WITHOUT FEEDS (all 2023-01..2024-12)", df_nf),
                    ("WITH FEEDS (post-warmup 2023-02..2024-12)", df_f[df_f["ym"] >= "2023-02"]),
                    ("WITHOUT FEEDS (post-warmup 2023-02..2024-12)", df_nf[df_nf["ym"] >= "2023-02"])]:
        n_all = len(df)
        n_traded = int(df["filled"].sum())
        n_loss = int((df["pnl"] < 0).sum())
        tot_loss = float(df.loc[df["pnl"] < 0, "pnl"].sum())
        tot_pnl = float(df["pnl"].sum())

        k1_all = max(1, int(round(0.01 * n_all)))
        k1_tr = max(1, int(round(0.01 * n_traded)))
        w_all = df.nsmallest(k1_all, "pnl")
        w_tr = df[df["filled"]].nsmallest(k1_tr, "pnl")

        print(f"\n=== {tag} ===")
        print(f"Total hours={n_all}, traded={n_traded}, losing_hrs={n_loss}, total_net_PnL={tot_pnl:,.0f}, total_losses={tot_loss:,.0f}")
        print(f"Worst 1% of ALL hours (k={k1_all}): sum={w_all['pnl'].sum():,.0f} EUR, "
              f"share of total losses = {w_all['pnl'].sum() / tot_loss * 100:.2f}%, "
              f"cutoff <= {w_all['pnl'].max():.1f} EUR, mean={w_all['pnl'].mean():.1f} EUR")
        print(f"Worst 1% of TRADED hours (k={k1_tr}): sum={w_tr['pnl'].sum():,.0f} EUR, "
              f"share of total losses = {w_tr['pnl'].sum() / tot_loss * 100:.2f}%, "
              f"cutoff <= {w_tr['pnl'].max():.1f} EUR")

        # Hour distribution of worst 1% (all hours)
        h_cnt = w_all["hour"].value_counts().sort_index()
        h10_14 = int(w_all["hour"].between(10, 14).sum())
        h09_15 = int(w_all["hour"].between(9, 15).sum())
        print(f"Hour distribution of worst 1% (k={k1_all}): 10-14 UTC = {h10_14}/{k1_all} ({h10_14/k1_all*100:.1f}%), "
              f"09-15 UTC = {h09_15}/{k1_all} ({h09_15/k1_all*100:.1f}%)")
        print("  By hour:", h_cnt.to_dict())

        # Calendar month (1..12) and YYYY-MM distribution
        m_cnt = w_all["month"].value_counts().sort_index()
        m_mjo = int(w_all["month"].isin([3, 6, 10]).sum())
        m_spr = int(w_all["month"].isin([3, 4, 5, 6]).sum())
        print(f"Month distribution of worst 1% (k={k1_all}): Mar+Jun+Oct = {m_mjo}/{k1_all} ({m_mjo/k1_all*100:.1f}%), "
              f"Mar-Jun = {m_spr}/{k1_all} ({m_spr/k1_all*100:.1f}%)")
        print("  By month (1..12):", m_cnt.to_dict())
        print("  By YYYY-MM (top 10):", w_all["ym"].value_counts().head(10).to_dict())

        # Breakdown of worst 1% by what caused the spread shock (solar vs wind vs load vs thermal)
        imb_abs = w_all[["solar_imb", "wind_imb", "load_imb", "thermal_imb"]].abs()
        dom = imb_abs.idxmax(axis=1).value_counts().to_dict()
        print(f"  Dominant |imbalance| MW driver in worst 1%: {dom}")
        print(f"  Mean |solar_imb|={w_all['solar_imb'].abs().mean():.0f} MW, |wind_imb|={w_all['wind_imb'].abs().mean():.0f} MW, "
              f"|load_imb|={w_all['load_imb'].abs().mean():.0f} MW, |thermal_imb|={w_all['thermal_imb'].abs().mean():.0f} MW")
        print(f"  Side in worst 1%: buy={(w_all['net'] > 0).sum()}, sell={(w_all['net'] < 0).sum()}; "
              f"mean spread={w_all['spread'].mean():.1f}, mean s_hat={w_all['s_hat'].mean():.1f}")

        if tag == "WITH FEEDS (all 2023-01..2024-12)":
            w_all.to_csv(OUT / "item3_worst1pct_feeds.csv", index=False)


def section_5() -> None:
    print("\n" + "=" * 110)
    print("ITEM 5: SEASONALITY OF SOLAR COEFFICIENTS (MONTHLY & SEASONAL REFITS)")
    print("=" * 110)
    g = core.history_frame().reset_index()
    g = g.dropna(subset=["realised_price_eur_mwh", "day_ahead_price_eur_mwh"]).reset_index(drop=True)
    g["ym"] = g["delivery_utc"].dt.strftime("%Y-%m")
    g["month"] = g["delivery_utc"].dt.month
    g["hour"] = g["delivery_utc"].dt.hour
    g["season_met"] = g["month"].map(season_met)
    g["season_sp4"] = g["month"].map(season_spring4)

    days = g["delivery_utc"].dt.floor("D")
    rec = v1.recent_spreads(pd.DataFrame({"delivery_utc": g["delivery_utc"], "spread": g["spread_eur_mwh"]}), days)
    g = g.merge(rec, on="delivery_utc", how="left")

    F = v1.features(g, v1.providers(g.columns))
    I = core.imbalance_features(g, True)
    E = pd.DataFrame({
        "e_solar": (g["solar_mw"] - g["solar_da"]) / 1000.0,
        "e_wind": (g["wind_mw"] - g["wind_da"]) / 1000.0,
        "e_load": (g["demand_mw"] - g["load_da"]) / 1000.0,
        "e_thermal": (g["thermal_available_mw"] - g["thermal_announced_mw"]) / 1000.0,
    })

    # 5A: Monthly OLS of spread on realised imbalances (SPREAD_PER_MW equivalent, EUR/MWh per MW)
    # plus monthly solar_rev -> e_solar slope, solar_rev -> spread slope, and solar bias
    rows_m = []
    for ym, idx in g.groupby("ym", sort=True).groups.items():
        sub = g.loc[idx]
        Es = E.loc[idx].to_numpy(float)
        ys = sub["spread_eur_mwh"].to_numpy(float)
        X_ols = np.column_stack([np.ones(len(sub)), Es])
        c, *_ = np.linalg.lstsq(X_ols, ys, rcond=None)
        r2 = 1.0 - np.sum((ys - X_ols @ c) ** 2) / np.sum((ys - ys.mean()) ** 2)

        # Daytime (09-15 UTC) only structural OLS
        day_mask = sub["hour"].between(9, 15).to_numpy()
        c_day, *_ = np.linalg.lstsq(X_ols[day_mask], ys[day_mask], rcond=None)

        # Univariate solar_rev -> e_solar (GW/GW) and solar_rev -> spread (EUR/MWh per GW) on daytime hours (where solar_da > 100 MW)
        sol_on = (sub["solar_da"] > 100.0).to_numpy()
        srev = (sub["solar_rev"].to_numpy(float) / 1000.0)[sol_on]
        esol = Es[sol_on, 0]
        ysol = ys[sol_on]
        b_rev_esol = float(np.cov(srev, esol, ddof=0)[0, 1] / np.var(srev)) if np.var(srev) > 1e-9 else np.nan
        b_rev_spr = float(np.cov(srev, ysol, ddof=0)[0, 1] / np.var(srev)) if np.var(srev) > 1e-9 else np.nan

        # Monthly refit of _v2_core solar imbalance ridge (with extras=True, lam=50)
        I_m = I.loc[idx].to_numpy(float)
        I_names = list(I.columns)
        imb_sol = v1.ridge_fit(I_m, Es[:, 0], v2.LAM)
        # Convert standardized beta back to raw units (GW per raw unit)
        beta_raw_sol = imb_sol[0] / imb_sol[2]
        coef_sol_rev_ridge = float(beta_raw_sol[I_names.index("solar_rev")])
        coef_sol_cf_ridge = float(beta_raw_sol[I_names.index("solar_da_cf")])
        coef_sol_f1_vs_da = float(beta_raw_sol[I_names.index("solar_forecaster_1_vs_da")])
        coef_sol_f4_vs_da = float(beta_raw_sol[I_names.index("solar_forecaster_4_vs_da")])

        # Monthly refit of final spread ridge (using v1 features + s_struct)
        imb_all = [v1.ridge_fit(I_m, Es[:, k], v2.LAM) for k in range(4)]
        s_struct_m = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_m) for k, m in enumerate(imb_all))
        F_m = F.loc[idx].to_numpy(float)
        F_names = list(F.columns) + ["s_struct"]
        fin_m = v1.ridge_fit(np.column_stack([F_m, s_struct_m]), ys, v2.LAM)
        fin_raw = fin_m[0] / fin_m[2]

        # Also direct ridge of spread on v1 features only (to see unmediated solar_cf & solar_disp & provider dev)
        v1_m = v1.ridge_fit(F_m, ys, v2.LAM)
        v1_raw = v1_m[0] / v1_m[2]

        rows_m.append({
            "ym": ym,
            "mark": "SPR" if int(ym[5:]) in (3, 4, 5, 6) else "",
            "c_solar_mwh_mw": round(c[1] / 1000.0, 5),
            "c_sol_day": round(c_day[1] / 1000.0, 5),
            "c_wind_mwh_mw": round(c[2] / 1000.0, 5),
            "c_load_mwh_mw": round(c[3] / 1000.0, 5),
            "c_th_mwh_mw": round(c[4] / 1000.0, 5),
            "ols_r2": round(r2, 3),
            "sol_da_day_mw": round(sub.loc[day_mask, "solar_da"].mean()),
            "sol_imb_day_mean": round((sub.loc[day_mask, "solar_mw"] - sub.loc[day_mask, "solar_da"]).mean()),
            "sol_imb_day_sd": round((sub.loc[day_mask, "solar_mw"] - sub.loc[day_mask, "solar_da"]).std()),
            "b_rev_esol": round(b_rev_esol, 3),
            "b_rev_spr": round(b_rev_spr, 2),
            "ridge_srev": round(coef_sol_rev_ridge, 3),
            "ridge_scf": round(coef_sol_cf_ridge, 3),
            "fin_s_struct": round(float(fin_raw[F_names.index("s_struct")]), 3),
            "fin_sol_cf": round(float(fin_raw[F_names.index("solar_cf")]), 2),
            "fin_sol_disp": round(float(fin_raw[F_names.index("solar_disp")]), 2),
            "v1_sol_cf": round(float(v1_raw[F_names.index("solar_cf")]), 2),
            "v1_sol_f1": round(float(v1_raw[F_names.index("solar_forecaster_1")]), 2),
            "v1_sol_f4": round(float(v1_raw[F_names.index("solar_forecaster_4")]), 2),
        })
    tm = pd.DataFrame(rows_m)
    tm.to_csv(OUT / "item5_monthly_solar_coefs.csv", index=False)
    print("\n--- 5A: Monthly Structural SPREAD_PER_MW (EUR/MWh per MW) & Solar Ridge Coefficients ---")
    print(tm.to_string(index=False))

    # 5B: Seasonal pooled refits (more statistical power than single months)
    print("\n--- 5B: Seasonal Pooled Refits (Meteorological & 4-Month Spring) ---")
    for col_s in ("season_met", "season_sp4"):
        srows = []
        for sname, idx in g.groupby(col_s).groups.items():
            sub = g.loc[idx]
            Es = E.loc[idx].to_numpy(float)
            ys = sub["spread_eur_mwh"].to_numpy(float)
            X_ols = np.column_stack([np.ones(len(sub)), Es])
            c, *_ = np.linalg.lstsq(X_ols, ys, rcond=None)
            day_mask = sub["hour"].between(9, 15).to_numpy()
            c_day, *_ = np.linalg.lstsq(X_ols[day_mask], ys[day_mask], rcond=None)

            sol_on = (sub["solar_da"] > 100.0).to_numpy()
            srev = (sub["solar_rev"].to_numpy(float) / 1000.0)[sol_on]
            esol = Es[sol_on, 0]
            ysol = ys[sol_on]
            b_rev_esol = float(np.cov(srev, esol, ddof=0)[0, 1] / np.var(srev))
            b_rev_spr = float(np.cov(srev, ysol, ddof=0)[0, 1] / np.var(srev))

            # Imbalance ridge on seasonal slice
            I_m = I.loc[idx].to_numpy(float)
            I_names = list(I.columns)
            imb_sol = v1.ridge_fit(I_m, Es[:, 0], v2.LAM)
            b_raw = imb_sol[0] / imb_sol[2]

            # Final ridge on seasonal slice
            imb_all = [v1.ridge_fit(I_m, Es[:, k], v2.LAM) for k in range(4)]
            s_struct_m = c[0] + sum(c[k + 1] * v1.ridge_predict(m, I_m) for k, m in enumerate(imb_all))
            F_m = F.loc[idx].to_numpy(float)
            F_names = list(F.columns) + ["s_struct"]
            fin_m = v1.ridge_fit(np.column_stack([F_m, s_struct_m]), ys, v2.LAM)
            fin_raw = fin_m[0] / fin_m[2]

            # Per-provider solar bias (actual - forecast) in daytime
            biases = {f"bias_f{p}": round((sub.loc[day_mask, "solar_mw"] - sub.loc[day_mask, f"solar_forecaster_{p}"]).mean())
                      for p in range(1, 5)}

            srows.append({
                "season": sname, "n": len(sub),
                "c_solar": round(c[1] / 1000.0, 5),
                "c_sol_day": round(c_day[1] / 1000.0, 5),
                "c_wind": round(c[2] / 1000.0, 5),
                "b_rev_esol": round(b_rev_esol, 3),
                "b_rev_spr": round(b_rev_spr, 2),
                "imb_srev": round(float(b_raw[I_names.index("solar_rev")]), 3),
                "imb_scf": round(float(b_raw[I_names.index("solar_da_cf")]), 3),
                "imb_scf2": round(float(b_raw[I_names.index("solar_da_cf2")]), 3),
                "imb_f1_da": round(float(b_raw[I_names.index("solar_forecaster_1_vs_da")]), 3),
                "imb_f2_da": round(float(b_raw[I_names.index("solar_forecaster_2_vs_da")]), 3),
                "imb_f3_da": round(float(b_raw[I_names.index("solar_forecaster_3_vs_da")]), 3),
                "imb_f4_da": round(float(b_raw[I_names.index("solar_forecaster_4_vs_da")]), 3),
                "fin_s_struct": round(float(fin_raw[F_names.index("s_struct")]), 3),
                "fin_sol_cf": round(float(fin_raw[F_names.index("solar_cf")]), 2),
                "fin_sol_disp": round(float(fin_raw[F_names.index("solar_disp")]), 2),
                **biases,
            })
        ts = pd.DataFrame(srows)
        ts.to_csv(OUT / f"item5_seasonal_{col_s}.csv", index=False)
        print(f"\n[{col_s}]")
        print(ts.to_string(index=False))

    # 5C: Check provider-specific solar biases & OOS predictability of e_solar by season (full-sample OLS vs expanding)
    print("\n--- 5C: Solar Imbalance (actual - DA view) Distribution & Provider Bias by Month (09-15 UTC) ---")
    brows = []
    for m in range(1, 13):
        sub = g[(g["month"] == m) & g["hour"].between(9, 15)]
        brows.append({
            "month": m,
            "sol_da_mw": round(sub["solar_da"].mean()),
            "sol_act_mw": round(sub["solar_mw"].mean()),
            "sol_imb_mean": round((sub["solar_mw"] - sub["solar_da"]).mean()),
            "sol_imb_sd": round((sub["solar_mw"] - sub["solar_da"]).std()),
            "sol_imb_p95_abs": round((sub["solar_mw"] - sub["solar_da"]).abs().quantile(0.95)),
            "sol_rev_sd": round(sub["solar_rev"].std()),
            "sol_disp_mean": round(sub[[f"solar_forecaster_{p}" for p in range(1, 5)]].std(axis=1).mean()),
            "bias_f1": round((sub["solar_mw"] - sub["solar_forecaster_1"]).mean()),
            "bias_f2": round((sub["solar_mw"] - sub["solar_forecaster_2"]).mean()),
            "bias_f3": round((sub["solar_mw"] - sub["solar_forecaster_3"]).mean()),
            "bias_f4": round((sub["solar_mw"] - sub["solar_forecaster_4"]).mean()),
            "spread_mean": round(sub["spread_eur_mwh"].mean(), 2),
            "spread_sd": round(sub["spread_eur_mwh"].std(), 2),
        })
    tb = pd.DataFrame(brows)
    tb.to_csv(OUT / "item5_monthly_solar_stats.csv", index=False)
    print(tb.to_string(index=False))


def section_6(df_f: pd.DataFrame, df_nf: pd.DataFrame) -> None:
    print("\n" + "=" * 110)
    print("ITEM 6: DOES S-HAT MAGNITUDE SCALE WITH SOLAR DEVIATION SIZE? OVER-CONFIDENCE CHECK")
    print("=" * 110)
    # Exclude 2023-01 cold-start for clean calibration stats (also verify all-data matches)
    for tag, df in [("WITH FEEDS (2023-02..2024-12)", df_f[df_f["ym"] >= "2023-02"].copy()),
                    ("WITHOUT FEEDS (2023-02..2024-12)", df_nf[df_nf["ym"] >= "2023-02"].copy())]:
        print(f"\n=== {tag} ===")
        day = df[df["hour"].between(9, 15)].copy()
        day["abs_srev"] = day["solar_rev"].abs()
        day["abs_err"] = (day["spread"] - day["s_hat"]).abs()
        day["abs_shat"] = day["s_hat"].abs()
        day["abs_s"] = day["spread"].abs()

        # 6A: Bin daytime hours by solar_da level (MW)
        day["sol_bin"] = pd.cut(day["solar_da"], bins=[-1, 3000, 8000, 14000, 20000, 100000],
                                labels=["<3GW", "3-8GW", "8-14GW", "14-20GW", ">20GW"])
        print("\n-- 6A: Daytime (09-15 UTC) binned by forecast solar_da (GW) --")
        rows = []
        for b, g in day.groupby("sol_bin", observed=True):
            m = metrics(g, "s_hat")
            rows.append({
                "solar_da_bin": str(b), "n": m["n"],
                "mean_|shat|": round(m["mean_abs_shat"], 2),
                "mean_|S|": round(m["mean_abs_s"], 2),
                "MAE": round(m["mae"], 2),
                "MAE/|shat|": round(m["mae"] / max(1e-6, m["mean_abs_shat"]), 2),
                "RMSE": round(m["rmse"], 2),
                "slope(S~shat)": round(m["slope_s_on_shat"], 3),
                "corr": round(m["corr"], 3),
                "sign_acc": round(m["sign_acc"], 3),
                "pnl": round(m["pnl"]),
                "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                "sol_imb_sd": round(g["solar_imb"].std()),
            })
        t6a = pd.DataFrame(rows)
        print(t6a.to_string(index=False))

        # 6B: Bin daytime hours by solar_disp (provider disagreement std, MW)
        day["disp_bin"] = pd.qcut(day["solar_disp"], q=5, duplicates="drop")
        print("\n-- 6B: Daytime (09-15 UTC) binned by solar provider dispersion quintiles (solar_disp MW) --")
        rows = []
        for b, g in day.groupby("disp_bin", observed=True):
            m = metrics(g, "s_hat")
            rows.append({
                "solar_disp_MW": f"{g['solar_disp'].min():.0f}-{g['solar_disp'].max():.0f}",
                "n": m["n"],
                "mean_sol_da": round(g["solar_da"].mean()),
                "mean_|shat|": round(m["mean_abs_shat"], 2),
                "MAE": round(m["mae"], 2),
                "MAE/|shat|": round(m["mae"] / max(1e-6, m["mean_abs_shat"]), 2),
                "slope(S~shat)": round(m["slope_s_on_shat"], 3),
                "corr": round(m["corr"], 3),
                "sign_acc": round(m["sign_acc"], 3),
                "pnl": round(m["pnl"]),
                "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                "sol_imb_sd": round(g["solar_imb"].std()),
            })
        print(pd.DataFrame(rows).to_string(index=False))

        # 6C: Bin daytime hours by |solar_rev| (last-run revision magnitude, MW)
        day["rev_bin"] = pd.qcut(day["abs_srev"], q=5, duplicates="drop")
        print("\n-- 6C: Daytime (09-15 UTC) binned by |solar_rev| quintiles (MW) --")
        rows = []
        for b, g in day.groupby("rev_bin", observed=True):
            m = metrics(g, "s_hat")
            rows.append({
                "|solar_rev|_MW": f"{g['abs_srev'].min():.0f}-{g['abs_srev'].max():.0f}",
                "n": m["n"],
                "mean_|shat|": round(m["mean_abs_shat"], 2),
                "MAE": round(m["mae"], 2),
                "MAE/|shat|": round(m["mae"] / max(1e-6, m["mean_abs_shat"]), 2),
                "slope(S~shat)": round(m["slope_s_on_shat"], 3),
                "corr": round(m["corr"], 3),
                "sign_acc": round(m["sign_acc"], 3),
                "pnl": round(m["pnl"]),
                "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                "sol_imb_sd": round(g["solar_imb"].std()),
            })
        print(pd.DataFrame(rows).to_string(index=False))

        # 6D: Bin daytime hours by |S-hat| magnitude (calibration / over-confidence curve)
        day["shat_bin"] = pd.cut(day["abs_shat"], bins=[0, 5, 10, 15, 25, 1000],
                                 labels=["0-5", "5-10", "10-15", "15-25", ">25"])
        print("\n-- 6D: Daytime (09-15 UTC) binned by |S-hat| (EUR/MWh) — Spring(Mar-Jun) vs Non-Spring --")
        rows = []
        for sp_lbl, sp_mask in [("Spring(Mar-Jun)", day["month"].isin([3, 4, 5, 6])),
                                ("Non-Spring", ~day["month"].isin([3, 4, 5, 6]))]:
            sub = day[sp_mask]
            for b, g in sub.groupby("shat_bin", observed=True):
                m = metrics(g, "s_hat")
                # Realised signed edge = mean(sign(s_hat) * spread)
                signed_s = float(np.mean(np.sign(g["s_hat"]) * g["spread"]))
                rows.append({
                    "period": sp_lbl, "|shat|_bin": str(b), "n": m["n"],
                    "mean_|shat|": round(m["mean_abs_shat"], 2),
                    "mean_sgn*S": round(signed_s, 2),
                    "edge_ratio": round(signed_s / max(1e-6, m["mean_abs_shat"]), 2),
                    "MAE": round(m["mae"], 2),
                    "sign_acc": round(m["sign_acc"], 3),
                    "pnl": round(m["pnl"]),
                    "pnl/hr": round(m["pnl"] / max(1, m["n"]), 1),
                    "mean_sol_da": round(g["solar_da"].mean()),
                })
        t6d = pd.DataFrame(rows)
        if tag.startswith("WITH"):
            t6d.to_csv(OUT / "item6_calibration_feeds.csv", index=False)
        else:
            t6d.to_csv(OUT / "item6_calibration_nofeeds.csv", index=False)
        print(t6d.to_string(index=False))

        # 6E: Elasticities (log-log slopes) of |S-hat| and |error| on solar_da, solar_disp, |solar_rev|
        pos = day[(day["solar_da"] > 500) & (day["solar_disp"] > 10) & (day["abs_srev"] > 10) & (day["abs_shat"] > 0.1) & (day["abs_err"] > 0.1)]
        print("\n-- 6E: Linear & Log-Log Scaling of |S-hat| vs |Error| on Solar Size/Deviation (09-15 UTC, solar_da>500 MW) --")
        for col in ("solar_da", "solar_disp", "abs_srev", "solar_max_dev"):
            x = pos[col].to_numpy(float) / 1000.0  # GW
            c_sh = np.corrcoef(x, pos["abs_shat"])[0, 1]
            c_er = np.corrcoef(x, pos["abs_err"])[0, 1]
            sl_sh = np.cov(x, pos["abs_shat"], ddof=0)[0, 1] / np.var(x)
            sl_er = np.cov(x, pos["abs_err"], ddof=0)[0, 1] / np.var(x)
            lx = np.log(x)
            el_sh = np.cov(lx, np.log(pos["abs_shat"]), ddof=0)[0, 1] / np.var(lx)
            el_er = np.cov(lx, np.log(pos["abs_err"]), ddof=0)[0, 1] / np.var(lx)
            print(f"  {col:14s} (GW): corr(|shat|)={c_sh:+.3f} (slope={sl_sh:+.2f} EUR/GW, elast={el_sh:+.3f}) | "
                  f"corr(|err|)={c_er:+.3f} (slope={sl_er:+.2f} EUR/GW, elast={el_er:+.3f})")


def main() -> None:
    df_f = pd.read_parquet(OUT / "wf_v2rb_feeds.parquet")
    df_nf = pd.read_parquet(OUT / "wf_v2rb_nofeeds.parquet")
    pd.set_option("display.width", 260)
    pd.set_option("display.max_columns", 30)
    section_1_and_4(df_f, df_nf)
    section_2(df_f, df_nf)
    section_3(df_f, df_nf)
    section_5()
    section_6(df_f, df_nf)


if __name__ == "__main__":
    main()
