"""Increment by r3 sub-window: h1/h2 halves and the post-flip window (from 2027-02-01, field midday tilt short and
residual >= 0), with t. K = 0.0195."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cand import C, inc, PER, tstat, live_book, Q0
q_nob = live_book(buy_off=False)
X = {n: inc(f()) for n, f in C.items()}; X['LIVE BUY_OFF 10-13 value'] = inc(Q0 - q_nob, q0=q_nob)
for n, x in X.items():
    r = x[PER == 'r3']; h = len(r) // 2
    parts = [('h1', r.iloc[:h]), ('h2', r.iloc[h:]), ('>=02-01', r[r.index >= '2027-02-01']), ('>=03-01', r[r.index >= '2027-03-01'])]
    print(f'{n:48s} ' + '  '.join(f'{k} {v.mean():+6.0f} (t {tstat(v):+.2f})' for k, v in parts))
