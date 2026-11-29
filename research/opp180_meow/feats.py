"""Gate-legal hourly features. Spread-based ones use realised spreads up to D-2 only (lag1 kept -> shift 2 days)."""
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; D = ROOT / "data/opp180_meow"

def build():
    h = pd.read_parquet(D / "hourly.parquet").copy()
    dm = lambda c: h.groupby("day")[c].transform("mean")
    h["one"] = 1.0
    h["us"] = h.q_us / 180.0                                  # our live book (fraction of cap)
    h["sol_shape"] = (h.solar_mean - dm("solar_mean")) / 1000  # GW
    h["sol_lvl"] = dm("solar_mean") / 1000
    h["wind_lvl"] = dm("wind_mean") / 1000
    h["wind_shape"] = (h.wind_mean - dm("wind_mean")) / 1000
    h["load_shape"] = (h.load_mean - dm("load_mean")) / 1000
    h["resid_lvl"] = (dm("load_mean") - dm("wind_mean") - dm("solar_mean")) / 1000
    h["fd"] = (h.wind_deveq + h.solar_deveq + h.load_deveq) / 10   # per 10 EUR
    h["fd_lvl"] = dm("fd"); h["fd_shape"] = h.fd - h.fd_lvl
    h["w4"] = h.wind_dev4 / 10
    h["th_lvl"] = (dm("th_ann") - h.th_ann.mean()) / 1000
    # spread history (D-2 and earlier)
    dmean = h.groupby("day").y.mean()
    days = pd.Index(sorted(h.day.unique())); dd = pd.to_datetime(days)
    dser = pd.Series(dmean.reindex(days).values, index=dd).asfreq("D")
    hy = h.pivot_table(index="day", columns="hour", values="y"); hy.index = pd.to_datetime(hy.index); hy = hy.asfreq("D")
    shp = hy.sub(hy.mean(axis=1), axis=0)
    sh14 = shp.rolling(14, min_periods=7).mean().shift(2)
    m7 = dser.rolling(7, min_periods=4).mean().shift(2)
    m14 = dser.rolling(14, min_periods=7).mean().shift(2)
    key = pd.to_datetime(h.day)
    h["shape14"] = [sh14.at[k, hr] if k in sh14.index else np.nan for k, hr in zip(key, h.hour)]
    h["shape14"] = h.shape14 / 10
    h["mom7"] = np.sign(m7.reindex(key).values)
    h["mom7v"] = m7.reindex(key).values / 10
    h["mom14v"] = m14.reindex(key).values / 10
    for b, (a, z) in {"b_night": (0, 5), "b_morn": (6, 9), "b_sol": (10, 15), "b_eve": (16, 20), "b_late": (21, 23)}.items():
        h[b] = ((h.hour >= a) & (h.hour <= z)).astype(float)
    return h

def team_panel(h, team):
    tm = pd.read_parquet(D / "teams.parquet")
    p = tm[tm.team == team].set_index("day").pnl
    return p
