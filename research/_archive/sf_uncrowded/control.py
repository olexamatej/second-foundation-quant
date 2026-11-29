"""Post-hoc control (NOT tier-eligible, added after eval.py): is V1's 07-31+ gain composition or just smaller size?
Compares V1 cons50 with a uniform Ŝ'·m whose mean |q| matches V1's in the 07-31+ live hours, plus corr/hit per window."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent))
from eval import panel, proxy, st, NIGHT
P = panel(); S = pd.read_parquet(Path(__file__).with_name("out") / "S_all.parquet")
live = P.win != "hist"; tr = P.hour >= NIGHT
q = lambda s: np.minimum(60, s.abs() / 0.039)
sel = live & tr & P.win.isin(["L3", "L4", "L5"])
target = q(S["V1 cons50"])[sel].mean()
ms = np.linspace(0.3, 1, 71); m = ms[np.argmin([abs(q(S.base * x)[sel].mean() - target) for x in ms])]
print(f"mean |q| 07-31+: base {q(S.base)[sel].mean():.1f} V1 {target:.1f} -> uniform m {m:.2f}")
dwin = P.groupby("day").win.first()
for lab, s in [("V1 cons50", S["V1 cons50"]), (f"uniform x{m:.2f}", S.base * m), ("V8 fixF", S["V8 fixF"])]:
    d = proxy(P[live], s[live]) - proxy(P[live], S.base[live]); w = dwin.reindex(d.index)
    print(lab, {k: f"{st(d[w == k])['€/d']:.0f} (t {st(d[w == k])['t']:.2f})" for k in ["L1", "L2", "L3", "L4", "L5"]},
          "07-31+", f"{st(d[w.isin(['L3','L4','L5'])])['€/d']:.0f} (t {st(d[w.isin(['L3','L4','L5'])])['t']:.2f})")
print("\ncorr(Ŝ, spread) / sign hit, traded hours:")
for w in ["hist", "L1", "L2", "L3", "L4", "L5"]:
    g = tr & (P.win == w)
    print(w, {k: f"{np.corrcoef(S[k][g], P.spread[g])[0,1]:.3f}/{(np.sign(S[k][g]) == np.sign(P.spread[g])).mean():.3f}" for k in ["base", "V1 cons50", "V2 strth", "V8 fixF"]})
    if w in ("L3", "L4"):
        f = g & P.net.notna()
        print("   fund corr", {k: f"{np.corrcoef(S[k][f], P.fund[f])[0,1]:.3f}" for k in ["base", "V1 cons50", "V2 strth", "V8 fixF"]})
