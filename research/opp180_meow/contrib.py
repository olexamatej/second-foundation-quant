"""In-sample split of Meow's r3 PnL by fitted component (full model), by month and regime; plus hour profile of the
Meow - 0.53*us residual exposure (what they do that our book does not)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from feats import build, team_panel; from fit import ols, design, SETS
h = build(); h = h[(h.phase == "r3") & (h.day <= "2027-06-28")].dropna(subset=["shape14", "mom7v", "us"])
F = SETS["full"]; X = design(h, F); p = team_panel(h, "Meow").reindex(X.index)
b, t, r2, e = ols(X.values, p.values)
C = X * b; C["resid"] = e; C["total"] = p
grp = {"Ŝ-like (us)": ["us"], "fd lvl+shape": ["fd_lvl", "fd_shape"], "const+wind_lvl": ["one", "wind_lvl"],
       "solar/wind/load shape": ["sol_shape", "wind_shape", "load_shape"], "shape14+mom7+th": ["shape14", "mom7v", "th_lvl"],
       "resid": ["resid"], "total": ["total"]}
G = pd.DataFrame({k: C[v].sum(axis=1) for k, v in grp.items()})
reg = pd.read_parquet(Path(__file__).resolve().parents[2] / "data/opp180_meow/teams.parquet"); reg = reg[reg.team == "Meow"].set_index("day").regime
print("Meow r3 component EUR/day by month (in-sample, full model, R2 %.2f)" % r2)
print(G.groupby(G.index.str[:7]).mean().round(0).to_string())
print("\nby regime"); print(G.groupby(reg.reindex(G.index).values).mean().round(0).to_string())
print("\nall r3"); print(G.mean().round(0).to_string())

# residual: concentration and convexity (option-like / limit-order fills earn on |spread|, not on sign)
Sab = h.assign(a=h.y.abs()).groupby("day").a.sum().reindex(G.index); S = h.groupby("day").y.sum().reindex(G.index)
r = G["resid"]; tot = G["total"]
print("\nMeow total r3 mean %.0f, ex-top-5 %.0f, ex-top-10 %.0f, top-5 days:" % (tot.mean(), tot.drop(tot.nlargest(5).index).mean(), tot.drop(tot.nlargest(10).index).mean()))
print(tot.nlargest(5).round(0).to_string())
for nm, x in (("sum|y|", Sab), ("|S|", S.abs())):
    bb = np.polyfit(x, r, 1); print(f"resid on {nm}: slope {bb[0]:+.2f} EUR per EUR/MWh (corr {np.corrcoef(x, r)[0,1]:+.2f})")
