"""Qmax at 180 MW across crowd worlds incl. the calibrated effective worlds (calib.py: realised damage at 20→60 was
~0.68 of the linear ×3.36 prediction, so a ×2 / ×3 crowd acts like ×1.68 / ×2.36). All-days mean, EUR/day, + regret.
Run: .venv/bin/python -I research/sf180_search/regret.py > research/sf180_search/out_regret.txt"""
import numpy as np, pandas as pd
from search import KS, day_pnl, load, tstat
from qmax import book, GRID
g = load()
days = sorted(g.d.unique()); B = days[len(days)//2:]
worlds = (1, 1.68, 2, 2.36, 3)
for k in KS:
    M = pd.DataFrame({w: {qm: day_pnl(g, book(g, qm), k, w).mean() for qm in GRID} for w in worlds})
    T = pd.DataFrame({w: {qm: tstat(day_pnl(g, book(g, qm), k, w) - day_pnl(g, book(g, 180), k, w)) if qm < 180 else np.nan
                          for qm in GRID} for w in worlds})
    R = M.max() - M
    print(f"\nK {k}: mean EUR/day by Qmax (rows) × crowd world (cols)\n{M.round(0).to_string()}")
    print(f"paired t vs Qmax 180:\n{T.round(2).to_string()}")
    print(f"max regret over worlds 1/1.68/2.36 (calibrated): {R[[1,1.68,2.36]].max(axis=1).round(0).to_dict()}")
    print(f"max regret over worlds 1/2/3 (linear): {R[[1,2,3]].max(axis=1).round(0).to_dict()}")
