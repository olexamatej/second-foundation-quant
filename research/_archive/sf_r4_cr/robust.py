"""Robustness for task 1: total imbalance (crowd + ours), per half, DA mechanics, residual on S-error."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from analyse import panel, ols, fmt
d = panel().dropna(subset=["S", "spread"])
d["tot"] = d.others + d.ours
d["err"] = d.spread - d.S
L = []
for ph, g in d.groupby("half"):
    dd = g.groupby("day")[["spread", "S", "others", "tot", "err", "xcap"]].mean().reset_index()
    r = [f"{ph}:"]
    for x in ["others", "tot"]:
        r.append(f"h-FE K[{x}] {fmt(ols(f'spread ~ S + {x} + C(day)', g), x)}")
        r.append(f"day K[{x}] {fmt(ols(f'spread ~ S + {x}', dd, hc=True), x)}")
    r.append(f"day err~tot {fmt(ols('err ~ tot', dd, hc=True), 'tot')}")
    r.append(f"day err~tot+S {fmt(ols('err ~ tot + S', dd, hc=True), 'tot')}")
    r.append(f"hour DA~tot dayFE {fmt(ols('da ~ tot + C(day)', g), 'tot')}")
    # lagged crowd (gate-legal: D-1 day mean known via released curve? curves release after delivery; use D-2)
    L.append(" | ".join(r))
# lag-2 day crowd predicting S error at day level (gate legal: curve of D-2 released before gate of D? check)
dd = d.groupby(["half", "day"])[["err", "tot", "spread", "S"]].mean().reset_index()
dd["tot_l1"] = dd.groupby("half").tot.shift(1); dd["tot_l2"] = dd.groupby("half").tot.shift(2)
for ph, g in dd.groupby("half"):
    L.append(f"{ph}: day err ~ tot(D-1) {fmt(ols('err ~ tot_l1', g, hc=True), 'tot_l1')}  ~ tot(D-2) {fmt(ols('err ~ tot_l2', g, hc=True), 'tot_l2')}"
             f"  spread ~ S + tot(D-1) {fmt(ols('spread ~ S + tot_l1', g, hc=True), 'tot_l1')}")
t = "\n".join(L); print(t); (Path(__file__).resolve().parent / "out/robust.txt").write_text(t)
