"""Live test: does team net DA position move the realised price? GET-cache only, no API calls."""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from teams import CACHE, flows, team_orders  # noqa: E402

W = {"solar": (0.366, 0.069, 0.377, 0.188), "wind": (0.664, 0.212, 0.054, 0.070), "load": (.25, .25, .25, .25)}
HIST = next((ROOT / "data/history").glob("*/"))


def view(o: pd.DataFrame) -> pd.DataFrame:
    v = pd.DataFrame(index=o.index)
    for t, w in W.items():
        v[t] = sum(w[i] * o[f"{t}_forecaster_{i+1}"] for i in range(4))
    v["thermal"] = o["thermal_announced_mw"]
    return v


def deltas(o: pd.DataFrame, act: pd.DataFrame) -> pd.DataFrame:
    v = view(o)
    return pd.DataFrame({"dS": act.solar_mw - v.solar, "dW": act.wind_mw - v.wind,
                         "dL": act.demand_mw - v.load, "dT": act.thermal_available_mw - v.thermal})


def fit_history() -> tuple[np.ndarray, float]:
    ph = pd.concat(pd.read_parquet(f) for f in sorted(HIST.glob("prices_hourly/*.parquet")))
    ph = ph.dropna(subset=["spread_eur_mwh"])
    X = deltas(ph, ph)
    A = np.c_[np.ones(len(X)), X.values]
    beta, *_ = np.linalg.lstsq(A, ph.spread_eur_mwh.values, rcond=None)
    res = ph.spread_eur_mwh.values - A @ beta
    return beta, float(res.std())


def live_frame() -> pd.DataFrame:
    mk, rf, ol, own = [], [], [], []
    for f in sorted(CACHE.glob("data_*.json")):
        d = json.loads(f.read_text())
        mk += d["market"]; rf += d["realised_fundamentals"]; ol += d["outlook"]; own += d["own_results"]
    key = "delivery_start"
    df = (pd.DataFrame(mk).drop_duplicates(key).set_index(key)
          .join(pd.DataFrame(rf).drop_duplicates(key).set_index(key)[["solar_mw", "wind_mw", "demand_mw", "thermal_available_mw"]])
          .join(pd.DataFrame(ol).drop_duplicates(key).set_index(key).filter(regex="forecaster|announced")))
    o = pd.DataFrame(own).drop_duplicates(key).set_index(key)
    df["own_net"] = o["net_energy_mwh"].reindex(df.index).fillna(0.0)
    df = df[df.realised_available.astype(bool)].dropna(subset=["settlement_price_eur_mwh"])
    return df


def cap_bias() -> dict[int, float]:
    """Zero-team D(1200) - load blend by UTC hour (2024), sd ~38 MW: measurement noise of the cap bucket."""
    h = pd.concat(pd.read_parquet(f) for f in sorted(HIST.glob("day_ahead_curves/2024-*.parquet")))
    top = h[h.price_eur_mwh >= 1199.99].groupby("delivery_utc").cumulative_demand_mw.last()
    o = pd.concat(pd.read_parquet(f) for f in sorted(HIST.glob("outlook_hourly/2024-*.parquet"))).set_index("delivery_utc")
    e = top - view(o)["load"].reindex(top.index)
    return e.groupby(e.index.hour).mean().to_dict()


def team_frame(df: pd.DataFrame) -> pd.DataFrame:
    load = view(df)["load"]
    cb = cap_bias()
    out = []
    for f in sorted(CACHE.glob("curves_*.json")):
        cv = json.loads(f.read_text())
        prods = [p for p in cv["products"] if p["delivery_start"] in load.index]
        if not prods:
            continue
        orders = team_orders(prods, load.to_dict(), cb)
        orders.to_csv(HERE / "cache" / f"orders_{f.stem[7:]}.csv", index=False)
        out.append(flows(prods, orders))
    return pd.concat(out).set_index("delivery_start")


def ols(y, X, names):
    A = np.c_[np.ones(len(y)), X]
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    e = y - A @ b
    n, k = A.shape
    XtXi = np.linalg.inv(A.T @ A)
    se = np.sqrt(np.diag(XtXi) * (e @ e) / (n - k))
    # HC1 robust
    meat = (A * e[:, None]).T @ (A * e[:, None])
    se_r = np.sqrt(np.diag(XtXi @ meat @ XtXi) * n / (n - k))
    return pd.DataFrame({"coef": b, "se": se, "se_hc1": se_r}, index=["const"] + names), float(e.std()), n


