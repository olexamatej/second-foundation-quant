"""Profile regression: PnL_d = sum_k b_k * sum_h f_k(d,h) y_dh. b_k = MW held per unit feature. HC1 t."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from feats import build, team_panel

def ols(X, y):
    X = np.asarray(X, float); y = np.asarray(y, float); n, k = X.shape
    XtXi = np.linalg.pinv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    V = XtXi @ (X.T * e ** 2) @ X @ XtXi * n / (n - k)
    return b, b / np.sqrt(np.diag(V)), 1 - e.var() / y.var(), e

def design(h, F):
    X = h[F].multiply(h.y, axis=0).groupby(h.day).sum()
    return X

def cv_r2(X, y, k=5):
    idx = np.array_split(np.arange(len(y)), k); pr = np.zeros(len(y))
    for te in idx:
        tr = np.setdiff1d(np.arange(len(y)), te); b = np.linalg.pinv(X[tr].T @ X[tr]) @ X[tr].T @ y[tr]; pr[te] = X[te] @ b
    return 1 - ((y - pr) ** 2).sum() / ((y - y.mean()) ** 2).sum()

SETS = {
 "blocks": ["b_night", "b_morn", "b_sol", "b_eve", "b_late"],
 "full": ["one", "us", "sol_shape", "wind_lvl", "wind_shape", "load_shape", "fd_lvl", "fd_shape", "shape14", "mom7v", "th_lvl"],
 "full+blocks": ["us", "b_night", "b_morn", "b_sol", "b_eve", "b_late", "sol_shape", "wind_lvl", "wind_shape", "fd_lvl", "fd_shape", "shape14", "mom7v"],
}
if __name__ == "__main__":
    h = build(); h = h[h.phase == "r3"].dropna(subset=["shape14", "mom7v", "us"])
    teams = sys.argv[1:] or ["Meow", "bahnaci.cz", "Els Quantre Fantàstics"]
    for team in teams:
        p = team_panel(h, team)
        for per, lo, hi in (("r3", "2026-11-23", "2027-06-28"), ("Dec-Feb", "2026-12-01", "2027-02-28"), ("Mar-Jun", "2027-03-01", "2027-06-28")):
            hh = h[(h.day >= lo) & (h.day <= hi)]
            for nm, F in SETS.items():
                X = design(hh, F); yy = p.reindex(X.index); m = yy.notna(); X, yy = X[m], yy[m]
                if len(yy) < 30: continue
                b, t, r2, e = ols(X.values, yy.values)
                cv = cv_r2(X.values, yy.values.astype(float))
                print(f"{team:24s} {per:8s} {nm:12s} n={len(yy)} R2={r2:.2f} cvR2={cv:.2f} | " +
                      " ".join(f"{f}={bb:+.1f}({tt:+.1f})" for f, bb, tt in zip(F, b, t)))
        print()
