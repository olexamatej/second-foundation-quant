"""Paired daily stats for beta_size.py runs. Run after beta_size.py."""
import pickle, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
R = pickle.load(open("/tmp/r2v_R2V6/runs.pkl", "rb"))
C, T, crowd, real, net_act = R["cache"], R["T"], R["crowd"], R["real"], R["net_act"]
BLK = [("ASO", "2025-07-31", "2025-11-01"), ("NDJ", "2025-11-01", "2026-02-01"), ("FMA", "2026-02-01", "2026-05-01")]


def pnl(key, kown, m=1, kc=0.029):
    n, pb = C[key]
    return pd.Series(n * (real - kown * (n - net_act) - (m - 1) * kc * crowd - pb), index=T)


def daily(x):
    return x.groupby(x.index.floor("D")).sum()


def hac_t(d, L=5):
    x = d.to_numpy() - d.mean(); n = len(x)
    v = x @ x / n
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (x[l:] @ x[:-l]) / n
    return d.mean() / np.sqrt(v / n)


def st(d):
    ex5 = d.drop(d.nlargest(5).index)
    blk = "".join("+" if d[(d.index >= a) & (d.index < b)].mean() > 0 else "−" for _, a, b in BLK)
    bm = " ".join(f"{d[(d.index >= a) & (d.index < b)].mean() / 1e3:+.1f}" for _, a, b in BLK)
    return dict(mean=d.mean(), t=hac_t(d), tot=d.sum(), ex5m=ex5.mean(), pos=(d > 0).mean(), blk=blk, bm=bm,
                p5=d.quantile(0.05), mn=d.min())


def mw(key):
    n, _ = C[key]
    return np.abs(n).mean()


def row(name, d, extra=""):
    s = st(d)
    return (f"| {name} | {s['mean']:+,.0f} | {s['t']:+.2f} | {s['tot']/1e3:+,.0f}k | {s['ex5m']:+,.0f} | {s['pos']:.2f} | "
            f"{s['blk']} ({s['bm']}) | {extra}|")


HDR = "| variant | Δ mean €/d | HAC t | Δ total | Δ ex-top5 €/d | share Δ>0 | blocks ASO/NDJ/FMA (k€/d) | notes |\n|---|---|---|---|---|---|---|---|"
keys = [f"b{b}" for b in (0.1, 0.15, 0.25, 0.5)] + ["wf_exp", "wf_60"]
out = []
for kown in (0.0195, 0.0075, 0.029):
    out.append(f"\n### Own-impact K = {kown} (crowd as observed at 60 MW)\n")
    lev = []
    for cap in (60.0, 180.0):
        for k in ["b1.0"] + keys:
            d = daily(pnl((cap, k), kown)); s = st(d)
            lev.append(f"| cap {cap:.0f} {k} | {s['mean']:+,.0f} | {s['t']:+.2f} | {s['p5']:+,.0f} | {s['mn']:+,.0f} | {mw((cap, k)):.1f} | {s['blk']} ({s['bm']}) |")
    out.append("Levels (REPLAY):\n\n| book | mean €/d | HAC t | day p5 | worst day | mean filled |MW| | blocks |\n|---|---|---|---|---|---|---|\n" + "\n".join(lev))
    for bcap in (60.0, 180.0):
        base = daily(pnl((bcap, "b1.0"), kown))
        rows = []
        for cap in (60.0, 180.0):
            for k in ["b1.0"] + keys:
                if (cap, k) == (bcap, "b1.0"):
                    continue
                rows.append(row(f"cap {cap:.0f} {k}", daily(pnl((cap, k), kown)) - base))
        out.append(f"\nPaired Δ vs baseline H13-nonight β=1 cap {bcap:.0f} (REPLAY):\n\n{HDR}\n" + "\n".join(rows))
# crowd x3 proxy at 180
out.append("\n### Crowd ×3 sensitivity (PROXY on REPLAY: real' −= 2·0.029·crowd_net; curves unchanged), own K 0.0195\n")
lev = []
for m in (1, 2, 3):
    for cap in (60.0, 180.0):
        for k in ["b1.0"] + keys:
            d = daily(pnl((cap, k), 0.0195, m=m)); s = st(d)
            lev.append(f"| crowd×{m} cap {cap:.0f} {k} | {s['mean']:+,.0f} | {s['t']:+.2f} | {s['p5']:+,.0f} | {s['mn']:+,.0f} | {s['blk']} ({s['bm']}) |")
out.append("| book | mean €/d | HAC t | day p5 | worst day | blocks |\n|---|---|---|---|---|---|\n" + "\n".join(lev))
for m in (3,):
    base = daily(pnl((60.0, "b1.0"), 0.0195, m=m))
    rows = [row(f"crowd×3 cap {cap:.0f} {k}", daily(pnl((cap, k), 0.0195, m=m)) - base)
            for cap in (60.0, 180.0) for k in ["b1.0"] + keys if (cap, k) != (60.0, "b1.0")]
    out.append(f"\nPaired Δ vs crowd×3 baseline β=1 cap 60:\n\n{HDR}\n" + "\n".join(rows))
print("\n".join(out))
