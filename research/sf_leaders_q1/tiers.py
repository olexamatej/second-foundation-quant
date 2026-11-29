"""Tier verdicts: history engine (out/<v>_60.csv vs base) + live proxy (live_proxy.py, live_daily.csv).
Tier A: t_hist ≥ 2 AND live Δ ≥ 0 AND hist ex-top5 > 0. Tier B: sign(t_hist) = sign(t_live) AND (t_hist+t_live)/√2 ≥ 2."""
import sys, pathlib
import numpy as np, pandas as pd
H = pathlib.Path(__file__).with_name("out")
L = pd.read_csv(pathlib.Path(__file__).with_name("live_daily.csv"), index_col=0)
base = pd.read_csv(H / "base_60.csv").set_index("day").pnl
st = lambda d: (d.sum() / 1e3, d.mean() / d.std() * np.sqrt(len(d)), d.sort_values().iloc[:-5].sum() / 1e3)
rows = []
for f in sorted(H.glob("*_60.csv")):
    v = f.name[:-7]
    if v == "base": continue
    dh = pd.read_csv(f).set_index("day").pnl - base
    hk, th, hx = st(dh)
    r = dict(v=v, hist_dk=hk, t_hist=th, hist_ex5=hx, h23H2=dh[dh.index < "2024-01-01"].sum() / 1e3,
             h24=dh[dh.index >= "2024-01-01"].sum() / 1e3)
    if v in L:
        dl = L[v] - L["base"]; lk, tl, lx = st(dl)
        p2 = dl[dl.index >= "2025-11-01"]
        r |= dict(live_dk=lk, t_live=tl, live_ex5=lx, P2_dk=p2.sum() / 1e3, t_P2=st(p2)[1])
        z = (th + tl) / np.sqrt(2)
        r |= dict(z=z, tierA=bool(th >= 2 and lk >= 0 and hx > 0), tierB=bool(np.sign(th) == np.sign(tl) and z >= 2))
    rows.append(r)
pd.set_option("display.width", 220)
print(f"hist base {base.sum():,.0f} ({len(base)} d)")
print(pd.DataFrame(rows).round(2).to_string(index=False))
