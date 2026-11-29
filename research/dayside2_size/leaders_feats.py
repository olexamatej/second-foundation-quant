"""Vendored from research/dayside_leaders/a_data.py (commit db8e918; deleted in 6d5dfea). Builds the leader-study day
features (COMMON) for the leader-free ridge of M2. Only change: history Ŝ from data/dayside2_size/hist.parquet.
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "data/dayside2_size"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
LEADERS = {"Els Quantre Fantàstics": "eqf", "fritezovane opice": "opi", "Gaians": "gai"}
COMMON = ["zL7", "zW7", "zS7", "zN7", "zL28", "zW28", "zS28", "zN28", "dW", "dL", "dS",
          "shm", "m010", "r7", "da1", "wkend", "sdoy", "cdoy"]
EXTRA = ["rW", "rL", "rS", "retout", "margin"]


def gate(day: pd.Timestamp) -> pd.Timestamp:
    return day - pd.Timedelta(hours=12)  # D-1 12:00 UTC


def lastval(path, key):
    d = {}
    for line in open(path):
        r = json.loads(line)
        d[pd.Timestamp(r["delivery_utc"])] = r[key]
    return pd.Series(d)


def add_features(h: pd.DataFrame) -> pd.DataFrame:
    """h hourly with delivery_utc, da, spread, s_hat, load, wind, solar, dW, dL, dS (+extras). Returns day table."""
    h = h.copy()
    h["day"] = h.delivery_utc.dt.tz_convert("UTC").dt.normalize()
    h["hr"] = h.delivery_utc.dt.hour
    h["netload"] = h.load - h.wind - h.solar
    g = h.groupby("day")
    cols = {c: g[c].mean() for c in ["load", "wind", "solar", "netload", "dW", "dL", "dS", "da", "s_hat"] + [c for c in EXTRA if c in h]}
    d = pd.DataFrame(cols)
    d["y"] = g.spread.mean()
    d["nsp"] = g.spread.count()
    d["nsh"] = g.s_hat.count()
    # m010: D-1 hours 00..10 only; gate legality asserted on the product END time
    early = h[h.hr <= 10]
    assert (early.delivery_utc + pd.Timedelta(hours=1) <= gate(early.day + pd.Timedelta(days=1))).all()
    d["m010_own"] = early.groupby("day").spread.mean()
    d = d.asfreq("D")
    for k, c in (("L", "load"), ("W", "wind"), ("S", "solar"), ("N", "netload")):
        x = d[c] / 1000.0  # GW
        d[f"z{k}7"] = x - (x.shift(7) + x.shift(14)) / 2  # delivered-day gate outlooks of D-7, D-14 (released before gate D)
        d[f"z{k}28"] = x - x.shift(1).rolling(28, min_periods=20).mean()
    d["shm"] = d.s_hat
    d["m010"] = d.m010_own.shift(1)                                  # D-1 00..10
    d["r7"] = d.y.shift(2).rolling(6, min_periods=3).mean()          # D-7..D-2 (all ended before D-1 00:00)
    d["da1"] = d.da.shift(1) - d.da.shift(2).rolling(28, min_periods=10).mean()  # DA(D-1) cleared at D-2 gate
    d["wkend"] = (d.index.day_of_week >= 5).astype(float)
    doy = d.index.day_of_year.to_numpy()
    d["sdoy"], d["cdoy"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    return d


def live() -> pd.DataFrame:
    rows, drows = [], []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        if not x.get("complete"):
            continue
        fb = x["benchmarks"]["full_buy_eur"]
        r = dict(day=pd.Timestamp(x["day"], tz="UTC"), cap=x["cap_mw"], fb=fb, regime=x.get("regime"),
                 our=x["our_team"]["pnl_eur"], our_net=x["our_team"].get("net_mwh"))
        for t in x["teams"]:
            if t["team_name"] in LEADERS:
                k = LEADERS[t["team_name"]]
                r[f"pnl_{k}"] = t["pnl_eur"]
                r[f"mw_{k}"] = t.get("implied_avg_mw")
        drows.append(r)
        for hh in x["hours"]:
            da, re = hh.get("day_ahead_price_eur_mwh"), hh.get("realised_price_eur_mwh")
            rows.append(dict(delivery_utc=pd.Timestamp(hh["delivery_utc"]), da=da,
                             spread=(re - da) if (re is not None and da is not None) else np.nan))
    hp = pd.DataFrame(rows)
    sh = lastval(ROOT / "runs/live/v2rb_shat.jsonl", "s_hat")
    sf = pd.read_parquet(ROOT / "data/shat_full.parquet").dropna(subset=["logged_v2r"])
    sh = sh.combine_first(pd.Series(sf.logged_v2r.to_numpy(), index=pd.to_datetime(sf.delivery_utc, utc=True))).rename("s_hat")
    F26 = pd.read_parquet(ROOT / "data/sf_shadow/feats.parquet")
    F25 = pd.read_parquet(ROOT / "data/sf_mayjun/feats25.parquet")
    F = pd.concat([F25[F25.index < F26.index.min()], F26]).sort_index()
    F = F[~F.index.duplicated(keep="last")]
    F = F.rename(columns={"wind_disp": "dW", "load_disp": "dL", "solar_disp": "dS", "wind_rev": "rW", "load_rev": "rL",
                          "solar_rev": "rS"})[["load", "wind", "solar", "dW", "dL", "dS"] + EXTRA]
    F.index = pd.to_datetime(F.index, utc=True)
    idx = pd.date_range(F.index.min().normalize(), hp.delivery_utc.max(), freq="h", tz="UTC")
    h = pd.DataFrame(index=idx).join(hp.set_index("delivery_utc")).join(sh).join(F)
    h = h.rename_axis("delivery_utc").reset_index()
    d = add_features(h)
    D = pd.DataFrame(drows).set_index("day")
    d = d.join(D, how="left")
    floor = 0.05 * d.cap * 24 * 5
    for k in LEADERS.values():
        d[f"L_{k}"] = np.where(d.fb.abs() >= floor, (d[f"pnl_{k}"] / d.fb).clip(-1, 1), np.nan)
    d["L"] = d[[f"L_{k}" for k in LEADERS.values()]].mean(axis=1, skipna=False)
    d["L_us"] = np.where(d.fb.abs() >= floor, (d.our / d.fb).clip(-1, 1), np.nan)
    d["Lpos_us"] = d.our_net / (d.cap * 24)  # our actual mean net position share (not a ratio)
    return d


def history() -> pd.DataFrame:
    fs = sorted(glob.glob(str(ROOT / "data/history/*/prices_hourly/*.parquet")))
    p = pd.concat(pd.read_parquet(f) for f in fs)
    p["delivery_utc"] = pd.to_datetime(p.delivery_utc, utc=True)
    out = pd.DataFrame({"delivery_utc": p.delivery_utc, "da": p.day_ahead_price_eur_mwh, "spread": p.spread_eur_mwh})
    for tech, k in (("load", "L"), ("wind", "W"), ("solar", "S")):
        P = p[[f"{tech}_forecaster_{i}" for i in range(1, 5)]].astype(float)
        out[tech] = P.mean(axis=1).to_numpy()
        out[f"d{k}"] = (P.std(axis=1, ddof=1) / 1000.0).to_numpy()  # provider std, GW (as features.py *_disp)
    # runs/research/sizing/rec_*.parquet was deleted (6d5dfea); use the hist_shat OOS v2 Ŝ stored by run.py hist instead
    Hh = pd.read_parquet(OUT / "hist.parquet")
    rec = pd.DataFrame({"delivery_utc": [pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=h) for d in Hh.day for h in range(24)],
                        "s_hat": np.concatenate([np.asarray(x, float) for x in Hh.S])})
    out = out.merge(rec, on="delivery_utc", how="left").sort_values("delivery_utc")
    return add_features(out)


def main():
    L = live()
    H = history()
    L.to_parquet(OUT / "lf_days_live.parquet")
    H.to_parquet(OUT / "lf_days_hist.parquet")
    print("live", L.index.min().date(), L.index.max().date(), "with L:", int(L.L.notna().sum()),
          "with common feats:", int(L[COMMON].notna().all(axis=1).sum()))
    print("hist", H.index.min().date(), H.index.max().date(), "with common feats:", int(H[COMMON].notna().all(axis=1).sum()))
    print(L[COMMON + EXTRA].describe().T[["count", "mean", "std"]].round(2))
    print(H.loc["2023-07":"2024-12", COMMON].describe().T[["count", "mean", "std"]].round(2))


if __name__ == "__main__":
    main()
