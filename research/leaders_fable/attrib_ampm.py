"""Information-horizon probe: does a leader's book load on D-1 AM (00-11, released at gate) or D-1 PM (12-23, NOT released
at gate) components? Flat-across-hours and hour-matched variants. Controls: 5 static blocks + our own book."""
import sys; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
h, P = load()
S = wide(h, 'spread'); days = S.index
BL = {'night': range(0, 6), 'morn': range(6, 10), 'solar': range(10, 16), 'eve': range(16, 21), 'late': range(21, 24)}
F = {}
for b, hs in BL.items():
    m = pd.DataFrame(0.0, index=days, columns=range(24)); m[list(hs)] = 1.0; F['blk_' + b] = m
F['our_q'] = wide(h, 'q0') / 100
ones = pd.DataFrame(1.0, index=days, columns=range(24))
V = ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual']
for v in V:
    W = wide(h, v)
    F[v + '_AM1'] = ones.mul(W[list(range(12))].mean(axis=1).shift(1), axis=0) / 10
    F[v + '_PM1'] = ones.mul(W[list(range(12, 24))].mean(axis=1).shift(1), axis=0) / 10
    F[v + '_D2'] = ones.mul(W.mean(axis=1).shift(2), axis=0) / 10
    F[v + '_PM2'] = ones.mul(W[list(range(12, 24))].mean(axis=1).shift(2), axis=0) / 10
X = pd.DataFrame({k: (f * S).sum(axis=1, min_count=1) for k, f in F.items()})
base = ['blk_' + b for b in BL] + ['our_q']

def fit(team, cols, lo, hi):
    y = P[team]; d = X[cols].join(y.rename('y')).loc[lo:hi].dropna()
    A = d[cols].values; b = d.y.values
    th, *_ = np.linalg.lstsq(A, b, rcond=None); res = b - A @ th; n, k = A.shape
    t = th / np.sqrt(np.diag(np.linalg.inv(A.T @ A) * (res @ res) / (n - k)))
    return 1 - (res @ res) / (b @ b), dict(zip(cols, zip(th, t)))

teams = [EQF, MEOW, US] + [c for c in P.columns if c not in (EQF, MEOW, US)]
for nm, lo, hi in [('pre', '2026-12-10', '2027-05-14'), ('run', '2027-05-15', '2027-09-18'), ('all', '2026-12-10', '2027-09-18')]:
    print(f'\n######## {nm}: MW per 10 EUR/MWh of the D-1 half-day mean component (t). cols: AM1 = legal, PM1 = not released at gate')
    for team in teams:
        r0, _ = fit(team, base, lo, hi)
        r1, c = fit(team, base + [v + s for v in V for s in ('_AM1', '_PM1')], lo, hi)
        r2, c2 = fit(team, base + [v + '_D2' for v in V], lo, hi)
        s = ' '.join(f"{v[2:5]} AM{c[v+'_AM1'][0]:+4.0f}({c[v+'_AM1'][1]:+4.1f}) PM{c[v+'_PM1'][0]:+4.0f}({c[v+'_PM1'][1]:+4.1f})|" for v in V)
        print(f'{team[:12]:12s} R2 {r0:.2f}->{r1:.2f} (D2 {r2:.2f}) {s}')
