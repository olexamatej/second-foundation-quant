"""P(1.) bootstrap: gap G0 = −281k to the leader, 720 days at 180 MW; daily Δ(us − best leader) per MW resampled
in 5-day blocks from live days, scaled linearly to 180 MW (impact haircut h applies to both sides equally).
Leader each path = aLLMonds (current #1); 'best of 6' = max over gex/aLLMonds/Gaians/MCM/Els/Bazar cumulative.
  uv run python -I research/leaders60/mc.py
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import leaders as L

P, B, M, Un = L.load()
done = B.index[B.settled_hours == 24]
cap = B.cap_mw[done]
X = P.loc[done, L.LEAD + [L.US]].fillna(0.0).div(cap, axis=0)
G0, DAYS, NP, BLK = -281_000.0, 720, 4000, 5
rng = np.random.default_rng(1)
wins = {"60MW live (07-31..)": done[cap == 60], "v2rs live 03-29..07-30 @20": done[(done >= "2025-03-29") & (cap == 20)],
        "all live": done}
for lab, w in wins.items():
    A = X.loc[w].to_numpy()  # days x (6 leaders + us)
    n = len(A)
    starts = rng.integers(0, max(1, n - BLK), size=(NP, DAYS // BLK))
    idx = (starts[:, :, None] + np.arange(BLK)).reshape(NP, -1) % n
    cum = A[idx].sum(axis=1) * 180 * 0.7  # (NP, 7)
    tot = P.loc[done, L.LEAD + [L.US]].sum()
    final = tot.to_numpy()[None, :] + cum
    p1 = (final[:, -1] > final[:, :-1].max(axis=1)).mean()
    d = A[:, -1] - A[:, :6].max(axis=1)
    print(f"{lab:28s} n={n:3d} us−avgleader {np.mean(A[:, -1] - A[:, :6].mean(axis=1)):+7.1f} EUR/MW/d  "
          f"P(1.)={p1:.3f}  E[us−best]={np.mean(final[:, -1] - final[:, :-1].max(axis=1)) / 1e3:+.0f}k")
print("standings k EUR:", (P.loc[done, L.LEAD + [L.US]].sum() / 1e3).round(0).to_dict())
