"""Paired daily Δ (variant − base) from two runs/summary files: total, t, ex-top-5, months +/−."""
import json, sys, numpy as np, pandas as pd
def s(r):
    d = json.load(open(f"../../runs/summary/{r}.json")); return pd.Series(d["period_scores"], index=d["period_ids"]), d
v, dv = s(sys.argv[1]); b, db = s(sys.argv[2])
d = (v - b).dropna(); n = len(d)
t = d.mean() / d.std(ddof=1) * np.sqrt(n) if d.std() > 0 else float("nan")
ex = d.drop(d.nlargest(5).index)
m = d.groupby(d.index.str[:7]).sum()
print(f"{sys.argv[1]} vs {sys.argv[2]}: n={n} mean Δ {d.mean():+.0f} €/day total {d.sum()/1e3:+.0f}k t {t:+.2f} "
      f"ex-top5 mean {ex.mean():+.0f} (t {ex.mean()/ex.std(ddof=1)*np.sqrt(len(ex)):+.2f}) months +{(m>0).sum()}/−{(m<0).sum()} "
      f"changed days {(d.abs()>1e-6).sum()} | gate: {dv.get('gate')}")
