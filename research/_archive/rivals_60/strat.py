"""Per-team strategy decomposition on the last N complete days (default 60). Needs an.py output (P.pkl, Dd.pkl).
OLS of team daily PnL on gate-legal rule benchmarks (all at cap, zero friction):
  lagAM = sign(sum D-1 0-11 UTC)·full_buy, sell = -full_buy (permanent short), hb = hourly-bias benchmark, us = our PnL (fundamental proxy).
Also: best full-sell threshold c on D-1 morning sum (full sell iff am_{D-1} < c), accuracy vs base rate.
  uv run python -I research/rivals_60/strat.py [N]
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
D = Path(__file__).parent / "data"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
P = pd.read_pickle(D / "P.pkl"); Dd = pd.read_pickle(D / "Dd.pkl")
comp = Dd.complete.fillna(False).astype(bool)
am1 = Dd.am.shift(1); l1 = Dd.sum_s.shift(1)
w = comp[comp].index[-N:]
X = pd.DataFrame({"lagAM": np.sign(am1) * Dd.fb, "sell": -Dd.fb, "hb": Dd.hb, "us": P["bahnaci.cz"]}).loc[w]
top = P.loc[comp].sum().sort_values(ascending=False).index[:12]
print(f"last {len(w)} days {w[0]}..{w[-1]}")
print("team | b_lagAM b_sell b_hb b_us R2 | full-sell rule: am1<c  acc (base) | full-side days | mean |pnl|/|fb| on non-full days")
for t in top:
    y = P.loc[w, t]
    A = np.c_[np.ones(len(w)), X.values]
    b, *_ = np.linalg.lstsq(A, y.values, rcond=None)
    r2 = 1 - ((y.values - A @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    fs = np.isclose(y, -Dd.fb[w], rtol=3e-3, atol=5); fb = np.isclose(y, Dd.fb[w], rtol=3e-3, atol=5)
    best = max(((((am1[w] < c) == fs).mean(), c) for c in range(-1200, 801, 50)), key=lambda z: z[0])
    nf = ~(fs | fb) & (Dd.fb[w].abs() > 2000)
    sc = (y[nf].abs() / Dd.fb[w][nf].abs()).median()
    print(t[:20].ljust(20), np.round(b[1:], 2), round(r2, 2), "| c=", best[1], round(best[0], 2), f"({1 - fs.mean():.2f})",
          "|", int(fs.sum()), int(fb.sum()), "|", round(sc, 2))
