"""Attribute team day PnL to gate-legal day tilts (multivariate), r3 and r2.

PnL_d = c + a*S_d + g*|S_d| + sum_x b_x * z_x,d * S_d + e.
Attribution of tilt x over the window = b_x * sum_d z_x,d S_d (EUR).
Also prints tilt return R_x = mean_d z_x,d S_d (EUR/day per 1 MW per SD) by month.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
O = ROOT / "data/lead180_fund"
X = ["s_hat", "thermal_ann", "resid_load", "fund_deveq", "solar_lvl", "load_dev4"]
TEAMS = ["Shift Happens", "Mixstars", "Meow", "Pastikari", "Els Quantre Fantàstics",
         "fritezovane opice", "Gaians", "bahnaci.cz", "FIELD"]


def fit(y, cols):
    M = np.column_stack(cols)
    ok = np.isfinite(y) & np.isfinite(M).all(axis=1)
    b, *_ = np.linalg.lstsq(M[ok], y[ok], rcond=None)
    e = y[ok] - M[ok] @ b
    return b, 1 - e.var() / y[ok].var(), ok


def main(era):
    d = pd.read_parquet(O / f"{era}_daily_used.parquet")
    F = pd.read_parquet(O / f"{era}_feats.parquet").loc[d.index]
    Z = (F - F.mean()) / F.std()
    S = d.S.values
    print(f"\n######## {era}: {len(d)} days")
    print("tilt return R_x = mean z_x*S (EUR/day per MW/SD), by month (t over days)")
    m = d.index.str[:7]
    rows = {}
    for x in X:
        v = Z[x].values * S
        r = {"all": f"{v.mean():+6.0f}({v.mean() / v.std() * np.sqrt(len(v)):+4.1f})"}
        for mm in sorted(set(m)):
            vv = v[m == mm]
            r[mm] = f"{vv.mean():+6.0f}"
        rows[x] = r
    print(pd.DataFrame(rows).T.to_string())
    att = {}
    for t in TEAMS:
        y = d[f"pnl:{t}"].values
        cols = [np.ones(len(S)), S, np.abs(S)] + [Z[x].values * S for x in X]
        b, r2, ok = fit(y, cols)
        n = ok.sum()
        a = {"total": y[ok].sum(), "R2": r2, "const(shape)": b[0] * n, "a*S(long)": b[1] * S[ok].sum(),
             "g|S|(skill)": b[2] * np.abs(S[ok]).sum()}
        for i, x in enumerate(X):
            a[f"MW/SD {x}"] = b[3 + i]
            a[f"EUR {x}"] = b[3 + i] * (Z[x].values * S)[ok].sum()
        att[t] = a
    A = pd.DataFrame(att)
    with pd.option_context("display.float_format", "{:,.1f}".format, "display.width", 250):
        print(A.to_string())


if __name__ == "__main__":
    for era in sys.argv[1:] or ["r3", "r2"]:
        main(era)
