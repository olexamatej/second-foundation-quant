"""Drill-down on the attributed hours: hour x component, jump by |z|, month table, counterfactual fixes (impact q*(y-Kq))."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
A, B = sys.argv[1] if len(sys.argv) > 1 else "2027-05-01", sys.argv[2] if len(sys.argv) > 2 else "2027-06-30"
W = pd.read_parquet(HERE / "cache" / f"hours_{A}_{B}.parquet")
nd = W.day.nunique(); out = []
P = lambda *a: out.append(" ".join(str(x) for x in a))
comps = ["c_sday", "c_sintra", "c_shape", "c_jump", "c_night", "c_rhat"]
HC = pd.DataFrame({c: (W[c] * W.y).groupby(W.h).sum() / nd for c in comps})
HC["total"] = W.groupby("h").pnl.sum() / nd
P(f"{A}..{B} ({nd} d) HOUR x COMPONENT EUR/day"); P(HC.round(0).to_string())
P("\nmean MW by hour: shape tilt, jump, residual")
P(W.groupby("h")[["c_shape", "c_jump", "res"]].mean().round(1).T.to_string())
day = W.groupby("day").agg(z=("z", "first"), jump=("c_jump", lambda s: 0), y=("y", "mean"))
day["jump"] = (W.c_jump * W.y).groupby(W.day).sum(); day["night"] = (W.c_night * W.y).groupby(W.day).sum()
day["bin"] = pd.cut(day.z.abs(), [0, .25, .5, 1, 9])
P("\nJUMP pnl by |z| (EUR/day within bin)"); P(day.groupby("bin", observed=True)[["jump", "night"]].agg(["mean", "size", "sum"]).round(0).to_string())
P("corr(z, day-mean spread 06-11)", round(np.corrcoef(day.z, W[(W.h >= 6) & (W.h < 12)].groupby("day").y.mean())[0, 1], 2))
W["m"] = W.day.dt.to_period("M")
P("\nMONTH x COMPONENT EUR/day"); P((pd.DataFrame({c: (W[c] * W.y) for c in comps + []}).assign(pnl=W.pnl).groupby([W.m, W.day]).sum().groupby(level=0).mean()).round(0).to_string())

def tstat(s): return s.mean() / (s.std(ddof=1) / np.sqrt(len(s)))
def delta(dq, K):  # realised spread already holds our impact; extra dq moves it by -K*dq
    q2 = W.q + dq
    return ((q2 * (W.y - K * dq)) - W.q * W.y).groupby(W.day).sum()
cands = {
    "shape off": -W.c_shape,
    "shape off 08-12": np.where(W.h.between(8, 12), -W.c_shape, 0.0),
    "jump z clipped to +-1": np.where(W.z.abs() > 1, W.c_jump * (1 / W.z.abs() - 1), 0.0),
    "jump day-hours off": -W.c_jump,
    "night book off": -W.c_night,
}
P("\nCOUNTERFACTUAL deltas vs realised (EUR/day, t, ex-top-5-days sum/nd)")
for n, dq in cands.items():
    for K in (0.0195, 0.03):
        s = delta(pd.Series(dq, index=W.index).fillna(0.0), K)
        ex5 = s.sort_values().iloc[:-5].sum() / nd
        P(f"  {n:26s} K {K}: {s.mean():8,.0f} (t {tstat(s):5.2f}) ex-top5 {ex5:8,.0f}")
txt = "\n".join(out); print(txt); (HERE / f"drill_{A}_{B}.txt").write_text(txt + "\n")
