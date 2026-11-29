"""Objective tool for the zero-team curve model.

  uv run python -I research/sim_curves/cli.py --self-check     # PASS/FAIL against history truth (exit 1 on FAIL)
  uv run python -I research/sim_curves/cli.py --day 2024-11-05 # hourly D-hat and 180 MW impact for one history day

Self-check truths (history archive, zero-team curves):
  1 recon      split()+assemble()+clear() reproduces the published DA exactly (max |err| < 1e-6) on every hour
  2 res_blend  renewable supply MW == W_SOLAR/W_WIND forecast blend, residual sd < 20 MW
  3 thermal    thermal (off-grid) supply MW == thermal_announced_mw, max |err| < 1 MW
  4 cap        1200-bucket demand == mean load forecast, residual sd < 60 MW
  5 dhat       gate-legal predicted D-hat (template D-2) MAE < 7 EUR on every 5th day
  6 control    the same with the forecasts of a different day (+7 d) has MAE > 1.5x of check 5 (the test can fail)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import curves as cv  # noqa: E402


def self_check() -> bool:
    hours, ph, q = cv.load_all()
    ts = [t for t in hours if t in ph.index]
    da = ph.loc[ts, "day_ahead_price_eur_mwh"].to_numpy()
    rec = np.array([cv.clear_hour(hours[t])[0] for t in ts])
    res = np.array([hours[t].res_mw.sum() for t in ts])
    th = np.array([hours[t].th_mw.sum() for t in ts])
    cap = np.array([hours[t].cap_mw for t in ts])
    f = [cv.forecasts_row(ph.loc[t]) for t in ts]
    blend = np.array([x[0] for x in f])
    load = np.array([x[1] for x in f])
    ok_ann = ph.loc[ts, "thermal_announced_mw"].to_numpy()

    days = sorted({t.floor("D") for t in hours})
    fuel = {d: cv.fuel_at(q, d) for d in days}
    err, err_ctl = [], []
    ph_shift = ph.copy()
    sh = ph.shift(-24 * 7)  # forecasts of D+7 placed on D (negative control)
    for c in [c for c in ph.columns if "forecaster" in c]:
        ph_shift[c] = sh[c]
    for D in days[::5]:
        for t, P in cv.predict_day(hours, ph, fuel, D).items():
            err.append(cv.clear_hour(P)[0] - ph.at[t, "day_ahead_price_eur_mwh"])
        if D + pd.Timedelta(days=8) <= days[-1]:
            for t, P in cv.predict_day(hours, ph_shift, fuel, D).items():
                err_ctl.append(cv.clear_hour(P)[0] - ph.at[t, "day_ahead_price_eur_mwh"])
    mae, mae_c = np.mean(np.abs(err)), np.nanmean(np.abs(err_ctl))
    checks = [
        ("recon", np.nanmax(np.abs(rec - da)), "<", 1e-6),
        ("res_blend", np.std(res - blend), "<", 20.0),
        ("thermal", np.max(np.abs(th - ok_ann)), "<", 1.0),
        ("cap", np.std(cap - load), "<", 60.0),
        ("dhat", mae, "<", 7.0),
        ("control", mae_c / mae, ">", 1.5),
    ]
    allok = True
    for name, v, op, thr in checks:
        ok = v < thr if op == "<" else v > thr
        allok &= bool(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name:10s} {v:10.4g} {op} {thr}")
    print(f"hours {len(ts)}, dhat n {len(err)} (control MAE {mae_c:.2f} vs {mae:.2f})")
    print("SELF-CHECK", "PASS" if allok else "FAIL")
    return allok


def day(D: str):
    hours, ph, q = cv.load_all()
    D = pd.Timestamp(D, tz="UTC")
    fuel = {d: cv.fuel_at(q, d) for d in [D - pd.Timedelta(days=k) for k in range(4)]}
    rows = []
    for t, P in cv.predict_day(hours, ph, fuel, D).items():
        rows.append(dict(t=t, dhat=cv.clear_hour(P)[0], da=ph.at[t, "day_ahead_price_eur_mwh"],
                         imp_buy180=cv.slope_at(P, "buy", 180.0), imp_sell180=cv.slope_at(P, "sell", 180.0)))
    print(pd.DataFrame(rows).set_index("t").round(2).to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("--day")
    a = ap.parse_args()
    if a.self_check:
        sys.exit(0 if self_check() else 1)
    if a.day:
        day(a.day)
