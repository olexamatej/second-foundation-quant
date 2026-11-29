"""Do the leader-loaded gate-legal fundamentals predict the spread, by era?

Eras: hist 2023-24 (archive, no teams), r2 (60 MW, VM API), r3 (180 MW, VM API).
Features are the same gate-legal constructs as explain.py, rebuilt from the
archive's gate forecasts + announced thermal for 2023-24.
Prints day-level slope of day-mean spread on z(x) (z within era) and hourly
corr(x, spread), plus within-month versions (removes seasonal level).
"""
import glob
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data/lead180_fund"
W = {"solar": [0.366, 0.069, 0.377, 0.188], "wind": [0.664, 0.212, 0.054, 0.07], "load": [0.25] * 4}
C = {"wind": -0.0191, "solar": -0.0195, "load": 0.0211}


def hist_hourly() -> pd.DataFrame:
    base = glob.glob(str(ROOT / "data/history/*/prices_hourly"))[0]
    d = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(base + "/*.parquet"))])
    h = pd.DataFrame({"t": d.delivery_utc, "spread": d.spread_eur_mwh.values,
                      "thermal_ann": d.thermal_announced_mw.values,
                      "thermal_err": (d.thermal_available_mw - d.thermal_announced_mw).values})
    h["hour"] = h.t.dt.hour
    h["day"] = h.t.dt.strftime("%Y-%m-%d")
    real = {"wind": d.wind_mw.values, "solar": d.solar_mw.values, "load": d.demand_mw.values}
    for t in ("wind", "solar", "load"):
        P = d[[f"{t}_forecaster_{k}" for k in range(1, 5)]].values
        view = P @ np.array(W[t])
        h[f"{t}_view"] = view
        h[f"{t}_real"] = real[t]
        h[f"{t}_sd"] = P.std(axis=1)
        for k in range(4):
            h[f"{t}_dev{k+1}"] = C[t] * (P[:, k] - view)
        h[f"{t}_deveq"] = C[t] * (P.mean(axis=1) - view)
        h[f"{t}_ex"] = C[t] * (real[t] - view)
    return h.reset_index(drop=True)


def add_feats(h: pd.DataFrame) -> pd.DataFrame:
    h = h.copy()
    h["fund_deveq"] = h.wind_deveq + h.solar_deveq + h.load_deveq
    h["resid_load"] = h.load_view - h.wind_view - h.solar_view
    h["net_margin"] = h.thermal_ann - h.resid_load
    h["solar_lvl"] = h.solar_view
    h["wind_lvl"] = h.wind_view
    h["load_lvl"] = h.load_view
    h["m"] = h.day.str[:7]
    return h


FEATS = ["thermal_ann", "net_margin", "resid_load", "solar_lvl", "wind_lvl", "load_lvl",
         "wind_deveq", "solar_deveq", "load_deveq", "fund_deveq",
         "wind_dev1", "wind_dev4", "load_dev2", "load_dev4", "solar_sd", "wind_sd"]


def tstat(x, y):
    x = (x - x.mean()) / x.std()
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    XtX = np.linalg.inv(X.T @ X)
    V = XtX @ (X.T * e**2) @ X @ XtX
    return b[1], b[1] / np.sqrt(V[1, 1])


def report(tag, h):
    h = add_feats(h[h.spread.notna()])
    d = h.groupby("day")[FEATS + ["spread", "wind_ex", "thermal_err"]].mean()
    d["m"] = d.index.str[:7]
    dm = d.groupby("m")[FEATS + ["spread"]].transform(lambda s: s - s.mean())
    print(f"\n== {tag}: {len(d)} days {d.index.min()}..{d.index.max()}")
    print(f"  {'feat':12s} {'day b/SD':>9s} {'t':>5s} | {'wm b':>6s} {'t':>5s} | {'hr corr':>7s} | {'corr wind_ex':>11s}")
    rows = {}
    for c in FEATS:
        b, t = tstat(d[c].values, d.spread.values)
        bw, tw = tstat(dm[c].values, dm.spread.values)
        hc = np.corrcoef(h[c], h.spread)[0, 1]
        cw = np.corrcoef(d[c], d.wind_ex)[0, 1]
        rows[c] = (b, t, bw, tw, hc)
        print(f"  {c:12s} {b:+9.2f} {t:+5.1f} | {bw:+6.2f} {tw:+5.1f} | {hc:+7.3f} | {cw:+11.2f}")
    return rows


def main():
    hist = hist_hourly()
    eras = {"hist23": hist[hist.day < "2024-01-01"], "hist24": hist[hist.day >= "2024-01-01"],
            "r2": pd.read_parquet(OUT / "r2_hourly.parquet"), "r3": pd.read_parquet(OUT / "r3_hourly.parquet")}
    for k in ("r2", "r3"):
        eras[k]["day"] = eras[k]["day"].astype(str)
    eras["r2a_2025"] = eras["r2"][eras["r2"].day < "2026-01-01"]
    eras["r2b_2026"] = eras["r2"][eras["r2"].day >= "2026-01-01"]
    # winter-only (Nov-Mar) views
    for k in ("hist23", "hist24", "r2"):
        e = eras[k]
        eras[k + "_winter"] = e[e.day.str[5:7].isin(["11", "12", "01", "02", "03"])]
    res = {k: report(k, v) for k, v in eras.items()}
    pd.to_pickle(res, OUT / "predict_res.pkl")
    hist.to_parquet(OUT / "hist_hourly.parquet")


if __name__ == "__main__":
    main()
