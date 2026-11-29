"""s_clearsky: physical clear-sky ceiling + PRE-REGISTERED increments (written before any increment result).

Geometry: NOAA sun (bot/solar_geometry.solar_minutes/projected_sun), site (lat,lon,horizon) fitted on daily first/last
hours with realised>50 MW using data < 2026-05-01 only (fixed thereafter). Ceiling cs(t) = A(D)*mean(sun^1.4 over 4 subhours),
A(D) = 98th pct of realised/sun^1.4 over D-62..D-2 hours with sun>0.2 (lag>=2, tracks installed capacity).
k = da_view / cs.
Configs (cell means of err = realised-da_view in GW, expanding walk-forward, only days <= D-2, shrink n/(n+100),
G = 40 MW/GW * cap/180, |dq|<=G, |q0+dq|<=cap, hours with sun>0):
 H1 KBIN : cell = k bin [0,.2,.4,.7,.9,inf) x hour-group(sun elev bin: <.3,.3-.6,>=.6). dq = -G*E[err|cell]
 H2 DISP : cell = disp=std(providers)/cs bin [0,.05,.1,.2,inf) x k bin(<.7,>=.7). dq = -G*E[err|cell]
 H3 SHOU : cell = elev bin (0-.15,.15-.3) x AM/PM, only shoulder hours (sun<.3). dq = -G*E[err|cell]
All net of nothing (raw conditional mean incl. overall bias). Scoring via t_solar_hunt harness (proxy + reclear).
"""
import sys, numpy as np, pandas as pd
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import importlib.util
spec = importlib.util.spec_from_file_location("sg", ROOT / "bot/solar_geometry.py")
# avoid bot imports: copy the two pure functions
src = (ROOT / "bot/solar_geometry.py").read_text()
from collections.abc import Sequence
ns = {"np": np, "pd": pd, "Sequence": Sequence}
exec(src[src.index("def solar_minutes"):src.index("@lru_cache(maxsize=1)")], ns)
solar_minutes, elevation_sine, projected_sun = ns["solar_minutes"], ns["elevation_sine"], ns["projected_sun"]
from scipy.optimize import least_squares

d = pd.read_parquet(ROOT / "research/t_solar_hunt/panel.parquet")
d = d[d.t.notna()].reset_index(drop=True)
# --- fit site on edges (hour start + 30 min midpoint is the hour's centre); use data < 2026-05-01
tr = d[(d.t < "2026-05-01") & (d.sa > 50)]
e = tr.groupby(tr.day).t.agg(["min", "max"])
first = e["min"]; last = e["max"] + pd.Timedelta(minutes=60)  # first active hour start, last active hour end
ang = solar_minutes(pd.concat([first, last]), (0.0,))
site = tuple(least_squares(lambda s: (elevation_sine(ang, s[0], s[1]) - np.sin(np.deg2rad(s[2]))).ravel(),
             [50, 0, -1], bounds=([20, -45, -8], [70, 45, 8]), loss="soft_l1", f_scale=0.02).x)
print("site", np.round(site, 2))
sun = projected_sun(solar_minutes(d.t, (7.5, 22.5, 37.5, 52.5)), site)
d["sun"] = np.mean(sun, axis=1)
d["g"] = np.mean(sun ** 1.4, axis=1)
# --- A(D): lag>=2 trailing 60d 98th pct of sa/g
days = sorted(d.day.unique()); di = {x: i for i, x in enumerate(days)}
d["di"] = d.day.map(di)
ok = (d.sun > 0.2) & (d.sa > 0)
ratio = (d.sa / d.g).where(ok)
daily = ratio.groupby(d.di).quantile(0.98)
A = {}
for i in range(len(days)):
    w = ratio[(d.di >= i - 62) & (d.di <= i - 2)].dropna()
    A[i] = w.quantile(0.98) if len(w) > 200 else np.nan
d["A"] = d.di.map(A)
d["cs"] = d.A * d.g
day_on = d.sun > 0
d["k"] = (d.sd / d.cs).where(day_on & (d.cs > 100))
d["disp"] = d[[f"sp{i}" for i in range(4)]].std(axis=1) / d.cs
d["err"] = (d.sa - d.sd) / 1000.0
d["capm"] = np.where(d.day < "2026-11-23", 60.0, 180.0)
d["q0"] = d.q0.fillna(0.0)
kb = pd.cut(d.k, [0, .2, .4, .7, .9, np.inf], labels=False, include_lowest=True)
eb = pd.cut(d.sun, [0, .3, .6, 1.01], labels=False)
d["c1"] = np.where(kb.notna() & eb.notna(), kb * 10 + eb, np.nan)
dbn = pd.cut(d.disp, [0, .05, .1, .2, np.inf], labels=False, include_lowest=True)
d["c2"] = np.where(dbn.notna() & d.k.notna(), dbn * 10 + (d.k >= .7), np.nan)
sb = pd.cut(d.sun, [0, .15, .3], labels=False)
d["c3"] = np.where(sb.notna() & d.k.notna(), sb * 10 + (d.h >= 12), np.nan)


def wf(cell):
    """expanding cell mean using days <= D-2, shrunk n/(n+100)."""
    out = np.full(len(d), np.nan)
    g = pd.DataFrame({"di": d.di, "c": cell, "e": d.err}).dropna()
    s = g.groupby(["di", "c"]).e.agg(["sum", "count"]).unstack(fill_value=0)
    cs_ = s["sum"].cumsum(); cn = s["count"].cumsum()
    cs_ = cs_.reindex(range(len(days))).ffill().fillna(0); cn = cn.reindex(range(len(days))).ffill().fillna(0)
    mu = (cs_ / (cn + 100)).shift(2).fillna(0)  # sum/(n+100) = mean*n/(n+100); lag 2 days
    m = ~np.isnan(cell)
    out[m] = [mu.at[i, c] for i, c in zip(d.di[m], cell[m])]
    return out


G = 40.0 * d.capm / 180.0
for c, name in [("c1", "H1_KBIN"), ("c2", "H2_DISP"), ("c3", "H3_SHOU")]:
    sig = pd.Series(wf(d[c].to_numpy()), index=d.index)
    d["sig_" + name] = sig
    dq = (-G * sig).fillna(0).clip(-G, G)
    d[name] = (d.q0 + dq).clip(-d.capm, d.capm) - d.q0
d.to_parquet(HERE / "x.parquet")
# screen: error by k bin per era/season (descriptive)
d["era"] = np.where(d.day < "2026-11-23", "R2", "R3")
d["summer"] = d.t.dt.month.between(4, 9)
print(d[d.k.notna()].groupby(["era", "summer", kb]).agg(err=("err", "mean"), s=("s", "mean"), n=("err", "size")).round(2))
