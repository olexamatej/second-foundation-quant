"""DA shift by all teams' orders, 20 vs 60 MW: da_live - da0_strip on released live curves (local caches).

Reuses research/sim_curves (curves.py, live.strip_teams) read-only. Difference: the limit-step size filter
(dS <= 20.001 in strip_teams, calibrated at 20 MW) is widened to the day's cap (60.001) via a local copy.
Weather (only load forecasts are used here) is GET from the dashboard into audit60/data/weather60.parquet.

  uv run python -I research/audit60/dashift.py
"""
from __future__ import annotations

import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "research/sim_curves"))
import curves as cv  # noqa: E402
import live as scl  # noqa: E402

DASH = "http://10.77.42.1/dashboard"
W = HERE / "data/weather60.parquet"


def weather() -> pd.DataFrame:
    if W.exists():
        return pd.read_parquet(W)
    rows = []
    for end in ("2025-05-31", "2025-07-30", "2025-09-10"):
        with urllib.request.urlopen(f"{DASH}/api/weather?source=live&end={end}&days=60", timeout=120) as r:
            w = json.load(r)
        for h in w["hours"]:
            r = {"delivery_utc": h["delivery_utc"], "thermal_announced_mw": h["thermal"]["announced"]}
            for tech in ("solar", "wind", "load"):
                for i, v in enumerate(h[tech]["forecasters"], 1):
                    r[f"{tech}_forecaster_{i}"] = v
                r[f"{tech}_da_view"] = h[tech]["da_view"]
            rows.append(r)
    df = pd.DataFrame(rows).drop_duplicates("delivery_utc")
    df.index = pd.to_datetime(df.pop("delivery_utc"), utc=True)
    df.to_parquet(W)
    return df


def strip(products, cap):
    """sim_curves.live.strip_teams with the limit-step size filter set to the cap."""
    raw, sprice, dprice = {}, Counter(), Counter()
    for pr in products:
        p = np.asarray(pr["price_eur_mwh"], float)
        S = np.asarray(pr["cumulative_supply_mw"], float)
        D = np.asarray(pr["cumulative_demand_mw"], float)
        dS = np.diff(S, prepend=0.0)
        dD = D - np.r_[D[1:], 0.0]
        raw[pd.Timestamp(pr["delivery_start"])] = (p, S, D, dS, dD)
        for x in np.round(p[dS > 1e-6], 4):
            sprice[x] += 1
        for x in np.round(p[(dD > 1e-6) & (p < cv.CAP)], 4):
            dprice[x] += 1
    nh, out = len(raw), {}
    for t, (p, S, D, dS, dD) in raw.items():
        on = np.abs(p * 10 - np.round(p * 10)) < 1e-6
        pr4 = np.round(p, 4)
        sc = np.array([sprice[x] for x in pr4])
        dc = np.array([dprice[x] for x in pr4])
        team_s = (dS > 1e-6) & ((p < -89.85) | (on & ~((p >= -18.85) & (p <= -0.35))) | (~on & (sc <= 4) & (dS <= cap + 0.001)))
        team_d = (dD > 1e-6) & (p < cv.CAP) & (~on | (dc <= nh // 2))
        S2 = np.cumsum(np.where(team_s, 0.0, dS))
        D2 = np.cumsum(np.where(team_d, 0.0, dD)[::-1])[::-1]
        out[t] = (cv.split(p, S, D), cv.split(p, S2, D2), (dS * team_s).sum(), (dD * team_d).sum())
    return out


def main():
    w = weather()
    files = scl.curve_files()
    rows = []
    for d in sorted(files):
        if d < "2025-06-01":
            continue
        cap = 60.0 if d >= "2025-07-31" else 20.0
        for t, (full, s, sell, buy) in strip(json.loads(files[d].read_text())["products"], cap).items():
            if t not in w.index:
                continue
            _, load_f = cv.forecasts_row(w.loc[t])
            s0 = cv.Hour(s.res_p, s.res_mw, s.th_p, s.th_mw, s.el_p, s.el_mw, load_f)
            rows.append(dict(t=t, day=d, cap=cap, da_live=cv.clear_hour(full)[0], da0=cv.clear_hour(s0)[0],
                             cap_buy=full.cap_mw - load_f, sell_mw=sell, buy_lim=buy))
    df = pd.DataFrame(rows)
    df["shift"] = df.da_live - df.da0
    df["net"] = df.cap_buy + df.buy_lim - df.sell_mw
    df.to_parquet(HERE / "data/dashift.parquet")
    g = df.groupby("cap")
    print(g.agg(days=("day", "nunique"), shift=("shift", "mean"), shift_sd=("shift", "std"), net_mw=("net", "mean"),
                cap_buy=("cap_buy", "mean"), sells=("sell_mw", "mean"), buy_lim=("buy_lim", "mean")).round(2))
    dd = df.groupby(["cap", "day"]).agg(shift=("shift", "mean"), net=("net", "mean")).reset_index()
    for c, x in dd.groupby("cap"):
        b = np.polyfit(x.net, x["shift"], 1)[0] if len(x) > 3 else np.nan
        print(f"cap {c:.0f}: daily slope shift/net {b:.4f} EUR/MWh per MW (mechanics 0.0068-0.0086), daily shift sd {x['shift'].std():.2f}")


if __name__ == "__main__":
    main()
