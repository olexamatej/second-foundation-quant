"""Gate-legal hourly features for r2 (data/live180_incr/r2_*.csv, 2025-07-31..2026-11-22) and r3 (data/opp180_els/r3_*.csv).
All features use: provider forecasts at the gate (forecasters_mw), our own book q_us (we decide it at the gate),
the forecaster-deviation nowcast (built from gate forecasts), and spreads/DA realised up to D-2 (DA up to D-1).
-> data/opp180_els/feat.parquet"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_els"

def arr(col):
    return np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in col], float)

def build():
    fs = sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv"))) + sorted(glob.glob(str(D / "r3_*.csv")))
    v = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    v["t"] = pd.to_datetime(v.delivery_utc, utc=True)
    v = v.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    v["day"], v["h"] = v.t.dt.strftime("%Y-%m-%d"), v.t.dt.hour
    f = pd.DataFrame({"day": v.day, "h": v.h, "y": v["market.spread_eur_mwh"], "da": v["market.day_ahead_price_eur_mwh"],
                      "q_us": v["team.net_energy_mwh"].fillna(0.0), "cap": v.capacity_phase_mw,
                      "dev": v["diagnostic_nowcast.spread_eur_mwh"]})
    f["wind"] = arr(v["forecasts.wind.forecasters_mw"]).mean(1) / 1000
    f["solar"] = arr(v["forecasts.solar.forecasters_mw"]).mean(1) / 1000
    f["load"] = arr(v["forecasts.load.forecasters_mw"]).mean(1) / 1000
    g = f.groupby("day")
    for c in ("solar", "load", "wind"):
        f[c + "_sh"] = f[c] - g[c].transform("mean")
    f["wind_lvl"] = g["wind"].transform("mean")
    # wind jump z (live definition): provider-mean D 00 minus D-1 23
    key = f.set_index(["day", "h"]).wind
    days = sorted(f.day.unique()); z = {}
    for d in days:
        p = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = key.get((d, 0)), key.get((p, 23))
        z[d] = (1000 * (a - b) - 300) / 2300 if a is not None and b is not None else np.nan
    f["z"] = f.day.map(z).fillna(0.0)
    f["zw"] = f.z * np.select([f.h < 12, f.h < 18], [1.0, 0.5], 0.0)
    # lagged spreads / DA (day-level), all ending D-2 for spreads, D-1 for DA
    Y = f.pivot_table(index="day", columns="h", values="y"); Y.index = pd.to_datetime(Y.index)
    A = f.pivot_table(index="day", columns="h", values="da"); A.index = pd.to_datetime(A.index)
    ym = Y.mean(axis=1); am = A.mean(axis=1)
    lag, SHP = {}, {}
    for d in pd.to_datetime(days):
        w7 = ym[(ym.index >= d - pd.Timedelta(days=8)) & (ym.index <= d - pd.Timedelta(days=2))]
        w28 = ym[(ym.index >= d - pd.Timedelta(days=29)) & (ym.index <= d - pd.Timedelta(days=2))]
        R = Y[(Y.index >= d - pd.Timedelta(days=15)) & (Y.index <= d - pd.Timedelta(days=2))]
        R = R.sub(R.mean(axis=1), axis=0)
        lag[d.strftime("%Y-%m-%d")] = dict(mom7=np.sign(w7.mean()) if len(w7) >= 4 else 0.0, m7=w7.mean() if len(w7) >= 4 else 0.0,
                                           m28=w28.mean() if len(w28) >= 14 else 0.0, y2=ym.get(d - pd.Timedelta(days=2), np.nan),
                                           da1=am.get(d - pd.Timedelta(days=1), np.nan),
                                           da1_30=am[(am.index >= d - pd.Timedelta(days=31)) & (am.index <= d - pd.Timedelta(days=1))].mean(),
                                           shp=0)
        SHP[d.strftime("%Y-%m-%d")] = R.mean() if len(R) >= 7 else None
    L = pd.DataFrame(lag).T
    for c in ("mom7", "m7", "m28", "y2", "da1", "da1_30"):
        f[c] = f.day.map(L[c]).astype(float)
    f["sh14"] = [float(SHP[d][h]) if SHP[d] is not None and np.isfinite(SHP[d][h]) else 0.0 for d, h in zip(f.day, f.h)]
    f["da1_dev"] = f.da1 - f.da1_30
    f.to_parquet(D / "feat.parquet")
    return f

if __name__ == "__main__":
    f = build(); print(f.day.min(), f.day.max(), len(f)); print(f.describe().T[["mean", "std"]])
