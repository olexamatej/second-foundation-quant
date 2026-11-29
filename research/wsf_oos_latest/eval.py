import sys, numpy as np, pandas as pd
TAG = sys.argv[1]; WIN = dict(w.split("=") for w in sys.argv[2:])
ARMS = ["v2a_pure_fast", "v2a_fast", "v2a_resid", "v2a_nowind", "v2a_soft", "v2a_full"]
H = {a: pd.read_parquet(f"/tmp/wsf/out/orders_{a}_{TAG}.parquet").set_index("t") for a in ["active"] + ARMS}
def hit(h):
    m = h.q != 0; return (np.sign(h.q[m]) == np.sign(h.spread[m])).mean()
for wn, ab in WIN.items():
    a, b = ab.split("..")
    sl = {k: v[(v.index >= pd.Timestamp(a, tz="UTC")) & (v.index < pd.Timestamp(b, tz="UTC") + pd.Timedelta(days=1))] for k, v in H.items()}
    act = sl["active"]; ad = act.pnl.groupby(act.index.floor("D")).sum()
    print(f"\n## {wn} {a}..{b}: days {len(ad)}, active {ad.sum()/1e3:+.0f}k, hit {hit(act):.3f}")
    print("| arm | arm k€ | Δ k€ | t | ex-top5 Δ | days won | hit | gate |")
    for k in ARMS:
        h = sl[k]; d = h.pnl.groupby(h.index.floor("D")).sum().reindex(ad.index).fillna(0) - ad
        t = d.mean() / d.std(ddof=1) * np.sqrt(len(d)); ex = d.drop(d.nlargest(5).index).sum()
        print(f"| {k} | {h.pnl.sum()/1e3:+.0f} | {d.sum()/1e3:+.0f} | {t:+.2f} | {ex/1e3:+.0f} | {(d>0).sum()}/{len(d)} | {hit(h):.3f} | {'PASS' if t>=2 and ex>0 else 'fail'} |")
