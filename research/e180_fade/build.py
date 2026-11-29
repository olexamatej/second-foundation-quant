"""Build the hourly panel for the crowd-fade study (read-only inputs, output under data/e180_fade/).

  .venv/bin/python -I research/e180_fade/build.py

Sources
- krejzac mirror data/krejzac/days: per day 24 spreads, DA, spread components (incl. residual), our net,
  and every team's implied_avg_mw (day level).
- Ŝ: data/dayside3_field/hourly.parquet `s` (2025-01..2026-10-21) overridden by runs/live/shat_final.jsonl
  (gate S_hat as logged by the live bot, to 2027-04-04).
- decoded crowd (other teams' filled DA MW per hour from released curves) from data/dayside3_field/hourly.parquet,
  20/60 MW eras only; used to validate the residual-based crowd proxy, never as a trading input.
- 2023-24 archive prices_hourly: spread and a residual recomputed with the dashboard's component constants
  (placebo era: no teams).
"""
from __future__ import annotations

import glob
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "e180_fade")
os.makedirs(OUT, exist_ok=True)
HIST = os.path.join(ROOT, "data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f/prices_hourly")


def live_panel() -> tuple[pd.DataFrame, pd.DataFrame]:
    H, D = [], []
    for f in sorted(glob.glob(os.path.join(ROOT, "data/krejzac/days/*.json"))):
        d = json.load(open(f))
        if not d.get("complete"):
            continue
        day = d["day"]
        others = [t.get("implied_avg_mw") for t in d["teams"] if not t.get("is_us")]
        others = [x for x in others if x is not None]
        D.append(dict(day=day, cap=d["cap_mw"], field_mw=float(np.sum(others)) if others else np.nan,
                      n_teams=len(others)))
        for h in d["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            H.append(dict(day=day, cap=d["cap_mw"], h=h["hour_utc"], da=h["day_ahead_price_eur_mwh"],
                          y=h["spread_eur_mwh"], n=h.get("our_net_mwh") or 0.0,
                          res=c.get("residual"), fund=sum(v for k, v in c.items() if k != "residual") if c else None))
    return pd.DataFrame(H), pd.DataFrame(D)


def shat() -> dict:
    S = {}
    hp = pd.read_parquet(os.path.join(ROOT, "data/dayside3_field/hourly.parquet"))
    for t, s in hp["s"].dropna().items():
        S[(t.strftime("%Y-%m-%d"), t.hour)] = float(s)
    for line in open(os.path.join(ROOT, "runs/live/shat_final.jsonl")):
        r = json.loads(line)
        for p, s in zip(r["products"], r["s_hat"]):
            S[(p[:10], int(p[11:13]))] = float(s)
    return S


def hist_panel() -> pd.DataFrame:
    w = {"solar": [0.366, 0.069, 0.377, 0.188], "wind": [0.664, 0.212, 0.054, 0.07], "load": [0.25] * 4}
    k = {"wind": -0.0191, "solar": -0.0195, "load": 0.0211, "thermal": -0.01}
    out = []
    for f in sorted(glob.glob(os.path.join(HIST, "*.parquet"))):
        x = pd.read_parquet(f)
        view = {t: sum(w[t][i] * x[f"{t}_forecaster_{i + 1}"] for i in range(4)) for t in w}
        fund = (k["wind"] * (x.wind_mw - view["wind"]) + k["solar"] * (x.solar_mw - view["solar"])
                + k["load"] * (x.demand_mw - view["load"]) + k["thermal"] * (x.thermal_available_mw - x.thermal_announced_mw))
        t = pd.to_datetime(x.delivery_utc, utc=True)
        out.append(pd.DataFrame(dict(day=t.dt.strftime("%Y-%m-%d"), h=t.dt.hour, da=x.day_ahead_price_eur_mwh,
                                     y=x.spread_eur_mwh, res=x.spread_eur_mwh - fund, fund=fund)))
    return pd.concat(out, ignore_index=True)


def main() -> None:
    H, D = live_panel()
    S = shat()
    H["s"] = [S.get((d, h), np.nan) for d, h in zip(H.day, H.h)]
    hp = pd.read_parquet(os.path.join(ROOT, "data/dayside3_field/hourly.parquet"))
    cr = {(t.strftime("%Y-%m-%d"), t.hour): v for t, v in hp["crowd"].dropna().items()}
    H["crowd"] = [cr.get((d, h), np.nan) for d, h in zip(H.day, H.h)]
    H = H.merge(D[["day", "field_mw"]], on="day", how="left")
    H.to_parquet(os.path.join(OUT, "live.parquet"))
    D.to_parquet(os.path.join(OUT, "days.parquet"))
    X = hist_panel()
    hs = pd.read_parquet(os.path.join(ROOT, "data/dayside2_size/hist.parquet"))  # archive gate S_hat 2023-07..2024-12
    SH = {(d, h): float(v) for d, arr in zip(hs.day, hs.S) for h, v in enumerate(arr)}
    X["s"] = [SH.get((d, h), np.nan) for d, h in zip(X.day, X.h)]
    X.to_parquet(os.path.join(OUT, "hist.parquet"))
    print("live hours", len(H), H.day.min(), H.day.max(), "settled y", H.y.notna().sum(), "with S", H.s.notna().sum(),
          "crowd", H.crowd.notna().sum())


if __name__ == "__main__":
    main()
