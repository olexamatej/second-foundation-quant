"""Standalone proxy of the shape-tilt and jump legs by hour block over history (r2 CSVs) and r3 (fresh VM JSON).
pnl_leg = c*(y + K*q_us) - K*c^2  (own logged impact removed, leg as price taker). Gate-legal: shape uses D-15..D-2."""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE)); import load
r2 = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(str(ROOT / "data/live180_incr/r2_*.csv")))])
r2 = pd.DataFrame({"t": pd.to_datetime(r2.delivery_utc, utc=True), "y": r2["market.spread_eur_mwh"],
                   "q": r2["team.net_energy_mwh"].fillna(0.0)})
r3 = load.hourly(); r3 = r3[r3.settled][["t", "y", "q"]].assign(q=lambda x: x.q.fillna(0.0))
d = pd.concat([r2, r3]).dropna(subset=["y"]).drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
d["day"], d["h"] = d.t.dt.floor("D"), d.t.dt.hour
full = d.groupby("day").y.transform("size") >= 20
d["rel"] = np.where(full, d.y - d.groupby("day").y.transform("mean"), np.nan)
P = d.pivot_table(index="day", columns="h", values="rel")
shape = P.rolling(14, min_periods=7).mean().shift(2)  # rows are days; D uses D-15..D-2 (needs contiguous days)
shape = shape.where(P.index.to_series().diff(14).dt.days.reindex(shape.index).fillna(99) <= 16)
d["shp"] = shape.stack().reindex(pd.MultiIndex.from_arrays([d.day, d.h])).to_numpy()
d["c"] = np.where(d.h < 6, 0.0, 2.0 * d.shp)
blocks = {"06-07": (6, 7), "08-12": (8, 12), "13-17": (13, 17), "18-23": (18, 23), "all 06-23": (6, 23)}
periods = {"r2 07-31..11-22": ("2025-07-31", "2026-11-22"), "r3 hist 11-23..04-30": ("2026-11-23", "2027-04-30"),
           "r3 May-Jun": ("2027-05-01", "2027-06-30")}
rows = []
for K in (0.0195, 0.03):
    d["leg"] = d.c * (d.y + K * d.q) - K * d.c ** 2
    for pn, (a, b) in periods.items():
        x = d[(d.day >= a) & (d.day <= b) & d.c.notna()]
        for bn, (h0, h1) in blocks.items():
            s = x[x.h.between(h0, h1)].groupby("day").leg.sum()
            rows.append(dict(K=K, period=pn, block=bn, n=len(s), eur_d=s.mean(), t=s.mean() / (s.std() / np.sqrt(len(s))),
                             m_pos=f"{(s.groupby(s.index.to_period('M')).mean() > 0).sum()}/{s.index.to_period('M').nunique()}"))
d.to_parquet(HERE / "cache" / "hist_d.parquet")
R = pd.DataFrame(rows); txt = R.round(2).to_string(index=False); print(txt)
(HERE / "hist_shape.txt").write_text(txt + "\n")
