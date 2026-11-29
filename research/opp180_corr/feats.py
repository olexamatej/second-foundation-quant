"""Gate-legal per-hour position features f_k(d,h) (all known before the D-1 12:00 gate; spreads only to D-2)."""
import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
BLK = {"night": range(0, 6), "morn": range(6, 10), "solar": range(10, 16), "eve": range(16, 21), "late": range(21, 24)}

def fc_dev(days):
    """consensus-minus-DA-view implied spread (EUR/MWh): forecasters' mean vs the DA view (the provider blend)."""
    fc = pd.read_parquet(ROOT / "data/opp180_corr/fc_r3.parquet")
    fc["dev"] = (-0.0191 * (fc.wind_mean - fc.wind_da) - 0.0195 * (fc.solar_mean - fc.solar_da)
                 + 0.0211 * (fc.load_mean - fc.load_da))
    fc["wind"] = fc.wind_da / 1000
    return (fc.pivot(index="day", columns="h", values="dev").reindex(days),
            fc.pivot(index="day", columns="h", values="wind").reindex(days))

def build(S, days, with_fc=True):
    """dict name -> days x 24 matrix."""
    n = len(days); f = {}
    for b, hs in BLK.items():
        m = np.zeros((n, 24)); m[:, list(hs)] = 1; f["blk_" + b] = m
    sh = S.shift(2).rolling(14, min_periods=7).mean()            # trailing 14d hour profile ending D-2
    shp = sh.sub(sh.mean(axis=1), axis=0).reindex(days).values / 10   # hour shape, per 10 EUR
    f["shape14"] = np.nan_to_num(shp)
    lvl = S.mean(axis=1).shift(2).rolling(7, min_periods=3).mean().reindex(days).values / 10
    f["mom7"] = np.nan_to_num(np.repeat(lvl[:, None], 24, 1))     # trailing 7d level (per 10 EUR), all-day
    if with_fc:
        dev, wind = fc_dev(days)
        f["fcdev"] = np.nan_to_num(dev.values / 10)               # per 10 EUR/MWh
        w = wind.values; f["wind_lvl"] = np.nan_to_num(np.repeat(np.nanmean(w, 1, keepdims=True), 24, 1) - 4)  # GW vs 4
    return f

def X(S, days, f):
    s = S.reindex(days).values
    return pd.DataFrame({k: (v * s).sum(1) for k, v in f.items()}, index=days)

def ols(Xm, y):
    Xv = Xm.values if hasattr(Xm, "values") else Xm
    b, *_ = np.linalg.lstsq(Xv, y, rcond=None); r = y - Xv @ b
    se = np.sqrt(np.clip(np.diag(np.linalg.pinv(Xv.T @ Xv)) * r.var(ddof=Xv.shape[1]), 1e-18, None))
    return b, b / se, 1 - r.var() / y.var()
