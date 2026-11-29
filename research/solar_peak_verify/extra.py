"""Post-hoc (NOT pre-registered) diagnostics: overlay only in 06-23 (no night leg, as mid180_size), and the recent days."""
import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from score import *

Q0 = book()
rows = []
for cs, L in ((5, 28), (5, 56), (10, 28), (10, 56)):
    ov = np.where(NIGHT, 0.0, overlay(cs, L))
    for K in (0.0087, 0.02, 0.028, 0.034, 0.05):
        s = summ(inc(book(ov), Q0, K)); s.update(name=f'DAYONLY cs{cs} L{L}', K=K); rows.append(s)
    ovn = np.where(NIGHT, overlay(cs, L), 0.0)
    s = summ(inc(book(ovn), Q0, 0.02)); s.update(name=f'NIGHTONLY cs{cs} L{L}', K=0.02); rows.append(s)
G = pd.DataFrame(rows)
pd.set_option('display.width', 300)
print(G[['name', 'K', 'r3', 't_r3', 'ex5', 'worst', 't_h1', 't_h2', 'mpos', 't_r2a', 't_r2b', 't_2324', 't_pre', 'z', 'live_cfg', 'mon']].round(2).to_string(index=False))
x = inc(book(overlay(10, 28)), Q0, 0.02)
print('\nPRIMARY last 20 days (EUR):'); print(x[x.index >= '2027-04-14'].round(0).to_string())
x2 = inc(book(np.where(NIGHT, 0.0, overlay(10, 28))), Q0, 0.02)
print('DAYONLY cs10 L28 last 20 days:'); print(x2[x2.index >= '2027-04-14'].round(0).to_string())
