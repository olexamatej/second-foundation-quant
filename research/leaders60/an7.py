"""Sign check: daily load/solar anomaly (outlook vs trailing-14 mean of outlook) vs daily mean spread.
History 2023-07..2024-12 (raw spread; no Ŝ) and live 20 / 60 MW."""
import glob, numpy as np, pandas as pd
def feats(df):
    g = df.groupby("day")
    d = pd.DataFrame({"s": g.s.mean(), "load": g.load.mean(), "solar": g.solar.mean(), "wind": g.wind.mean()})
    for k in ["load", "solar", "wind"]:
        d[f"a_{k}"] = d[k] - d[k].rolling(14, min_periods=7).mean().shift(1)
    d["dow"] = pd.to_datetime(d.index).day_of_week
    return d
cols = ["delivery_utc", "spread_eur_mwh"] + [f"{k}_forecaster_{i}" for k in ("load", "solar", "wind") for i in range(1, 5)]
h = pd.concat(pd.read_parquet(f, columns=cols) for f in sorted(glob.glob("../../data/history/*/prices_hourly/*.parquet")))
h["day"] = pd.to_datetime(h.delivery_utc, utc=True).dt.strftime("%Y-%m-%d"); h["s"] = h.spread_eur_mwh
for k in ("load", "solar", "wind"): h[k] = h[[f"{k}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1)
H = feats(h); H = H[(H.index >= "2023-07-01") & (H.index < "2025-01-01")]
F = pd.read_csv("out_brief_features.csv", index_col=0); X = pd.read_csv("out_features.csv", index_col=0)
def rep(d, name, s):
    # residualise anomalies on day-of-week (load anomaly is mostly a weekday/holiday effect)
    out = {}
    for k in ["a_load", "a_solar", "a_wind"]:
        x = d[k] - d.groupby("dow")[k].transform("mean")
        out[k] = (round(d[k].corr(s), 2), round(x.corr(s), 2))
    print(f"{name:22s} n={len(d)} corr(raw, dow-resid) with daily spread:", out)
rep(H.dropna(), "history 23-07..24-12", H.dropna().s)
F["dow"] = pd.to_datetime(F.index).day_of_week
F["s"] = F.fb / F.cap / 24
for cap in (20, 60): d = F[F.cap == cap].dropna(subset=["a_load"]); rep(d, f"live {cap}MW", d.s)
# magnitude: OLS of daily mean spread (EUR/MWh) on standardised anomalies (std fixed per sample), with dow dummies
import numpy.linalg as la
def ols(d, name):
    d = d.dropna(subset=["a_load", "a_solar"]).copy()
    for k in ("a_load", "a_solar"): d[k + "_z"] = d[k] / d[k].std()
    X = np.column_stack([d.a_load_z, d.a_solar_z] + [(d.dow == i).astype(float) for i in range(7)])
    b, *_ = la.lstsq(X, d.s.values, rcond=None); r = d.s.values - X @ b
    se = np.sqrt(np.diag(la.inv(X.T @ X)) * r.var() * len(r) / (len(r) - X.shape[1]))
    print(f"{name:12s} n={len(d)} EUR/MWh per 1σ: load {b[0]:+.2f} (t {b[0]/se[0]:+.1f}), solar {b[1]:+.2f} (t {b[1]/se[1]:+.1f}); std load {d.a_load.std():.0f} MW solar {d.a_solar.std():.0f} MW")
ols(H, "history"); ols(F[F.cap == 20], "live20"); ols(F[F.cap == 60], "live60")
