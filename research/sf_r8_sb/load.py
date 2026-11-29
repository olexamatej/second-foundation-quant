"""Shared loaders for sf_r8_sb (read-only): hourly market + our net from data/krejzac/days, live book from
runs/live/pnl.jsonl, Ŝ components from research/sf_r5_nh/out/shat_full.parquet (+ out/shat_ext.parquet if built)."""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"; OUT.mkdir(exist_ok=True)

def hours():
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data/krejzac/days/*.json"))):
        d = json.load(open(f))
        for h in d["hours"]:
            rows.append(dict(day=d["day"], cap=d["cap_mw"], regime=d.get("regime"), t=pd.Timestamp(h["delivery_utc"]),
                             hour=h["hour_utc"], da=h["day_ahead_price_eur_mwh"], real=h["realised_price_eur_mwh"],
                             spread=h["spread_eur_mwh"], net=h["our_net_mwh"], status=h["status"]))
    return pd.DataFrame(rows)

def book():
    """One row per (round, hour) of the logged live book: side, ordered MW, filled MW, limits."""
    by = {}
    for line in open(ROOT / "runs/live/pnl.jsonl"):
        r = json.loads(line); by[r["day"]] = r  # last round per day wins
    rows = []
    for day, r in by.items():
        g = {}
        for h in r["hours"]:
            g.setdefault(int(h["hour"]), []).append(h)
        for hr, hs in g.items():
            rows.append(dict(day=day, hour=hr, strategy=r["strategy"], side=hs[0]["side"], n=len(hs),
                             mw=sum(x["mw"] for x in hs), filled=sum(x["filled"] for x in hs), da=hs[0]["da"],
                             real=hs[0]["realised"], lim_max=max(x["price"] for x in hs), lim_min=min(x["price"] for x in hs)))
    return pd.DataFrame(rows)

def shat():
    s = pd.read_parquet(ROOT / "research/sf_r5_nh/out/shat_full.parquet")
    ext = OUT / "shat_ext.parquet"
    if ext.exists():
        e = pd.read_parquet(ext); s = pd.concat([s[~s.delivery_utc.isin(e.delivery_utc)], e]).sort_values("delivery_utc")
    s["t"] = pd.to_datetime(s.delivery_utc, utc=True); s["hour"] = s.t.dt.hour
    return s
