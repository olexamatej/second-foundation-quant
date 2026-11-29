"""Screen: gross unit-strategy PnL (EUR/day per 1 MW per 10 EUR/MWh of signal) of persistence signals, by target block.
AM1 = D-1 hours 00-11 mean (released at gate per bot/_v2r_core.py), D2 = D-2 full-day mean (strict lag-2 legal),
PM1 = D-1 12-23 (NOT legal, shown as information-horizon reference only)."""
import sys; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 400)
h, P = load()
S = wide(h, 'spread'); days = S.index
BL = {'all': range(24), 'night': range(0, 6), 'morn': range(6, 10), 'solar': range(10, 16), 'eve': range(16, 21), 'late': range(21, 24)}
V = ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual', 'spread']
sig = {}
for v in V:
    W = wide(h, v)
    sig[v + '_AM1'] = W[list(range(12))].mean(axis=1).shift(1)
    sig[v + '_PM1'] = W[list(range(12, 24))].mean(axis=1).shift(1)
    sig[v + '_D2'] = W.mean(axis=1).shift(2)
    sig[v + '_m7'] = W.mean(axis=1).shift(2).rolling(7).mean()
    sig[v + '_m21'] = W.mean(axis=1).shift(2).rolling(21).mean()
# midnight wind jump from the VM panel itself: provider mean f(D,00) - f(D-1,23)
wp = wide(h, 'wind_pm'); jump = (wp[0] - wp[23].shift(1) - 300) / 2300
sig['wjump_z'] = jump * 10
lp = wide(h, 'load_pm'); sig['ljump'] = (lp[0] - lp[23].shift(1)); sig['ljump'] = (sig['ljump'] - sig['ljump'].mean()) / sig['ljump'].std() * 10
rows = []
for k, s in sig.items():
    for b, hs in BL.items():
        x = (s / 10) * S[list(hs)].sum(axis=1)
        for nm, lo, hi in [('pre', '2026-11-25', '2027-05-14'), ('run', '2027-05-15', '2027-09-18'), ('new60', '2027-07-21', '2027-09-18')]:
            y = x.loc[lo:hi].dropna(); rows.append((k, b, nm, y.mean(), y.mean() / (y.std() / np.sqrt(len(y)))))
R = pd.DataFrame(rows, columns=['sig', 'blk', 'win', 'eur', 't'])
T = R.pivot_table(index=['sig'], columns=['blk', 'win'], values='t').round(1)
print(T[[(b, w) for b in BL for w in ('pre', 'run', 'new60')]].to_string())
