"""Overfit check: pick each family's best params on live days < 2025-04-01, report corr on days >= 2025-04-01.

  .venv/bin/python research/rival_proxy/fit_oos.py
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from load import RIVALS, SHORT, hours, spread_matrix, teams  # noqa: E402
from fit_live import hour_bias, pos_matrix  # noqa: E402

P, H = teams(), hours()
M = spread_matrix(H)
us = H.pivot(index="day", columns="h", values="us_mwh")
hb = hour_bias(M)
days = [d for d in M.index if d in P.index and P.loc[d, "settled"] == 24]
tr = [d for d in days if d < "2025-04-01"]; te = [d for d in days if d >= "2025-04-01"]
grid = []
for nd, w1, c in itertools.product([0, 1, 2, 4, 6, 13], [0.0, 1.0, 2.0], [-400, -200, -100, -50, 0, 50, 100, 1e9, -1e9]):
    if nd == 0 and w1 == 0 and abs(c) < 1e8:
        continue
    for beta, gamma in itertools.product([0.0, 0.5, 1.0], [0.0, 0.5, 1.0]):
        x = 20 * (pos_matrix(M, nd, w1, c, beta, hb, gamma, us) * M).sum(axis=1)
        grid.append(((nd, w1, c, beta, gamma), x))
fams = {"a": lambda p: p[2] == 0 and p[3] == 0 and p[4] == 0, "c": lambda p: p[4] == 0, "d": lambda p: True}
lines = [f"train {len(tr)} d (<04-01), test {len(te)} d"]
for t in RIVALS:
    y = P[t]
    tr_ = [d for d in tr if pd.notna(y[d])]; te_ = [d for d in te if pd.notna(y[d])]
    out = []
    for f, cond in fams.items():
        c = [(np.corrcoef(y[tr_], x[tr_])[0, 1], p, x) for p, x in grid if cond(p)]
        ctr, p, x = max(c, key=lambda z: z[0])
        cte = np.corrcoef(y[te_], x[te_])[0, 1]
        out.append(f"{f}: in {ctr:.2f} oos {cte:.2f} {p}")
    lines.append(f"{SHORT[t]:9s} " + " | ".join(out))
txt = "\n".join(lines)
(Path(__file__).resolve().parent / "out" / "fit_oos.txt").write_text(txt)
print(txt)
