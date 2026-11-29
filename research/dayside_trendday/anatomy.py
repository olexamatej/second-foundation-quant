"""A. Trend-day anatomy (descriptive).  .venv/bin/python -I research/dayside_trendday/anatomy.py > research/dayside_trendday/out_anatomy.txt"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
D0 = pd.read_parquet(ROOT / "data/dayside_trendday/daily.parquet")
H0 = pd.read_parquet(ROOT / "data/dayside_trendday/hourly.parquet")
WIN = {"hist": ("2023-07-01", "2024-12-31"), "live": ("2025-01-10", "2026-07-16"), "live60": ("2025-07-31", "2026-07-16"),
       "live_all": ("2025-01-01", "2026-08-05")}


def win(df, k, src):
    a, b = WIN[k]
    i = df.index if "day" not in df.columns else df.day
    return df[(df.src == src) & (i >= pd.Timestamp(a, tz="UTC")) & (i <= pd.Timestamp(b, tz="UTC"))]


H0["day"] = H0.index.floor("D")
H0["e"] = H0.spread - H0.shat
pd.set_option("display.width", 200)

print("## A1 trend share (T>=0.6) and strong (T>=0.8), mean T")
for k, src in (("hist", "hist"), ("live_all", "live"), ("live60", "live")):
    d = win(D0, k, src)
    print(f"{k}: n={len(d)} trend={d.trend.mean():.3f} strong={(d['T']>=0.8).mean():.3f} meanT={d['T'].mean():.3f} "
          f"trend dir +:{(d[d.trend==1].dir>0).mean():.3f}  lag1 autocorr trend flag {d.trend.autocorr():+.2f} "
          f"dir|trend lag1 agree {((d.dir==d.dir.shift(1))[d.trend.astype(bool)&d.trend.shift(1).eq(1)]).mean():.3f}")
print("\n## by month (trend share, share of trend days that are long)")
for k, src in (("hist", "hist"), ("live_all", "live")):
    d = win(D0, k, src)
    m = d.groupby(d.index.strftime("%Y-%m")).agg(n=("trend", "size"), trend=("trend", "mean"),
                                                 long=("dir", lambda x: np.nan), T=("T", "mean"))
    m["long|trend"] = d[d.trend == 1].groupby(d[d.trend == 1].index.strftime("%Y-%m")).dir.apply(lambda x: (x > 0).mean())
    print(k); print(m.drop(columns="long").round(2).T.to_string())
print("\n## by calendar month pooled (hist vs live)")
for k, src in (("hist", "hist"), ("live_all", "live")):
    d = win(D0, k, src)
    print(k, d.groupby(d.index.month).trend.mean().round(2).to_dict())

print("\n## live: krejzac regime vs our trend flag")
d = win(D0, "live_all", "live")
reg = H0[H0.src == "live"].groupby("day").regime.first()
print(pd.crosstab(reg.reindex(d.index), d.trend))

print("\n## live: dominant spread component on trend vs mixed days (|component day-sum| share, sign agreement w/ dir)")
hl = win(H0, "live_all", "live")
cs = hl.groupby("day")[[f"c_{c}" for c in ("wind", "solar", "load", "thermal", "residual")]].sum()
cs = cs.reindex(d.index)
dom = cs.abs().idxmax(axis=1)
for t in (1, 0):
    sel = d.trend == t
    print("trend" if t else "mixed", "dominant:", dom[sel].value_counts(normalize=True).round(3).to_dict())
    print("   component day-sum agrees with dir:",
          {c: round(float((np.sign(cs.loc[sel, c]) == d.dir[sel]).mean()), 3) for c in cs.columns},
          " mean |comp| share:", (cs[sel].abs().div(cs[sel].abs().sum(axis=1), axis=0).mean()).round(3).to_dict())

print("\n## A2 residual e = s - Ŝ: within-day lag-1 autocorr, ICC (day-mean var share), by window and trend flag")
for k, src in (("hist", "hist"), ("live", "live"), ("live60", "live")):
    h = win(H0, k, src).dropna(subset=["e"])
    h = h[h.groupby("day").e.transform("count") == 24]
    tr = D0.trend.reindex(h.day.unique())
    for lab, days in (("all", h.day.unique()), ("trend", tr[tr == 1].index), ("mixed", tr[tr == 0].index)):
        x = h[h.day.isin(days)]
        e = x.e.to_numpy().reshape(-1, 24)
        ac = np.corrcoef(e[:, :-1].ravel(), e[:, 1:].ravel())[0, 1]
        icc = e.mean(1).var() / e.var()
        s = x.spread.to_numpy().reshape(-1, 24)
        acs = np.corrcoef(s[:, :-1].ravel(), s[:, 1:].ravel())[0, 1]
        dm = e.mean(1)
        print(f"{k:6s} {lab:5s} days={len(e):3d} ac1(e)={ac:+.2f} ICC(e)={icc:.2f} ac1(s)={acs:+.2f} "
              f"sd(r_D)={dm.std():.1f} sd(e)={e.std():.1f} lag1-day corr r_D={pd.Series(dm).autocorr():+.2f}")

print("\n## A3 how early is direction set on trend days: P(sign cum spread hours 0..k == dir_D)")
for k, src in (("hist", "hist"), ("live_all", "live")):
    h = win(H0, k, src)
    tr = D0.reindex(h.day.unique())
    days = tr[tr.trend == 1].index
    x = h[h.day.isin(days)]
    s = x.spread.to_numpy().reshape(-1, 24)
    dirs = tr.loc[days, "dir"].to_numpy()
    cum = np.sign(np.cumsum(s, 1))
    print(k, " ".join(f"h{j}:{(cum[:, j] == dirs).mean():.2f}" for j in (0, 3, 5, 7, 9, 11, 13, 15, 17, 20, 23)))
    hr = np.sign(s) == dirs[:, None]
    print("   P(hour sign == dir) by hour:", " ".join(f"{j}:{hr[:, j].mean():.2f}" for j in range(0, 24, 2)))
    # D-1 sign carry: dir_D vs sign of D-1 mean (not gate-legal for full D-1, info only) and vs m010
    dd = D0[D0.src == src]
    print(f"   dir_D == sign(full D-1 S) on all days {(dd.dir == np.sign(dd.S.shift(1))).mean():.3f}; "
          f"== sign(m010) {(dd.dir == np.sign(dd.m010)).mean():.3f}; trend days only m010 {(dd.dir == np.sign(dd.m010))[dd.trend == 1].mean():.3f}")

print("\n## A4 live: our hourly hit rate, net, pnl on trend vs mixed days")
h = win(H0, "live_all", "live").copy()
h["tr"] = D0.trend.reindex(h.day).to_numpy()
h["dir"] = D0.dir.reindex(h.day).to_numpy()
for cap in (None, 60.0):
    hh = h if cap is None else h[h.cap == cap]
    for t in (1, 0):
        x = hh[hh.tr == t]
        traded = x[x.our_net != 0]
        hit = (np.sign(traded.our_net) == np.sign(traded.spread)).mean()
        g = x.groupby("day")
        net = g.our_net.sum()
        al = (np.sign(net) == g.dir.first()).mean()
        print(f"cap={cap or 'all'} {'trend' if t else 'mixed'} days={g.ngroups} traded_h/day={len(traded)/g.ngroups:.1f} "
              f"hit={hit:.3f} pnl/day={g.our_pnl.sum().mean():.0f} |net|/day={net.abs().mean():.0f} MWh "
              f"net-sign==dir {al:.3f} hours-with-dir share {((np.sign(traded.our_net) == traded.dir)).mean():.3f} "
              f"Ŝ-sign==dir share {(np.sign(x.shat) == x.dir).mean():.3f}")
        if t == 1:
            # where is the trend-day loss: hours we were against dir vs flat
            ag = x[np.sign(x.our_net) == -x.dir]
            print(f"   trend days: against-dir hours/day {len(ag)/g.ngroups:.1f}, pnl on those {ag.our_pnl.sum()/g.ngroups:.0f} €/day; "
                  f"flat hours/day {(x.our_net == 0).sum()/g.ngroups:.1f}; oracle-capture {g.our_pnl.sum().sum() / (x.spread.abs() * x.cap).sum():.3f}")
