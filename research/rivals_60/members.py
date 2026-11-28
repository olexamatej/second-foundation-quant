"""Identical-PnL cluster membership per day + weekly cluster size and membership frequency. Needs an.py run first (P.pkl, Dd.pkl)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).parent / "data"
P = pd.read_pickle(D / "P.pkl"); Dd = pd.read_pickle(D / "Dd.pkl")
last = int(sys.argv[1]) if len(sys.argv) > 1 else 21
ab = {t: t[:6] for t in P.columns}
big = []
for d in P.index:
    v = P.loc[d].dropna().round(0); vc = v.value_counts()
    if len(vc) and vc.iloc[0] >= 3:
        p = vc.index[0]; mem = sorted(v[v == p].index)
        side = "S" if np.isclose(p, -Dd.fb[d], rtol=3e-3, atol=5) else "B" if np.isclose(p, Dd.fb[d], rtol=3e-3, atol=5) else "?"
        big.append((d, int(Dd.cap[d]), side, len(mem), mem))
    else:
        big.append((d, int(Dd.cap[d]), "-", 0, []))
B = pd.DataFrame(big, columns=["day", "cap", "side", "n", "mem"]).set_index("day")
for d, r in B.iloc[-last:].iterrows():
    print(d, r.cap, r.side, r.n, " ".join(ab[t] for t in r.mem))
B["w"] = pd.to_datetime(B.index).to_period("W").astype(str)
print("\nweekly mean largest identical cluster (n) and share of days with cluster>=5")
print(B.groupby("w").n.agg(["mean", lambda x: (x >= 5).mean()]).round(2).iloc[-12:].T.to_string())
for win in (30, 14):
    sub = B.iloc[-win:]
    cnt = pd.Series([t for m in sub.mem for t in m]).value_counts()
    print(f"\nmembership freq last {win} days (days with cluster>=3: {(sub.n >= 3).sum()}):", cnt.to_dict())
B.to_pickle(D / "B.pkl")
