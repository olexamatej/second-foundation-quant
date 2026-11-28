"""Mechanical DA shift of a same-side crowd (price-taking N×MW sell or buy) from day-ahead curves, by UTC hour.

A) zero-team history 2024 (bot._v1_backtest.load_curves), B) live curves 2025-01..05-15 (research/scripts/live_impact/cache,
already contain the 20 MW teams), C) empirical: live DA with vs without the identified team limit orders
(teams.py + crowd_live.clean_orders), per day vs the full-sell / full-buy cluster size from /api/teams/day.

  nice -n 19 .venv/bin/python research/crowd180/mech.py   # → research/crowd180/out/mech_*.csv, prints tables
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/scripts/live_impact"))
sys.path.insert(0, str(ROOT / "research/crowd_live"))
from bot import backtest as bk  # noqa: E402
from bot._v1_backtest import load_curves  # noqa: E402
from bot.impact import clear, impact_taker  # noqa: E402

OUT = HERE / "out"
VOLS = [100, 200, 300, 600, 900, 1200, 1800]  # N×MW: 5/10×20, 5×60, 10×60=5×120, 5×180, 10×180


def shifts(curves: dict) -> pd.DataFrame:
    rows = []
    for t, (p, S, D) in curves.items():
        p, S, D = (np.asarray(a, float) for a in (p, S, D))
        s = impact_taker(p, S, D, "sell", VOLS)
        b = impact_taker(p, S, D, "buy", VOLS)
        rows.append([t, t.hour, *s, *b])
    return pd.DataFrame(rows, columns=["t", "hour", *[f"sell{v}" for v in VOLS], *[f"buy{v}" for v in VOLS]])


def live_curves() -> dict:
    out = {}
    for f in sorted((ROOT / "research/scripts/live_impact/cache").glob("curves_*.json")):
        for pr in json.loads(f.read_text())["products"]:
            t = pd.Timestamp(pr["delivery_start"]).tz_convert("UTC")
            out[t] = (pr["price_eur_mwh"], pr["cumulative_supply_mw"], pr["cumulative_demand_mw"])
    return out


def strip_teams() -> pd.DataFrame:
    """Per live hour: DA as cleared, DA without the identified team limit orders (and without the cap-bucket estimate)."""
    from analyze import cap_bias, live_frame, view
    from flow import clean_orders
    from teams import CACHE, team_orders
    df = live_frame()
    df.index = pd.to_datetime(df.index, utc=True)
    load = view(df)["load"]
    cb = cap_bias()
    rows = []
    for f in sorted(CACHE.glob("curves_*.json")):
        prods = json.loads(f.read_text())["products"]
        idx = pd.to_datetime([p["delivery_start"] for p in prods], utc=True)
        lb = {p["delivery_start"]: float(load.get(t, np.nan)) for p, t in zip(prods, idx)}
        o = clean_orders(team_orders(prods, {k: (0.0 if np.isnan(v) else v) for k, v in lb.items()}, cb))
        for pr, t in zip(prods, idx):
            p = np.asarray(pr["price_eur_mwh"], float)
            S = np.asarray(pr["cumulative_supply_mw"], float).copy()
            D = np.asarray(pr["cumulative_demand_mw"], float).copy()
            P0 = clear(p, S, D)[0]
            ot = o[o.delivery_start == pr["delivery_start"]]
            S2, D2 = S.copy(), D.copy()
            for r in ot[ot.side == "sell"].itertuples():
                S2 -= r.mw * (p >= r.price - 1e-9)
            for r in ot[ot.side == "buy"].itertuples():
                D2 -= r.mw * (p <= r.price + 1e-9)
            P1 = clear(p, S2, D2)[0]
            cap = float(ot[ot.side == "buy_cap_est"].mw.sum()) if not np.isnan(lb[pr["delivery_start"]]) else np.nan
            P2 = clear(p, S2, D2 - (cap if np.isfinite(cap) else 0.0) * (p <= 1200 + 1e-9))[0] if np.isfinite(cap) else np.nan
            rows.append(dict(t=t, day=t.strftime("%Y-%m-%d"), hour=t.hour, da=P0, da_nolim=P1, da_noteam=P2,
                             sell_lim=ot[ot.side == "sell"].mw.sum(), buy_lim=ot[ot.side == "buy"].mw.sum(), cap_est=cap))
    return pd.DataFrame(rows)


def clusters() -> pd.DataFrame:
    rows = []
    for f in sorted((HERE / "data").glob("teamday_*.json")):
        d = json.loads(f.read_text())
        if not d.get("complete"):
            continue
        fs = sum(c["count"] for c in d.get("clusters", []) if c.get("style") == "Plný prodej")
        fb = sum(c["count"] for c in d.get("clusters", []) if c.get("style") == "Plný nákup")
        rows.append(dict(day=d["day"], cap=d["cap_mw"], n_fsell=fs, n_fbuy=fb,
                         mean_spread=d["benchmarks"]["mean_spread_eur_mwh"]))
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    archive = bk.newest_archive(bk.DEFAULT_HISTORY)
    hist = {t: c for t, c in load_curves(archive).items() if t.year == 2024}
    for name, cv in (("hist2024", hist), ("live", live_curves())):
        s = shifts(cv)
        s.to_csv(OUT / f"mech_{name}.csv", index=False)
        cols = [c for c in s.columns if c.startswith(("sell", "buy"))]
        print(f"\n== {name}: {len(s)} hours; mean signed DA shift EUR/MWh (sell < 0, buy > 0)")
        print(s[cols].agg(["mean", "median", lambda x: x.quantile(0.1), lambda x: x.quantile(0.9)]).round(2)
              .set_axis(["mean", "median", "p10", "p90"]).to_string())
        print("per MW (mean/V):", {c: round(s[c].mean() / float(c.lstrip("selbuy")), 4) for c in cols})
        hb = s.groupby("hour")[["sell300", "sell900", "sell1800", "buy300", "buy900", "buy1800"]].mean().round(1)
        print(hb.T.to_string())
    st = strip_teams()
    st.to_csv(OUT / "mech_strip.csv", index=False)
    st["d_lim"] = st.da - st.da_nolim
    st["d_team"] = st.da - st.da_noteam
    st["net_lim"] = st.buy_lim - st.sell_lim
    dd = st.groupby("day").agg(d_lim=("d_lim", "mean"), d_team=("d_team", "mean"), net_lim=("net_lim", "mean"),
                               sell_lim=("sell_lim", "mean"), buy_lim=("buy_lim", "mean"), cap_est=("cap_est", "mean"))
    cl = clusters().set_index("day")
    dd = dd.join(cl, how="left")
    dd.to_csv(OUT / "mech_strip_days.csv")
    print("\n== live: DA shift caused by identified team orders (DA − DA without them), daily means")
    print(dd[["d_lim", "d_team", "net_lim", "sell_lim", "buy_lim", "cap_est"]].describe().round(2).to_string())
    for lo, hi in ((0, 2), (3, 5), (6, 99)):
        m = dd[(dd.n_fsell >= lo) & (dd.n_fsell <= hi)]
        print(f"full-sell cluster {lo}-{hi}: days {len(m)}, d_lim {m.d_lim.mean():+.2f}, d_team {m.d_team.mean():+.2f}, "
              f"net_lim {m.net_lim.mean():+.0f} MW/h, mean spread {m.mean_spread.mean():+.1f}")
    x = dd.dropna(subset=["net_lim", "d_lim"])
    b = np.polyfit(x.net_lim, x.d_lim, 1)
    print(f"daily d_lim ~ net_lim: slope {b[0]:.4f} EUR/MWh per MW (mech hist mean ≈ 0.0086)")


if __name__ == "__main__":
    main()
