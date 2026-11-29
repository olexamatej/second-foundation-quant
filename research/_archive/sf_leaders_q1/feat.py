"""Gate-legal day-level tilt features, identical for live briefs and the 2023-24 archive.

loadz(D)    = mean_h load forecast blend (4 providers) of D − mean of the same day-means over D-14..D-1, / SCALE_L
netloadz(D) = same for load − wind − solar
wkend(D)    = 1 if UTC delivery day is Sat/Sun
All inputs are the day's own forecasts (in the gate brief) and earlier days' forecasts. No DA or settled data of D.
SCALE_* are fixed from the 2023-07..2024-12 archive (std of the raw deviation) so live uses no live statistics.
"""
import glob
import numpy as np, pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def day_feats(H: pd.DataFrame) -> pd.DataFrame:
    """H: hourly rows indexed by delivery_utc with load/wind/solar_forecaster_1..4 columns."""
    g = lambda tech: H[[f"{tech}_forecaster_{i}" for i in range(1, 5)]].mean(axis=1)
    x = pd.DataFrame({"load": g("load"), "netload": g("load") - g("wind") - g("solar")})
    d = x.groupby(x.index.floor("D")).mean()
    out = pd.DataFrame(index=d.index)
    for c in ("load", "netload"):
        out[c + "_dev"] = d[c] - d[c].shift(1).rolling(14, min_periods=5).mean()
    out["wkend"] = (out.index.dayofweek >= 5).astype(float)
    return out


def hist_hourly():
    fs = sorted(glob.glob(str(ROOT / "data/history/*/outlook_hourly/*.parquet")))
    H = pd.concat([pd.read_parquet(f) for f in fs]).drop_duplicates("delivery_utc").set_index("delivery_utc").sort_index()
    return H


def live_hourly():
    import sys; sys.path.insert(0, str(ROOT / "research/sf60_refit2")); import livedata as ld
    out, _, _ = ld.round_data()
    H = pd.DataFrame(list(out.values()))
    H.index = pd.to_datetime(H.delivery_utc, utc=True); return H.sort_index()


_HD = None


def scales():
    global _HD
    if _HD is None: _HD = day_feats(hist_hourly())
    h = _HD.loc["2023-07-01":"2024-12-31"]
    return {"load": h.load_dev.std(), "netload": h.netload_dev.std()}


def standardized(D):
    sc = scales()
    return D.assign(loadz=D.load_dev / sc["load"], netloadz=D.netload_dev / sc["netload"])


def tilt(name, days, D):
    """Additive Ŝ shift per delivery day for variant name; days = array of day timestamps (floor D, tz UTC)."""
    if name == "base": return np.zeros(len(days))
    v = D.reindex(days)
    if name.startswith("ld"): return float(name[2:]) * np.nan_to_num(v.loadz.to_numpy())
    if name.startswith("nl"): return float(name[2:]) * np.nan_to_num(v.netloadz.to_numpy())
    if name.startswith("we"): return float(name[2:]) * v.wkend.to_numpy()
    raise ValueError(name)
