"""Does the crowd's net flow move realised beyond its DA effect? (live 20 MW, 2025-01..05-11)

spread_live − pred_hist = (zero-team noise) + dR − dDA, with dDA = DA − DA without the identified teams (mech.py strip).
So y = resid + d_team ≈ noise + dR (realised move only). Physics hypothesis: dR = −0.0195·net_flow (crowd sell → +).
Daily regressions with gate-legal controls for the obvious confounder (the crowd sells after a selling day and the spread
is autocorrelated): lag-1 day mean spread and lag-1 day mean residual, plus month FE. Also within-day (day FE), and
the "crowd era" test: same lag-1 sign condition, Jan–Feb (no cluster) vs Mar–May (5–10 full sellers).

  .venv/bin/python research/crowd180/realised.py   # needs out/mech_strip.csv and research/crowd_live/out/hours.csv
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def ols(y, X, cluster=None):
    X = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    XtXi = np.linalg.pinv(X.T @ X)
    if cluster is None:
        meat = (X * e[:, None]).T @ (X * e[:, None])
    else:
        meat = np.zeros((X.shape[1],) * 2)
        for g in np.unique(cluster):
            s = (X[cluster == g] * e[cluster == g, None]).sum(0)
            meat += np.outer(s, s)
    se = np.sqrt(np.diag(XtXi @ meat @ XtXi))
    return b, se


def main() -> None:
    h = pd.read_csv(ROOT / "research/crowd_live/out/hours.csv", parse_dates=["delivery_start"])
    st = pd.read_csv(HERE / "out/mech_strip.csv", parse_dates=["t"])
    h = h.merge(st[["t", "da", "da_nolim", "da_noteam"]], left_on="delivery_start", right_on="t", how="inner")
    h["d_team"] = h.da - h.da_noteam
    h["yR"] = h.resid + h.d_team  # realised-only move
    h = h.dropna(subset=["yR", "others"])
    cl = pd.read_csv(HERE / "out/mech_strip_days.csv")[["day", "n_fsell", "n_fbuy"]]
    d = h.groupby("day").agg(yR=("yR", "mean"), resid=("resid", "mean"), dDA=("d_team", "mean"), F=("others", "mean"),
                             spread=("spread", "mean")).reset_index().merge(cl, on="day", how="left")
    d["l_spread"] = d.spread.shift(1)
    d["l_yR"] = d.yR.shift(1)
    d["month"] = d.day.str[5:7]
    d = d.dropna()
    M = pd.get_dummies(d.month, drop_first=True).astype(float).values
    print(f"days {len(d)}; daily mean F (others net, MW/h) {d.F.mean():+.0f} sd {d.F.std():.0f}; mean dDA {d.dDA.mean():+.2f}")
    for name, X in (("yR ~ F", d[["F"]].values),
                    ("yR ~ F + lag spread + lag yR", d[["F", "l_spread", "l_yR"]].values),
                    ("yR ~ F + lags + month FE", np.column_stack([d[["F", "l_spread", "l_yR"]].values, M])),
                    ("yR ~ n_fsell − n_fbuy + lags + month", np.column_stack([(d.n_fsell - d.n_fbuy).values, d[["l_spread", "l_yR"]].values, M]))):
        b, se = ols(d.yR.values, X)
        print(f"{name:40s} coef {b[1]:+.4f} ± {se[1]:.4f}  (t {b[1] / se[1]:+.2f})")
    # within-day hourly, day FE
    hh = h.copy()
    hh["yRd"] = hh.yR - hh.groupby("day").yR.transform("mean")
    hh["Fd"] = hh.others - hh.groupby("day").others.transform("mean")
    b, se = ols(hh.yRd.values, hh[["Fd"]].values, cluster=hh.day.values)
    print(f"{'within-day yR ~ F (day FE, cluster day)':40s} coef {b[1]:+.4f} ± {se[1]:.4f}")
    # crowd era: condition on lag-1 day sign
    d["lag_sign"] = np.sign(d.l_spread)
    d["era"] = np.where(d.month <= "02", "Jan-Feb", "Mar-May")
    print("\nmean yR (realised-only residual, EUR/MWh) and dDA by era × lag-1 sign:")
    print(d.groupby(["era", "lag_sign"]).agg(days=("yR", "size"), F=("F", "mean"), n_fsell=("n_fsell", "mean"),
                                             yR=("yR", "mean"), yR_se=("yR", lambda x: x.std() / np.sqrt(len(x))),
                                             dDA=("dDA", "mean"), resid=("resid", "mean")).round(2).to_string())
    a = d[(d.era == "Mar-May") & (d.lag_sign < 0)]
    print(f"\nsell-cluster days (Mar-May, lag<0): F {a.F.mean():+.0f} MW/h → physics dR = {-0.0195 * a.F.mean():+.2f}, "
          f"observed yR {a.yR.mean():+.2f} ± {a.yR.std() / np.sqrt(len(a)):.2f}")
    d.to_csv(HERE / "out/realised_days.csv", index=False)


if __name__ == "__main__":
    main()
