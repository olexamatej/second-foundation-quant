"""PnL-relevant atlas. (1) partial t of each factor in r ~ Ŝ + factor (removes the Ŝ over-scaling that wind/net-load
proxy for); (2) t of factor vs the per-MW sign PnL u = sign(Ŝ)·spread (does the factor tell when Ŝ's sign is right?);
(3) the sign-flip-relevant target: corr of factor with spread on hours where |Ŝ| < 10 (where a shift can flip q).
Day-clustered t per regime; ranked by same-sign count and min |t| of HIST/LIVE. -> out_partial.txt"""
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).parent
exec(open(HERE / "atlas.py").read().split("rows = []")[0])  # reuse D, REG, FAC, clus_t


def part_t(g, f, y):
    m = g[[f, "S"]].notna().all(1) & np.isfinite(y)
    g, y = g[m], y[m]
    if len(g) < 200 or g[f].std() == 0: return np.nan
    X = np.column_stack([np.ones(len(g)), g.S, (g[f] - g[f].mean()) / g[f].std()])
    b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    XtXi = np.linalg.inv(X.T @ X)
    G = pd.DataFrame(X * e[:, None]).groupby(g.index.floor("D").to_numpy()).sum().to_numpy()
    V = XtXi @ (G.T @ G) @ XtXi
    return b[2] / np.sqrt(V[2, 2])


D["u"] = np.sign(D.S) * D.spread
out = []; P = lambda *a: (print(*a), out.append(" ".join(str(x) for x in a)))
regs = list(REG)
for lab, fn in [("PARTIAL t: r ~ Ŝ + factor", lambda g, f: part_t(g, f, g.r.to_numpy(float))),
                ("SIGN-PnL t: u = sign(Ŝ)·spread ~ factor", lambda g, f: clus_t(g[f].to_numpy(float), g.u.to_numpy(float), g.index.floor("D").to_numpy())[1]),
                ("NEAR-ZERO t: spread ~ factor on |Ŝ|<10", lambda g, f: clus_t(g[f].to_numpy(float), g.spread.to_numpy(float), g.index.floor("D").to_numpy())[1] if True else 0)]:
    rows = {}
    for f in FAC:
        if f in ("S", "signS") and lab.startswith("PARTIAL"): continue
        rr = {}
        for k in regs + ["HIST", "LIVE"]:
            g = D[D.reg == k] if k in REG else D[D.set == k.lower()]
            if lab.startswith("NEAR"): g = g[g.S.abs() < 10]
            rr[k] = fn(g, f)
        rows[f] = rr
    W = pd.DataFrame(rows).T
    ref = np.sign(W.HIST + W.LIVE)
    W["same6"] = np.sign(W[regs]).eq(ref, axis=0).sum(1)
    W["z"] = (W.HIST + W.LIVE) / np.sqrt(2)
    W["stab"] = np.where(np.sign(W.HIST) == np.sign(W.LIVE), np.minimum(W.HIST.abs(), W.LIVE.abs()), 0) * W.same6 / 6
    W = W.sort_values("stab", ascending=False)
    pd.set_option("display.width", 250)
    P(f"\n[{lab}] top 20 by stability"); P(W.head(20).round(2).to_string())
(HERE / "out_partial.txt").write_text("\n".join(out))
