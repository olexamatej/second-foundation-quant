"""Pre-registered 60 MW test: does the crowd effect scale with MW (mechanism) or stay fixed in EUR (confound)?
Run after analyze.py (reads data/daily.csv).  uv run python -I research/crowd_mech/test60.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import numpy as np
import pandas as pd

import analyze as a

d = pd.read_csv(a.D / "daily.csv", index_col=0)
d["crowd"] = np.where(d.n_fs >= 3, "sell", np.where(d.n_fb >= 3, "buy", "none"))
d["N"] = d.n_fb - d.n_fs                       # net full-side team count (EUR-confound world: effect ∝ N, not N·cap)
d["Fc60"] = d.Fc * d.c60
print("days by cap:", d.cap.value_counts().to_dict())
for cap, s in d.groupby("cap"):
    g = s.groupby("crowd").rS.agg(["size", "mean", lambda x: x.std() / np.sqrt(len(x))])
    g.columns = ["days", "rS", "se"]
    nsell = s[s.crowd == "sell"].n_fs.mean()
    diff = g.rS.get("sell", np.nan) - g.rS.get("none", np.nan)
    se = np.hypot(g.se.get("sell", np.nan), g.se.get("none", np.nan))
    print(f"cap {cap:g}: sell−none rS diff {diff:+.2f} ± {se:.2f} (mean n_fs on sell days {nsell:.1f})\n{g.round(2).to_string()}")


def reg(name, s, y, xs):
    s = s.dropna(subset=[y] + xs)
    X = np.column_stack([np.ones(len(s))] + [s[c].values for c in xs])
    bb, se = a.nw(X, s[y].values)
    print(f"{name:40s} n={len(s):3d} " + "  ".join(f"{c} {bb[i + 1]:+.4f}±{se[i + 1]:.4f}" for i, c in enumerate(xs)))
    return bb, se


base = ["lag_sign", "lag_rS", "c60"]
print("\nMW world: Fc slope equal across caps, Fc60 ≈ 0.  EUR world: N explains, Fc60 ≈ −2/3 of Fc slope")
for y in ("rS", "rD", "rR"):
    reg(f"{y} ~ Fc + Fc×c60", d, y, ["Fc", "Fc60"] + base)
    reg(f"{y} ~ N (EUR world) vs Fc horse race", d, y, ["N", "Fc"] + base)
s60 = d[d.cap == 60]
if len(s60) >= 10:
    for y in ("rS", "rD", "rR"):
        reg(f"cap 60 only {y} ~ Fc + lag", s60, y, ["Fc", "lag_sign", "lag_rS"])
        reg(f"cap 60 only {y} ~ n_fs + n_fb + lag", s60, y, ["n_fs", "n_fb", "lag_sign", "lag_rS"])
# window around the switch: last 30 days at 20 vs 60 MW days, sell-crowd days only
w20 = d[d.cap == 20].tail(30)
print(f"\nlast 30 @20 sell days rS {w20[w20.crowd == 'sell'].rS.mean():+.2f} (n {int((w20.crowd == 'sell').sum())}), "
      f"none {w20[w20.crowd == 'none'].rS.mean():+.2f};  @60 sell {s60[s60.crowd == 'sell'].rS.mean():+.2f} "
      f"(n {int((s60.crowd == 'sell').sum())}), none {s60[s60.crowd == 'none'].rS.mean():+.2f}")
