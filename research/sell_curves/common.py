"""Shared hourly frame for sell_curves: archive 2023-24 + r1/r2 VM CSVs + fresh r3.csv, with the master book's
inputs (S pre-tilt, shape14, wind jump z) and the curve-shape features of the gate-legal days D-1 and D-2."""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_curves")
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)
FEATS = ["cp", "sl100", "sl500", "asym500", "cheap0", "cheap30", "head50", "delast50", "cq"]


def vm_csv(fs):
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    if "realised_available" in df:
        df = df[df.realised_available.astype(str).isin(["1", "True", "true"])]
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": df["market.spread_eur_mwh"].astype(float),
                         "wmean": W.mean(1), "q_us": df["team.net_energy_mwh"].astype(float).fillna(0.0)})


def hourly():
    m = pd.concat([ev.load_archive(), vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))),
                   vm_csv(["/tmp/sf_r3x/data/r3.csv"])], ignore_index=True)
    m = m.dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
    key = m.set_index(["day", "h"]).wmean
    z = {}
    for d in m.day.unique():
        prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
        a, b = key.get((d, 0)), key.get((prev, 23))
        z[d] = (a - b - 300) / 2300 if a is not None and b is not None and np.isfinite(a) and np.isfinite(b) else np.nan
    m["z"] = m.day.map(z)
    P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
    Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
    SH = {}
    for d0 in pd.to_datetime(m.day.unique()):
        w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
        SH[d0] = w_.mean() if len(w_) >= 7 else None
    m["shape"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
                  else 0.0 for d, h in zip(m.day, m.h)]
    B = pd.read_parquet(TMP / "base.parquet")[["t", "S"]].drop_duplicates("t", keep="last")
    C = pd.read_parquet(ROOT / "data/dayside3_cap/hourly.parquet")[["S"]].rename(columns={"S": "S_old"})
    C = C[C.index < pd.Timestamp("2025-07-31", tz="UTC")]; C["t"] = C.index
    m = m.merge(B, on="t", how="left").merge(C, on="t", how="left")
    m["S"] = m.S.fillna(m.S_old)
    m["hasS"] = m.groupby("day").S.transform(lambda s: s[m.loc[s.index, "h"] >= 6].notna().mean() > 0.9)
    m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
    ok = m.groupby("day").apply(lambda g: g.y.notna().sum() == 24 and np.isfinite(g.z.iloc[0]))
    return m[m.day.isin(ok[ok].index)].reset_index(drop=True).drop(columns=["S_old"])


def curve_days():
    """Curve features of day X, plus trailing-60-curve-day z-scores (window X-59..X, all earlier curve days)."""
    F = pd.read_parquet(TMP / "curvefeat.parquet")
    for s in ("_d", "_a"):
        F["asym500" + s] = F["up500" + s] - F["dn500" + s]
    F.index = pd.to_datetime(F.index)
    F = F.asfreq("D")                       # gaps (2025-01-01..05-15) become NaN
    for f in FEATS:
        for s in ("_d", "_a"):
            x = F[f + s]
            mu = x.rolling(60, min_periods=30).mean(); sd = x.rolling(60, min_periods=30).std()
            F[f + s + "_z"] = (x - mu) / sd
    return F


def era(d):
    d = str(d)[:10]
    return ("hist" if d < "2025-01-01" else "r1" if d < "2025-07-31" else "r2" if d < "2026-11-23" else "r3")
