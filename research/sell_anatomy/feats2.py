"""Round 2 copy of feats.py on /tmp/sell_anat2 (r3 to 2027-12-09). Gate-legal day features (decision at D-1 12:00 UTC) for the sell-day fingerprint. Writes /tmp/sell_anat2/feat.parquet.

Known at the gate: D's provider forecasts + thermal announcement (D's brief), fixed DA weights -> DA view of D;
D-1's DA prices (auction cleared at D-2's gate); realised spreads/labels for D-2 and earlier (krejzac / settlement).
The lag1 feature y1m uses D-1 00..10 settled hours (t+1h <= gate), as the bot's lag1 overlay does; flagged separately.
"""
import numpy as np, pandas as pd
m = pd.read_parquet("/tmp/sell_anat2/hours.parquet"); D = pd.read_parquet("/tmp/sell_anat2/days.parquet")
C = {"wind": -0.01, "solar": -0.01, "load": 0.01}   # sign only: more wind/solar -> lower RT vs DA, more load -> higher
g = m.groupby("day")
F = pd.DataFrame(index=D.index)
day_h = m[m.h.between(6, 23)].groupby("day")
F["shm"] = day_h.S.mean()
F["jz"] = g.z.first()
for t in ("wind", "solar", "load"):
    F[f"{t}_lvl"] = g[f"{t}_m"].mean() / 1000
    F[f"fd_{t}"] = (m[f"{t}_m"] - m[f"{t}_dav"]).groupby(m.day).mean() / 1000      # provider mean - DA view, GW
    F[f"sd_{t}"] = g[f"{t}_sd"].mean() / 1000                                       # forecaster disagreement, GW
F["fd_net"] = F.fd_load - F.fd_wind - F.fd_solar
F["nl_lvl"] = F.load_lvl - F.wind_lvl - F.solar_lvl
F["th"] = g.th.mean() / 1000
d_idx = pd.to_datetime(F.index)
def lag(s, k):
    s = s.copy(); s.index = pd.to_datetime(s.index) + pd.Timedelta(days=k); s.index = s.index.strftime("%Y-%m-%d")
    return s.reindex(F.index)
F["dth"] = F.th - lag(F.th, 1)
F["dnl"] = F.nl_lvl - lag(F.nl_lvl, 1)            # D vs D-1 forecast net load (both in briefs)
da = g.da.mean()
F["da1"] = lag(da, 1)                               # D-1 DA mean, known at D-1 gate
F["da_tr"] = F.da1 - lag(da.rolling(7, min_periods=4).mean(), 2)
F["da1_rng"] = lag(m.groupby("day").da.max() - m.groupby("day").da.min(), 1)
ym = g.y.mean(); sgn = (D.sy / D.say)
F["y2"] = lag(ym, 2)
F["sh2"] = lag(sgn, 2)                              # signed one-sidedness of D-2
F["sell2"] = lag((D.lab == "sell").astype(float), 2)
F["sellrate28"] = lag((D.lab == "sell").astype(float).rolling(28, min_periods=14).mean(), 2)
F["y1m"] = m[m.h <= 10].groupby("day").y.mean().pipe(lambda s: lag(s, 1))   # lag1-type
F["wkend"] = (d_idx.weekday >= 5).astype(float)
F["mon"] = (d_idx.weekday == 0).astype(float)
F["sdoy"], F["cdoy"] = np.sin(2 * np.pi * d_idx.dayofyear / 365.25), np.cos(2 * np.pi * d_idx.dayofyear / 365.25)
F["sell"] = (D.lab == "sell").astype(float); F["buy"] = (D.lab == "buy").astype(float)
F["ym"] = D.ym; F["per"] = D.per.astype(str).str[:2].replace({"ar": "arch"})
F["per4"] = D.per.astype(str)
F.to_parquet("/tmp/sell_anat2/feat.parquet")
print(F.describe().T.round(3).to_string())
