"""Paired Δ(nowcast − A) per K from out/hist vs the rollback harness's A files."""
import numpy as np, pandas as pd
from pathlib import Path
H = Path(__file__).resolve().parent
R = H.parents[1] / "sf60_diag/rollback/out/hist"
for k in ("0.0087", "0.02", "0.028"):
    a = pd.read_csv(R / f"kr{k}/A_180_10.csv").set_index("day").pnl
    x = pd.read_csv(H / f"out/hist/kr{k}/A_180_10.csv").set_index("day").pnl
    d = (x - a).dropna()
    t = lambda s: s.mean() / s.std() * np.sqrt(len(s))
    mo = d.groupby(d.index.str[:7]).sum()
    d24 = d[d.index >= "2024-01-01"]
    print(f"K {k}: A {a.mean():8.0f}  Δ {d.mean():+7.0f} €/d (t {t(d):+.2f})  drop-top5 {d.sort_values().iloc[:-5].mean():+7.0f}"
          f"  months +{(mo > 0).sum()}/−{(mo < 0).sum()}  2024-only Δ {d24.mean():+7.0f} (t {t(d24):+.2f})  n {len(d)}")
