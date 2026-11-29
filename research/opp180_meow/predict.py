"""Do Meow's loadings predict spreads (gate-legal)? Hourly slope of y on feature, day-clustered t, by era/month.
Also r3 partial slope controlling for our logged book q_us."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from feats import build

def slope(x, y, g, Z=None):
    X = np.column_stack([np.ones(len(x)), x] + ([] if Z is None else [Z]))
    b = np.linalg.lstsq(X, y, rcond=None)[0]; e = y - X @ b
    XtXi = np.linalg.pinv(X.T @ X); meat = np.zeros((X.shape[1],) * 2)
    for _, idx in pd.Series(np.arange(len(y))).groupby(g.values):
        s = X[idx.values].T @ e[idx.values]; meat += np.outer(s, s)
    V = XtXi @ meat @ XtXi
    return b[1], b[1] / np.sqrt(V[1, 1])

h = build()
h["era"] = np.where(h.phase == "r2", np.where(h.day < "2026-01-01", "r2_2025", "r2_2026"), "r3")
h["mon"] = h.day.str[:7]
F = ["fd_lvl", "fd_shape", "fd", "w4", "wind_lvl", "sol_shape", "load_shape", "th_lvl"]
print("slope of y (EUR/MWh) per unit feature [t], hourly, day-clustered")
for era, x in list(h.groupby("era")) + [("r3 Mar-Jun", h[(h.era == "r3") & (h.day >= "2027-03-01")]), ("r3 May-Jun", h[(h.era == "r3") & (h.day >= "2027-05-01")])]:
    print(f"{era:11s} n_d={x.day.nunique():3d} " + " ".join(f"{f}={slope(x[f].values, x.y.values, x.day)[0]:+.2f}[{slope(x[f].values, x.y.values, x.day)[1]:+.1f}]" for f in F))
r3 = h[h.era == "r3"].dropna(subset=["q_us"])
print("\nr3 partial on q_us (controls for our book):")
for f in F:
    b, t = slope(r3[f].values, r3.y.values, r3.day, r3.q_us.values); print(f"  {f}: {b:+.2f} [{t:+.1f}]")
print("\ncorr of our book q_us with features (r3):", {f: round(np.corrcoef(r3[f], r3.q_us)[0, 1], 2) for f in F})
print("\nby month fd slope [t] (fd per 10 EUR):")
for m, x in h.groupby("mon"):
    b, t = slope(x.fd.values, x.y.values, x.day); b2, t2 = slope(x.fd_shape.values, x.y.values, x.day)
    print(f"  {m} fd {b:+.2f}[{t:+.1f}]  fd_shape {b2:+.2f}[{t2:+.1f}]")
