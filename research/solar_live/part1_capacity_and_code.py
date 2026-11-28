"""Part 1: Solar capacity drift, historical spring/summer scaling, and v2 model feature audit.
Read-only against data/history, research/scripts/live_impact/cache, and runs/live.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from bot import _v1_core as v1
from bot import _v2_core as core
from bot import _v2r_core as core_r
from bot import strategy_v2 as sv2
from bot.features import DA_WEIGHTS, PROVIDERS, SPREAD_PER_MW


def section(title: str) -> None:
    print(f"\n{'=' * 80}\n{title}\n{'=' * 80}")


def main() -> None:
    # 1. History capacities and monthly solar/wind/load/thermal stats
    section("1. INSTALLED CAPACITY & OUTPUT: HISTORY (2023-2024) VS LIVE CACHE (2025-01-01..02-12)")
    hf = core.history_frame().copy()
    hf["ym"] = hf.index.strftime("%Y-%m")
    hf["year"] = hf.index.year
    hf["month"] = hf.index.month

    # Load live cache outlook + fundamentals
    cache_dir = ROOT / "research/scripts/live_impact/cache"
    outl_list, fund_list = [], []
    for f in sorted(cache_dir.glob("data_*.json")):
        d = json.loads(f.read_text())
        outl_list.append(pd.DataFrame(d["outlook"]))
        m = pd.DataFrame(d["market"])
        rf = pd.DataFrame(d["realised_fundamentals"])
        fund_list.append(m.merge(rf.drop(columns=["delivery_end", "realised_available"]), on="delivery_start"))
    lo = pd.concat(outl_list).drop_duplicates("delivery_start", keep="last")
    lo["delivery_utc"] = pd.to_datetime(lo["delivery_start"], utc=True)
    lo = lo.set_index("delivery_utc").sort_index()
    lf = pd.concat(fund_list).drop_duplicates("delivery_start", keep="last")
    lf["delivery_utc"] = pd.to_datetime(lf["delivery_start"], utc=True)
    lf = lf[lf["realised_available"].astype(bool)].set_index("delivery_utc").sort_index()
    live = lf.join(lo[[c for c in lo.columns if c not in lf.columns]])
    live["ym"] = live.index.strftime("%Y-%m")

    # Monthly summary of installed capacities
    def cap_summary(df: pd.DataFrame, label: str) -> pd.DataFrame:
        g = df.groupby("ym")
        res = pd.DataFrame({
            "n_h": g.size(),
            "solar_inst_min": g["solar_installed_mw"].min(),
            "solar_inst_max": g["solar_installed_mw"].max(),
            "wind_inst_min": g["wind_installed_mw"].min(),
            "wind_inst_max": g["wind_installed_mw"].max(),
            "thermal_ann_mean": g["thermal_announced_mw"].mean(),
            "solar_act_mean": g["solar_mw"].mean(),
            "solar_act_max": g["solar_mw"].max(),
            "solar_cf_max": (df["solar_mw"] / df["solar_installed_mw"]).groupby(df["ym"]).max(),
            "wind_act_mean": g["wind_mw"].mean(),
            "demand_mean": g["demand_mw"].mean(),
        })
        print(f"\n--- {label} ---")
        print(res.round(1).to_string())
        return res

    h_cap = cap_summary(hf, "History 2023-2024")
    l_cap = cap_summary(live, "Live cache 2025-01..02-12")

    # Summary statistics of capacity growth
    h_sol_mean = hf["solar_installed_mw"].mean()
    h_sol_23 = hf.loc[hf["year"] == 2023, "solar_installed_mw"].mean()
    h_sol_24 = hf.loc[hf["year"] == 2024, "solar_installed_mw"].mean()
    h_sol_start = hf["solar_installed_mw"].iloc[0]
    h_sol_end = hf["solar_installed_mw"].iloc[-1]
    l_sol_start = lo["solar_installed_mw"].iloc[0]
    l_sol_end = lo["solar_installed_mw"].iloc[-1]

    # Daily growth rate in history and live
    h_daily_sol = hf["solar_installed_mw"].resample("D").mean()
    l_daily_sol = lo["solar_installed_mw"].resample("D").mean()
    h_slope = np.polyfit(np.arange(len(h_daily_sol)), h_daily_sol.values, 1)[0]
    l_slope = np.polyfit(np.arange(len(l_daily_sol)), l_daily_sol.values, 1)[0]

    print(f"\nSolar installed MW:")
    print(f"  History 2023-01-01: {h_sol_start:.1f}  ->  2024-12-31: {h_sol_end:.1f}  (2023 mean={h_sol_23:.1f}, 2024 mean={h_sol_24:.1f}, overall fit mean={h_sol_mean:.1f})")
    print(f"  Live 2025-01-01:    {l_sol_start:.1f}  ->  2025-02-12: {l_sol_end:.1f}")
    print(f"  Daily slope MW/day: history={h_slope:.2f} MW/d ({h_slope*365:.0f} MW/yr), live={l_slope:.2f} MW/d ({l_slope*365:.0f} MW/yr)")
    print(f"  Growth live 2025-02-12 vs hist overall mean: {(l_sol_end/h_sol_mean - 1)*100:+.1f}% (vs 2023 mean: {(l_sol_end/h_sol_23 - 1)*100:+.1f}%, vs 2024 mean: {(l_sol_end/h_sol_24 - 1)*100:+.1f}%)")
    # Extrapolate to 2025-06-15 if linear trend continues
    days_to_jun = (pd.Timestamp("2025-06-15", tz="UTC") - l_daily_sol.index[-1]).days
    est_jun = l_sol_end + l_slope * days_to_jun
    print(f"  Linear extrapolation to 2025-06-15 (+{days_to_jun}d at {l_slope:.2f} MW/d): {est_jun:.0f} MW ({(est_jun/h_sol_mean - 1)*100:+.1f}% vs hist fit mean)")

    # Wind and thermal capacity growth
    for col in ("wind_installed_mw", "thermal_announced_mw"):
        hm = hf[col].mean()
        h0, h1 = hf[col].iloc[0], hf[col].iloc[-1]
        l0, l1 = lo[col].iloc[0], lo[col].iloc[-1]
        hd = hf[col].resample("D").mean()
        ld = lo[col].resample("D").mean()
        hs = np.polyfit(np.arange(len(hd)), hd.values, 1)[0]
        ls = np.polyfit(np.arange(len(ld)), ld.values, 1)[0]
        print(f"\n{col}:")
        print(f"  Hist {h0:.1f} -> {h1:.1f} (mean {hm:.1f}, slope {hs:.2f}/d) | Live {l0:.1f} -> {l1:.1f} (mean {lo[col].mean():.1f}, slope {ls:.2f}/d)")
        print(f"  Live end vs hist mean: {(l1/hm - 1)*100:+.1f}%")

    # 2. Does solar forecast error scale with solar_installed_mw / output?
    section("2. SOLAR ERROR SCALING & SPREAD_PER_MW STABILITY ACROSS SEASONS & YEARS (HISTORY)")
    hf = hf.dropna(subset=["spread_eur_mwh"]).copy()
    hf["d_solar"] = hf["solar_mw"] - hf["solar_da"]
    hf["d_wind"] = hf["wind_mw"] - hf["wind_da"]
    hf["d_load"] = hf["demand_mw"] - hf["load_da"]
    hf["d_thermal"] = hf["thermal_available_mw"] - hf["thermal_announced_mw"]
    hf["solar_disp"] = hf[[f"solar_{p}" for p in PROVIDERS]].std(axis=1)
    hf["solar_cf_da"] = hf["solar_da"] / hf["solar_installed_mw"]
    hf["d_solar_cf"] = hf["d_solar"] / hf["solar_installed_mw"]

    # Check midday (09-15 UTC) by year and season (Q1 Jan-Mar, Q2 Apr-Jun, Q3 Jul-Sep, Q4 Oct-Dec)
    mid = hf[hf.index.hour.isin(range(9, 16))].copy()
    mid["yq"] = mid.index.year.astype(str) + "-Q" + mid.index.quarter.astype(str)
    rows = []
    for yq, g in mid.groupby("yq"):
        X = np.column_stack([np.ones(len(g)), g["d_solar"], g["d_wind"], g["d_load"], g["d_thermal"]])
        b, *_ = np.linalg.lstsq(X, g["spread_eur_mwh"].to_numpy(), rcond=None)
        rows.append({
            "yq": yq,
            "sol_inst": g["solar_installed_mw"].mean(),
            "sol_da_mw": g["solar_da"].mean(),
            "sol_cf_da": g["solar_cf_da"].mean(),
            "d_sol_mean": g["d_solar"].mean(),
            "d_sol_sd": g["d_solar"].std(),
            "d_sol_cf_sd": g["d_solar_cf"].std(),
            "sol_disp_sd": g["solar_disp"].mean(),
            "sol_rev_sd": g["solar_rev"].std(),
            "beta_dS": b[1],
            "beta_dW": b[2],
            "spread_mean": g["spread_eur_mwh"].mean(),
            "spread_sd": g["spread_eur_mwh"].std(),
        })
    print("Midday (09-15 UTC) by Year-Quarter:")
    print(pd.DataFrame(rows).round(4).to_string(index=False))

    # Compare 2023 Apr-Jun vs 2024 Apr-Jun directly
    for y in (2023, 2024):
        g = mid[(mid.index.year == y) & (mid.index.month.isin([4, 5, 6]))]
        print(f"Apr-Jun {y} midday: inst={g['solar_installed_mw'].mean():.0f} MW, solar_da={g['solar_da'].mean():.0f} MW, "
              f"d_solar mean={g['d_solar'].mean():+.0f} sd={g['d_solar'].std():.0f} MW (cf sd={g['d_solar_cf'].std():.4f}), "
              f"disp mean={g['solar_disp'].mean():.0f} MW, rev sd={g['solar_rev'].std():.0f} MW, "
              f"spread mean={g['spread_eur_mwh'].mean():+.1f} sd={g['spread_eur_mwh'].std():.1f}")

    # Also live Jan-Feb midday
    live["solar_da"] = sum(w * live[f"solar_{p}"] for w, p in zip(DA_WEIGHTS["solar"], PROVIDERS))
    live["d_solar"] = live["solar_mw"] - live["solar_da"]
    live["solar_disp"] = live[[f"solar_{p}" for p in PROVIDERS]].std(axis=1)
    lmid = live[live.index.hour.isin(range(9, 16))]
    hjf = mid[mid.index.month.isin([1, 2])]
    print(f"\nJan-Feb midday comparison:")
    for lab, g in [("Hist 2023 JF", hjf[hjf.index.year == 2023]),
                   ("Hist 2024 JF", hjf[hjf.index.year == 2024]),
                   ("Live 2025 JF (to 02-12)", lmid)]:
        print(f"  {lab:24s}: inst={g['solar_installed_mw'].mean():.0f}, solar_da={g['solar_da'].mean():.0f}, "
              f"d_sol mean={g['d_solar'].mean():+.0f} sd={g['d_solar'].std():.0f} (cf sd={(g['d_solar']/g['solar_installed_mw']).std():.4f}), "
              f"disp={g['solar_disp'].mean():.0f}, spread mean={g['spread_eur_mwh'].mean():+.1f} sd={g['spread_eur_mwh'].std():.1f}")

    # Check if DA_WEIGHTS drifted in 2025 live curves (we have curves_2025-01-01..02-06? Check!)
    # Also inspect fitted v2 model weights on solar features!
    section("3. FITTED LIVE v2 MODEL WEIGHTS ON ALL SOLAR-RELATED FEATURES")
    t_end = int(core.training_arrays()["t"].max()) + 1
    for extras in (True, False):
        m = core.fitted(t_end, extras, sv2.LAM)
        print(f"\n--- v2 fitted (cutoff=t_end, extras={extras}, lam={sv2.LAM}) ---")
        print(f"  c (intercept, solar, wind, load, thermal): {np.round(m['c'], 3)}")
        # Solar imbalance model (index 0 in imb)
        b_sol, mu_sol, sd_sol = m["imb"][0]
        print("  Solar imbalance ridge (target: (solar_mw - solar_da)/1000 GW) — top/solar features:")
        df_i = pd.DataFrame({"feat": m["I_names"], "beta_std": b_sol, "mu": mu_sol, "sd": sd_sol,
                             "beta_raw": b_sol / sd_sol})
        sol_i = df_i[df_i["feat"].str.contains("solar") | (df_i["beta_std"].abs() > 0.08)]
        print(sol_i.round(4).to_string(index=False))

        # Final spread ridge
        f_names = m["F_names"] + ["s_struct"]
        b_f, mu_f, sd_f = m["final"]
        df_f = pd.DataFrame({"feat": f_names, "beta_std": b_f, "mu": mu_f, "sd": sd_f, "beta_raw": b_f / sd_f})
        sol_f = df_f[df_f["feat"].str.contains("solar|margin|rl|s_struct|recent") | (df_f["beta_std"].abs() > 2.5)]
        print("\n  Final spread ridge — solar/scale/top features:")
        print(sol_f.round(3).to_string(index=False))

        # DA ridge
        b_d, mu_d, sd_d = m["da"]
        df_d = pd.DataFrame({"feat": m["F_names"], "beta_std": b_d, "mu": mu_d, "sd": sd_d, "beta_raw": b_d / sd_d})
        sol_d = df_d[df_d["feat"].str.contains("solar|margin|rl") | (df_d["beta_std"].abs() > 5.0)]
        print("\n  DA price ridge (D_hat) — solar/scale/top features:")
        print(sol_d.round(3).to_string(index=False))

    # Also check v2r gamma
    mr = core_r.fitted(t_end, True, sv2.LAM)
    mr0 = core_r.fitted(t_end, False, sv2.LAM)
    print(f"\nv2r lag1 overlay gamma (extras=True):  {np.round(mr['gamma'], 4)}")
    print(f"v2r lag1 overlay gamma (extras=False): {np.round(mr0['gamma'], 4)}")

    # Check seasonality of v2/v2r/v2rb in history (by month / quarter, especially Apr-Jun vs Jan-Mar)
    section("4. HISTORICAL PERFORMANCE OF v2r & v2rb BY MONTH/SEASON (FROM research/drift_fix/out)")
    hist_files = sorted((ROOT / "research/drift_fix/out").glob("h_*.parquet"))
    if hist_files:
        H = pd.concat([pd.read_parquet(f) for f in hist_files], ignore_index=True)
        H["month"] = pd.to_datetime(H["day"]).dt.month
        H["ym"] = pd.to_datetime(H["day"]).dt.strftime("%Y-%m")
        for v in ("v2r", "k0.5_hl10"):
            sub = H[(H["mw"] == 20.0) & (H["variant"] == v)]
            if len(sub) == 0:
                continue
            print(f"\nHistorical @20MW variant={v} by month (2023-07..2024-12):")
            sub = sub.copy()
            sub["block"] = np.where(sub["hour"].isin(range(9, 16)), "09-15",
                           np.where(sub["hour"].isin([19, 20, 21, 22, 23, 0, 1, 2, 3, 4]), "19-04", "other"))
            piv = sub.groupby(["ym", "block"])["pnl"].sum().unstack(fill_value=0)
            piv["total"] = piv.sum(axis=1)
            d_pnl = sub.groupby(["ym", "day"])["pnl"].sum()
            piv["worst_day"] = d_pnl.groupby("ym").min()
            piv["wrong_mw%"] = sub.groupby("ym").apply(
                lambda g: (g.loc[g["net"] * g["spread"] < 0, "net"].abs().sum() / max(1e-9, g["net"].abs().sum())) * 100
            )
            print(piv.round(1).to_string())


if __name__ == "__main__":
    main()
