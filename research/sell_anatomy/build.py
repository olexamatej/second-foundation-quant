"""Hourly frame 2023-01..latest settled for the sell-day anatomy, fingerprint and linear proxy.

Sources (disk only): archive data/history/*/prices_hourly (2023-24), /tmp/sfrefit rd_*.json GET caches (2025-01..),
our net q_us from data/krejzac/days (2025-01..) + /tmp/sf_r3x/data/r3.csv (later), pre-tilt S:
data/dayside_direction/hours.parquet s_hat (arch 2023-07..), research/deep_audit/r4_E2 s_final (2025-01..2026-10-11),
/tmp/sell_anat/base.parquet S (prep.py, later). Writes /tmp/sell_anat/hours.parquet.
"""
import glob, importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path("/home/dev/projects/personal/second-foundation-quant")
TMP = Path("/tmp/sell_anat")
spec = importlib.util.spec_from_file_location("rc", ROOT / "research/rhat_mm_verify/reclear.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
P4 = [1, 2, 3, 4]
W = {"solar": (0.366, 0.069, 0.377, 0.188), "wind": (0.664, 0.212, 0.054, 0.070), "load": (0.25,) * 4}

fs = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
a = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
a = a.rename(columns={"day_ahead_price_eur_mwh": "da", "realised_price_eur_mwh": "rt", "spread_eur_mwh": "spread"})
a["delivery_utc"] = pd.to_datetime(a.delivery_utc, utc=True)
b = rc.frame()
cols = ["delivery_utc", "da", "rt", "spread", "thermal_announced_mw"] + \
       [f"{g}_forecaster_{i}" for g in ("wind", "solar", "load") for i in P4]
m = pd.concat([a[cols], b[cols]], ignore_index=True).dropna(subset=["spread"]) \
    .drop_duplicates("delivery_utc", keep="last").sort_values("delivery_utc").reset_index(drop=True)
m = m.rename(columns={"delivery_utc": "t", "spread": "y", "thermal_announced_mw": "th"})
m["day"], m["h"] = m.t.dt.strftime("%Y-%m-%d"), m.t.dt.hour
for g in ("wind", "solar", "load"):
    F = m[[f"{g}_forecaster_{i}" for i in P4]].to_numpy(float)
    m[f"{g}_m"], m[f"{g}_sd"], m[f"{g}_dav"] = F.mean(1), F.std(1), F @ np.array(W[g])
m = m.drop(columns=[f"{g}_forecaster_{i}" for g in ("wind", "solar", "load") for i in P4 if not (g == "load" and i == 2)])

# our logged net
q = {}
for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
    d = json.load(open(f))
    for x in d.get("hours") or []:
        if x.get("our_net_mwh") is not None:
            q[pd.Timestamp(x["delivery_utc"]).tz_convert("UTC")] = float(x["our_net_mwh"])
r3 = pd.read_csv("/tmp/sf_r3x/data/r3.csv", usecols=["delivery_utc", "team.net_energy_mwh"], low_memory=False)
for t, v in zip(pd.to_datetime(r3.delivery_utc, utc=True), r3["team.net_energy_mwh"]):
    if np.isfinite(v) and t not in q:
        q[t] = float(v)
m["q_us"] = m.t.map(q).fillna(0.0)

# pre-tilt S (day hours; night S=0 as live)
hs = pd.read_parquet(ROOT / "data/dayside_direction/hours.parquet")
hs = hs[hs.period == "hist"][["delivery_utc", "s_hat"]].rename(columns={"delivery_utc": "t", "s_hat": "S"})
H = pd.read_parquet(ROOT / "research/deep_audit/r4_E2/out/shat_full.parquet").rename(columns={"delivery_utc": "t", "s_final": "S"})[["t", "S"]]
B = pd.read_parquet(TMP / "base.parquet")[["t", "S"]]
B = B[B.t > H.t.max()]
SS = pd.concat([hs, H, B]).dropna().drop_duplicates("t", keep="last")
m = m.merge(SS, on="t", how="left")

# wind jump z and shape14 exactly as prep.py / opp180_jump eval
key = m.set_index(["day", "h"]).wind_m
z = {}
for d in m.day.unique():
    prev = str((pd.Timestamp(d) - pd.Timedelta(days=1)).date())
    x0, x1 = key.get((d, 0)), key.get((prev, 23))
    z[d] = (x0 - x1 - 300) / 2300 if x0 is not None and x1 is not None and np.isfinite(x0) and np.isfinite(x1) else np.nan
m["z"] = m.day.map(z)
P = m.pivot_table(index="day", columns="h", values="y", aggfunc="first"); P.index = pd.to_datetime(P.index)
Rr = P.sub(P.mean(1), axis=0)[P.notna().sum(1) >= 20]
SH = {}
for d0 in pd.to_datetime(m.day.unique()):
    w_ = Rr[(Rr.index >= d0 - pd.Timedelta(days=15)) & (Rr.index < d0 - pd.Timedelta(days=1))]
    SH[d0] = w_.mean() if len(w_) >= 7 else None
m["sh"] = [float(SH[pd.Timestamp(d)][h]) if SH[pd.Timestamp(d)] is not None and np.isfinite(SH[pd.Timestamp(d)][h])
           else 0.0 for d, h in zip(m.day, m.h)]
m["jw"] = np.where(m.h < 12, 1.0, np.where(m.h < 18, 0.5, 0.0))
m.to_parquet(TMP / "hours.parquet")
g = m.groupby(m.t.dt.year)
print(pd.DataFrame(dict(n=g.size() / 24, S=g.S.apply(lambda s: s.notna().mean()), q=g.q_us.apply(lambda s: (s != 0).mean()))))
print("last", m.t.max())
