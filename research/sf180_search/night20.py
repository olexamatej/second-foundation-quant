"""The live night rule changed to |Ŝ| ≥ 20 in 00-05 (uncommitted bot/strategy.py at 01:xx UTC). Qmax on top of it.
Run: .venv/bin/python -I research/sf180_search/night20.py > research/sf180_search/out_night20.txt"""
import numpy as np, pandas as pd
from search import K_SIZE, KS, day_pnl, hrs, load, tstat
g = load()
days = sorted(g.d.unique()); A, B = days[:len(days)//2], days[len(days)//2:]
def bk(qmax, rule):
    q = np.clip(g.s_hat / (2 * K_SIZE), -qmax, qmax)
    n = hrs(g.hr, 0, 5)
    if rule == "off": return q.where(~n, 0)
    if rule == "n20": return q.where(~n | (g.s_hat.abs() >= 20), 0)
    return q
print("EUR/day all days (A | B); Δ vs n20 at the same cap world; t all-days")
for w in (1, 1.68, 2.36, 3):
    for k in KS:
        for cap, qm in ((60, 60), (180, 180), (180, 90), (180, 60), (180, 45)):
            base = day_pnl(g, bk(cap, "n20"), k, w)
            for rule in ("full", "off", "n20"):
                p = day_pnl(g, bk(qm, rule), k, w); d = p - base
                if cap == 60 and w != 1: continue
                print(f"x{w} K{k} cap{cap} qmax{qm} {rule:4s}: {p.mean():9,.0f} ({p[A].mean():9,.0f} | {p[B].mean():9,.0f})"
                      f"  Δ vs n20@{cap}: {d.mean():8,.0f} t {tstat(d) if d.std()>0 else 0:5.2f}")
