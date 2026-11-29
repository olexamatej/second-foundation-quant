"""Leave-one-out deltas (LIVE minus arm, proxy k 0.02) on r3 sub-windows: up to and after the data the live commits were tuned on (<=02-16)."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import incr, numpy as np, pandas as pd
m=incr.load()
arms={'beta .05':dict(beta_q=0.05/0.039),'buy block off':dict(nobuy=False),'shape off':dict(shape_mw=0.0),'jump off':dict(jump_day=0.0,jump_night=0.0),'night jump off':dict(jump_night=0.0),'day jump 20':dict(jump_day=20.0)}
L=incr.book(m)
for nm,kw in arms.items():
    x=incr.proxy_day(m,L,0.02)-incr.proxy_day(m,incr.book(m,**kw),0.02)
    for lab,a,b in [('r3 to 02-04','2026-11-23','2027-02-04'),('r3 02-05..02-16','2027-02-05','2027-02-16'),('r3 02-17..04-04 (after all selections)','2027-02-17','2027-04-04')]:
        y=x[(x.index>=a)&(x.index<=b)]; print(f'{nm:15s} {lab:40s} {y.mean():+7.0f} t{incr.tstat(y):+.2f} n{len(y)}')
