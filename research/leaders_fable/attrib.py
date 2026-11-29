"""Bilinear attribution: leader day PnL = sum_k theta_k * X_kd, X_kd = sum_h f_k(d,h) * spread_dh.
theta_k = MW held per unit of feature k. Tests WHICH information the leaders' book loads on,
including illegal lag-0 / lag-1 features as an information-horizon probe."""
import sys; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 200); pd.set_option('display.max_rows', 300)
h, P = load()
S = wide(h, 'spread')
days = S.index
BL = {'night': range(0, 6), 'morn': range(6, 10), 'solar': range(10, 16), 'eve': range(16, 21), 'late': range(21, 24)}

def lagw(col, L):
    return wide(h, col).shift(L)

F = {}
for b, hs in BL.items():
    m = pd.DataFrame(0.0, index=days, columns=range(24)); m[list(hs)] = 1.0; F['blk_' + b] = m
for v in ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual']:
    for L in [0, 1, 2]:
        F[f'{v}_L{L}'] = lagw(v, L) / 10.0     # MW per 10 EUR/MWh of component
    F[f'{v}_m14'] = wide(h, v).shift(2).rolling(14, min_periods=7).mean() / 10.0
for v in ['wind', 'solar', 'load']:
    h[f'{v}_dev'] = h[f'{v}_beta'] * (h[f'{v}_pm'] - h[f'{v}_view'])
    F[f'{v}_dev'] = wide(h, f'{v}_dev') / 10.0
F['our_q'] = wide(h, 'q0') / 100.0
X = pd.DataFrame({k: (f * S).sum(axis=1, min_count=1) for k, f in F.items()})

def fit(team, cols, lo, hi, show=True):
    y = P[team]; d = X[cols].join(y.rename('y')).loc[lo:hi].dropna()
    A = d[cols].values; b = d.y.values
    th, *_ = np.linalg.lstsq(A, b, rcond=None)
    res = b - A @ th; n, k = A.shape
    cov = np.linalg.inv(A.T @ A) * (res @ res) / (n - k)
    t = th / np.sqrt(np.diag(cov)); r2 = 1 - (res @ res) / (b @ b)   # uncentred: no intercept by construction
    if show:
        print(f'{team[:10]:10s} {lo}..{hi} n={n} R2u={r2:.3f}  expl={ (A@th).mean():.0f} of {b.mean():.0f}/d')
        print('   ' + '  '.join(f'{c}={a:+.0f}({tt:+.1f})' for c, a, tt in zip(cols, th, t)))
    return r2, dict(zip(cols, th)), dict(zip(cols, t))

blk = ['blk_' + b for b in BL]
W = [('pre', '2026-12-10', '2027-05-14'), ('run', '2027-05-15', '2027-09-18')]
for team in [EQF, MEOW, US]:
    for nm, lo, hi in W:
        print(f'\n===== {team} {nm}')
        fit(team, blk, lo, hi)
        for L in [0, 1, 2]:
            fit(team, blk + [f'{v}_L{L}' for v in ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual']], lo, hi)
        fit(team, blk + [f'{v}_m14' for v in ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual']], lo, hi)
        fit(team, blk + ['wind_dev', 'solar_dev', 'load_dev'], lo, hi)
        fit(team, blk + ['our_q'], lo, hi)
