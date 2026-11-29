"""Paired daily summary of out/h_*.parquet vs a_live (total, Δ, t, Δ in MAM months, per half-year)."""
from pathlib import Path

import numpy as np
import pandas as pd

O = Path(__file__).parent / "out"
R = pd.concat([pd.read_parquet(f) for f in sorted(O.glob("h_*.parquet"))])
D = R.groupby(["mw", "day", "variant"])["pnl"].sum().unstack("variant")
rows = []
for L, P in D.groupby(level="mw"):
    P = P.droplevel(0)
    mam = pd.to_datetime(P.index).month.isin([3, 4, 5])
    for v in P.columns:
        dd = P[v] - P["a_live"]
        t = lambda x: x.mean() / x.std() * np.sqrt(len(x)) if x.std() > 0 else 0.0
        rows.append({"mw": L, "variant": v, "n": len(P), "total_k": P[v].sum() / 1e3, "vs_a_k": dd.sum() / 1e3,
                     "t": t(dd), "MAM_vs_a_k": dd[mam].sum() / 1e3, "MAM_t": t(dd[mam]),
                     "worst_day_k": P[v].min() / 1e3})
S = pd.DataFrame(rows).round(2)
print(S.to_string(index=False))
S.to_csv(O / "hist_summary.csv", index=False)