def day_cluster_se(y, X, days):
    A = np.c_[np.ones(len(y)), X]
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    e = y - A @ b
    XtXi = np.linalg.inv(A.T @ A)
    meat = sum(np.outer(A[days == d].T @ e[days == d], A[days == d].T @ e[days == d]) for d in np.unique(days))
    G = len(np.unique(days))
    return np.sqrt(np.diag(XtXi @ meat @ XtXi) * G / (G - 1))


def main() -> None:
    beta, sd_h = fit_history()
    print("history hourly fit [const,dS,dW,dL,dT]:", np.round(beta, 4), "resid sd", round(sd_h, 2))
    df = live_frame()
    tf = team_frame(df)
    df = df.join(tf, how="inner")
    X = deltas(df, df)
    df["pred"] = np.c_[np.ones(len(X)), X.values] @ beta
    df["spread"] = df.settlement_price_eur_mwh - df.day_ahead_price_eur_mwh
    df["resid"] = df.spread - df.pred
    df["team_net_lim"] = df.buy_filled - df.sell_filled           # limit orders only, excl. cap bucket
    df["team_net"] = df.team_net_lim + df.buy_cap_est             # incl. estimated buys at 1200
    df["day"] = pd.to_datetime(df.index).date.astype(str)
    df["da_err"] = df.da_curve - df.day_ahead_price_eur_mwh
    df.to_csv(HERE / "cache" / "live_hours.csv")
    print("n hours", len(df), "days", df.day.nunique(), "max |DA curve - API DA|", df.da_err.abs().max().round(4))
    print(df[["team_net", "team_net_lim", "buy_cap_est", "sell_total", "own_net", "resid", "spread"]].describe().round(2))
    days = df.day.values
    for name in ["team_net", "team_net_lim", "own_net"]:
        r, s, n = ols(df.resid.values, df[[name]].values, [name])
        cl = day_cluster_se(df.resid.values, df[[name]].values, days)
        print(f"\nresid ~ {name}: n={n} resid sd={s:.2f}\n", r.round(5).to_string(), "\n cluster(day) se:", np.round(cl, 5))
    y = df.resid.values
    Xc = df[["team_net_lim", "buy_cap_est"]].values
    r, s, n = ols(y, Xc, ["team_net_lim", "buy_cap_est"])
    print("\nresid ~ limit flow + cap bucket:\n", r.round(5).to_string(), "\n cluster:", np.round(day_cluster_se(y, Xc, days), 5))
    df["lag"] = df.resid.shift(1).where(df.day == df.day.shift(1))
    d2 = df.dropna(subset=["lag"])
    for name in ["team_net", "team_net_lim"]:
        r, s, n = ols(d2.resid.values, d2[[name, "lag"]].values, [name, "lag"])
        print(f"\nAR(1) resid ~ {name} + lag (n={n}):\n", r.round(5).to_string(),
              "\n cluster:", np.round(day_cluster_se(d2.resid.values, d2[[name, "lag"]].values, d2.day.values), 5))
    D = pd.get_dummies(df.day).values.astype(float)
    for name in ["team_net", "team_net_lim"]:
        A = np.c_[df[name].values, D]
        b, *_ = np.linalg.lstsq(A, y, rcond=None); e = y - A @ b
        se = np.sqrt(np.linalg.inv(A.T @ A)[0, 0] * (e @ e) / (len(y) - A.shape[1]))
        print(f"day FE resid ~ {name}: {b[0]:.5f} ± {se:.5f}")
    # free re-fit of fundamentals + team flow (robustness)
    Z = np.c_[X.values, df.team_net.values]
    r, s, n = ols(df.spread.values, Z, ["dS", "dW", "dL", "dT", "team_net"])
    print("\nspread ~ deltas + team_net (free refit on live):\n", r.round(5).to_string(), "resid sd", round(s, 2))
    # model fit check: live resid sd vs history
    print("live resid sd", df.resid.std().round(2), "mean", df.resid.mean().round(2), "history sd", round(sd_h, 2))
    by = df.groupby("day")[["team_net", "own_net", "resid"]].mean().round(2)
    print(by)


if __name__ == "__main__":
    main()
