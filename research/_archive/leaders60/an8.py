"""Gate-legal anomaly: outlook daily mean minus mean of the same weekday's outlook at D−7 and D−14.
corr with daily mean spread, history / live20 / live60 (the pre-registered definition of `load-solar-anom`)."""
import glob, numpy as np, pandas as pd
cols = ["delivery_utc", "spread_eur_mwh"] + [f"{k}_forecaster_{i}" for k in ("load", "solar") for i in range(1, 5)]
h = pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob("../../data/history/*/prices_hourly/*.parquet")))
h["day"] = pd.to_datetime(h.delivery_utc, utc=True).dt.strftime("%Y-%m-%d")
for k in ("load", "solar"): h[k] = h[[f"{k}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1)
H = h.groupby("day").agg(s=("spread_eur_mwh", "mean"), load=("load", "mean"), solar=("solar", "mean"))
F = pd.read_csv("out_brief_features.csv", index_col=0); F["s"] = F.fb / F.cap / 24
def anom(d):
    d = d.copy(); d.index = pd.to_datetime(d.index); d = d.asfreq("D")
    for k, sc in (("load", 1500), ("solar", 500)):
        d[f"z_{k}"] = (d[k] - (d[k].shift(7) + d[k].shift(14)) / 2) / sc
    d["z"] = d.z_load - d.z_solar
    return d.dropna(subset=["z", "s"])
for name, d in (("history", anom(H)[lambda x: (x.index >= "2023-07-01") & (x.index < "2025-01-01")]),
                ("live20", anom(F[F.cap == 20][["s", "load", "solar"]])), ("live60", anom(F[F.cap == 60][["s", "load", "solar"]]))):
    b = np.polyfit(d.z.clip(-2, 2), d.s, 1)[0]
    print(f"{name:8s} n={len(d)} corr z_load {d.z_load.corr(d.s):+.2f} z_solar {d.z_solar.corr(d.s):+.2f} z {d.z.corr(d.s):+.2f}  slope {b:+.1f} EUR/MWh per unit z, sd z {d.z.std():.2f}")
