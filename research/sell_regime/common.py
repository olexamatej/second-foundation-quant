"""Shared loader for sell_regime: hourly frame (2023-24 archive, r1, r2, r3) with the master linear-proxy book inputs,
plus the daily regime table and gate-legal regime-state features.

Regime label = krejzac definition, verified 988/988 on the mirror: r = sum_h(spread) / sum_h|spread| over the 24 h;
one_sided_buy if r >= 0.8, one_sided_sell if r <= -0.8, else mixed.
Gate legality: decision for day D at the D-1 gate uses realised days <= D-2 only (feature for D = state at D-2).
"""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_regime"); TMP.mkdir(exist_ok=True)
# Frozen cutoff: r3 snapshot copied 2026-11-29 (settled rows to 2027-09-21); pre-tilt S (prep_base.py) covers to
# 2027-09-15 11:00, so the proxy stops at the last full day 2027-09-14.
END = "2027-09-15"
spec = importlib.util.spec_from_file_location("ev", ROOT / "research/opp180_jump/eval.py")
ev = importlib.util.module_from_spec(spec); spec.loader.exec_module(ev)

PER = [("arch23", "2023-01-01", "2024-01-01"), ("arch24", "2024-01-01", "2025-01-01"), ("r1", "2025-01-01", "2025-07-31"),
       ("r2", "2025-07-31", "2026-11-23"), ("r3 ..04-04", "2026-11-23", "2027-04-05"),
       ("r3 04-05..06-30", "2027-04-05", "2027-07-01"), ("r3 OOS 07-01..07-30", "2027-07-01", "2027-07-31"),
       ("r3 fresh 07-31..", "2027-07-31", "9999"),
       ("HIST arch+r1+r2", "2023-01-01", "2026-11-23"), ("R3 all", "2026-11-23", "9999"), ("ALL", "2023-01-01", "9999")]


def vm_csv(fs):
    df = pd.concat([pd.read_csv(f, low_memory=False) for f in fs], ignore_index=True)
    if "realised_available" in df:
        df = df[df.realised_available.astype(str).isin(["1", "True", "true"])]
    W = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df["forecasts.wind.forecasters_mw"]], float)
    return pd.DataFrame({"t": pd.to_datetime(df.delivery_utc, utc=True), "y": df["market.spread_eur_mwh"].astype(float),
                         "wmean": W.mean(1), "q_us": df["team.net_energy_mwh"].astype(float).fillna(0.0)})


def hourly(rebuild=False):
    f = TMP / "m.parquet"
    if f.exists() and not rebuild:
        return pd.read_parquet(f)
    m = pd.concat([ev.load_archive(), vm_csv(sorted(glob.glob(str(ROOT / "data/opp180_jump/r[12]_*.csv")))),
                   vm_csv(["/tmp/sell_regime/r3_snap.csv"])], ignore_index=True)
    m = m.dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    m = m[m.t < pd.Timestamp(END, tz="UTC")].reset_index(drop=True)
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
    m = m.merge(B, on="t", how="left"); m["S"] = np.where(m.h < 6, 0.0, m.S.fillna(0.0))
    m.to_parquet(f)
    return m


def daily(m):
    """Daily regime table over ALL days with >=20 settled hours (labels need the full day: use 24 h days only)."""
    g = m.groupby("day")
    D = pd.DataFrame({"n": g.y.count(), "sy": g.y.sum(), "say": g.y.apply(lambda s: s.abs().sum()), "ms": g.y.mean(),
                      "wlev": g.wmean.mean(), "ymax": g.y.apply(lambda s: s.abs().max())})
    D = D[D.n == 24].copy(); D.index = pd.to_datetime(D.index)
    D = D.asfreq("D")                               # gaps (e.g. round breaks) become NaN rows, never bridged silently
    D["r"] = D.sy / D.say
    D["lab"] = np.where(D.r >= 0.8, 1, np.where(D.r <= -0.8, -1, 0)).astype(float)
    D.loc[D.r.isna(), "lab"] = np.nan
    D["sell"] = (D.lab == -1).astype(float).where(D.lab.notna())
    D["buy"] = (D.lab == 1).astype(float).where(D.lab.notna())
    return D


def features(D):
    """Gate-legal state for day D: everything shifted by 2 days (last realised day = D-2)."""
    F = pd.DataFrame(index=D.index)
    s2 = lambda c: D[c].shift(2)
    F["sell_l2"] = s2("sell"); F["r_l2"] = s2("r"); F["ms_l2"] = s2("ms")
    for k in (3, 7, 14):
        F[f"nsell{k}"] = D.sell.shift(2).rolling(k, min_periods=k).sum()
        F[f"nbuy{k}"] = D.buy.shift(2).rolling(k, min_periods=k).sum()
        F[f"ms{k}"] = D.ms.shift(2).rolling(k, min_periods=k).mean()
        F[f"r{k}"] = D.r.shift(2).rolling(k, min_periods=k).mean()
    F["wlev7"] = D.wlev.shift(2).rolling(7, min_periods=7).mean()
    F["ymax_l2"] = s2("ymax")
    return F


def era(d):
    d = pd.Timestamp(d)
    for nm, a, b in PER[:8]:
        if pd.Timestamp(a) <= d < pd.Timestamp(b):
            return nm
    return "?"
