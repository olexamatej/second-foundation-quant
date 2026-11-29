"""dayside3_field build: hourly field position (decoded from released DA curves) + spread components + our Ŝ, and
krejzac per-team daily PnL. Read-only, no API calls (curves/rd/logs already on disk).

  .venv/bin/python -I research/dayside3_field/build.py   -> data/dayside3_field/{hourly,teams}.parquet

Field position per hour (crowd) = decoded team fills (limit + market sell + merged buy, excl. ambig) − our logged fill.
Blind spots (research/orders_decode/REPORT.md): hidden market buys at 1200 merge with load; ambig off-grid sells.
Gate legality: curves of day D are released when D's auction clears (gate D−1 12:00) -> at gate of D+1 we know D's
crowd (lag 1). krejzac team PnL of day D needs all 24 realised hours of D -> known only from gate of D+2 (lag 2).
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research/orders_decode"))
import decode  # noqa: E402

OUT = ROOT / "data/dayside3_field"
OUT.mkdir(parents=True, exist_ok=True)
CAP60 = "2025-07-31"


def own_fills():
    by = {}
    for f in [ROOT / "runs/live/pnl.jsonl", ROOT / "data/orders_decode/pnl.jsonl"]:
        for line in open(f):
            r = json.loads(line)
            q = np.zeros(24)
            for o in r.get("hours") or []:
                q[int(o["hour"])] += float(o.get("filled") or 0) * (1 if o["side"] == "buy" else -1)
            by.setdefault(r["day"], q)
    return by


def curve_files():
    fs = {}
    for d in ["data/sf_shadow/curves", "data/orders_decode/curves"]:  # later wins
        for f in glob.glob(str(ROOT / d / "curves_*.json")):
            fs[Path(f).stem.split("_")[1]] = f
    return dict(sorted(fs.items()))


def crowd():
    own = own_fills()
    rows = []
    for day, f in curve_files().items():
        cap = 20.0 if day < CAP60 else 60.0
        prods = json.loads(Path(f).read_text())["products"]
        if len(prods) < 24:
            continue
        orders, hrs = decode.extract_day(prods, cap)
        h = orders.assign(s=np.where(orders.side == "buy", 1, -1) * orders.fill_mw)
        amb = h[h.kind == "ambig"].groupby("hour").fill_mw.sum().reindex(range(24), fill_value=0.0)
        mk = h[h.kind == "market"].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        h = h[h.kind != "ambig"]
        agg = h.groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gb = h[h.s > 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        gs = h[h.s < 0].groupby("hour").s.sum().reindex(range(24), fill_value=0.0)
        q = own.get(day)
        hd = hrs.set_index("hour")
        for hh in range(24):
            rows.append(dict(t=pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=hh), net=agg[hh], gbuy=gb[hh],
                             gsell=gs[hh], ambig=amb[hh], mkt=mk[hh], ours=np.nan if q is None else q[hh],
                             d_cap=hd.loc[hh, "d_cap"] if hh in hd.index else np.nan,
                             vol=hd.loc[hh, "vol"] if hh in hd.index else np.nan))
    C = pd.DataFrame(rows).set_index("t")
    C["crowd"] = C.net - C.ours.fillna(0.0)
    return C


def krejzac():
    hrs, teams = [], []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        x = json.load(open(f))
        if not x.get("complete"):
            continue
        for h in x["hours"]:
            c = h.get("spread_components_eur_mwh") or {}
            hrs.append(dict(t=pd.Timestamp(h["delivery_utc"]).tz_convert("UTC"), cap=x["cap_mw"],
                            da=h["day_ahead_price_eur_mwh"], real=h["realised_price_eur_mwh"],
                            spread=h["spread_eur_mwh"], drv=h.get("dominant_driver"),
                            **{f"k_{k}": c.get(k) for k in ("wind", "solar", "load", "thermal", "residual")}))
        fb = x["benchmarks"]["full_buy_eur"]
        for t in x["teams"]:
            teams.append(dict(day=x["day"], team=t["team_name"], is_us=t["is_us"], pnl=t["pnl_eur"],
                              mw=t.get("implied_avg_mw"), fb=fb, cap=x["cap_mw"]))
    return pd.DataFrame(hrs).set_index("t"), pd.DataFrame(teams)


def shat():
    sh = pd.read_parquet(ROOT / "research/deep_audit/r3_OOS/out/shat_full.parquet")
    sh = sh[sh.feeds].set_index("delivery_utc")["s_final"]
    lg = {}
    for line in open(ROOT / "runs/live/shat_final.jsonl"):
        r = json.loads(line)
        if not r.get("aligned"):
            continue
        for p, s in zip(r["products"], r["s_hat"]):
            lg[pd.Timestamp(p).tz_convert("UTC")] = s
    lg = pd.Series(lg, dtype=float)
    lg = lg[lg.index >= pd.Timestamp("2026-08-26", tz="UTC")]
    return pd.concat([sh, lg]).rename("s").sort_index().groupby(level=0).first()


if __name__ == "__main__":
    K, T = krejzac()
    C = crowd()
    S = shat()
    H = K.join(C, how="left").join(S, how="left")
    H.index.name = "t"
    H.to_parquet(OUT / "hourly.parquet")
    T.to_parquet(OUT / "teams.parquet")
    print(H.shape, H.index.min(), H.index.max(), "crowd days", C.index.floor("D").nunique(),
          "s days", S.index.floor("D").nunique())
    print(H[["crowd", "s", "spread", "k_residual"]].notna().groupby(H.index.strftime("%Y-%m")).mean().round(2).T.to_string())
