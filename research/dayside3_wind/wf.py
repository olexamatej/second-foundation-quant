"""dayside3_wind walk-forward γ for the pre-registered additions (README): Ŝ' = Ŝ + γ_t · x.

  .venv/bin/python -I research/dayside3_wind/wf.py  -> data/dayside3_wind/cand.parquet
γ_t from OLS spread_h ~ 1 + Ŝ_h + x_h over hours 06..23 of days <= D-2, refit every 30 days.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "data/dayside3_wind"
CANDS = {"REN": "D_ren_share_mid", "WREV": "wrev", "WSKILL": "D_wskill"}
VARIANTS = {"wf_all": ("2023-07-01", 120), "wf_live": ("2025-01-01", 90)}


def frame():
    X = pd.read_parquet(D / "hours.parquet")
    d = pd.read_parquet(D / "days.parquet")
    X = X[X.index.hour >= 6].copy()
    day = X.index.floor("D")
    X["D_ren_share_mid"] = day.map(d.ren_share_mid).to_numpy()
    X["D_wskill"] = day.map(d.wskill).to_numpy()
    X["day"] = day
    return X[["day", "shat", "spread", "wrev", "D_ren_share_mid", "D_wskill"]]


def walk(X, col, start, min_days):
    ok = X.dropna(subset=["shat", "spread", col])
    ok = ok[ok.day >= pd.Timestamp(start, tz="UTC")]
    days = np.sort(X.day.unique())
    g = pd.Series(np.nan, index=pd.DatetimeIndex(days))
    tr_days = np.sort(ok.day.unique())
    last_fit, gam = None, np.nan
    for D_ in days:
        D_ = pd.Timestamp(D_)
        if last_fit is None or (D_ - last_fit).days >= 30:
            tr = ok[ok.day <= D_ - pd.Timedelta(days=2)]
            if tr.day.nunique() >= min_days:
                assert tr.day.max() <= D_ - pd.Timedelta(days=2)
                A = np.column_stack([np.ones(len(tr)), tr.shat, tr[col]])
                b, *_ = np.linalg.lstsq(A, tr.spread.to_numpy(), rcond=None)
                gam = b[2]
                last_fit = D_
        g[D_] = gam
    return g


def main():
    X = frame()
    out = X[["day", "shat", "spread"]].copy()
    for c, col in CANDS.items():
        for v, (start, md) in VARIANTS.items():
            g = walk(X, col, start, md)
            gh = X.day.map(g).to_numpy()
            add = np.nan_to_num(gh * X[col].to_numpy())
            out[f"s_{c}_{v}"] = out.shat + add
            out[f"g_{c}_{v}"] = gh
            gm = pd.Series(g).dropna()
            print(c, v, "γ by quarter:", gm.groupby(gm.index.to_period("Q")).mean().round(2).to_dict())
    out.to_parquet(D / "cand.parquet")


if __name__ == "__main__":
    main()
