"""Reverse-engineer team position profiles: y_d = sum_k beta_k * X_dk, X_dk = sum_h f_k(d,h) * spread_dh.
beta_k is then 'MW per unit feature': q_dh ~= sum_k beta_k f_k(d,h). Held-out R2 by 5 contiguous folds."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import load
BLK = {'night': range(0, 6), 'morning': range(6, 10), 'solar': range(10, 16), 'evening': range(16, 21), 'late': range(21, 24)}
LEAD = ['Shift Happens', 'Mixstars', 'Meow', 'Pastikari', 'qs595', 'bahnaci.cz', 'Els Quantre Fantàstics',
        'fritezovane opice', 'Gaians', 'nahé op(i)ce']

def lag_feats(S):
    """Gate-legal day-level lagged features from spreads (lag>=2)."""
    dm = S.mean(1)
    F = pd.DataFrame(index=S.index)
    F['m2'] = dm.shift(2)                         # D-2 day mean spread
    F['m2_7'] = dm.shift(2).rolling(7, min_periods=3).mean()   # trailing week ending D-2
    F['m2_28'] = dm.shift(2).rolling(28, min_periods=7).mean()
    return F

def design(S, H=None, which=('blocks',)):
    """Return dict name -> (days x 24 f matrix) of per-hour position features."""
    days = S.index; ones = np.ones((len(days), 24)); f = {}
    if 'const' in which: f['const'] = ones
    if 'blocks' in which:
        for b, hs in BLK.items():
            m = np.zeros((len(days), 24)); m[:, list(hs)] = 1; f['blk_' + b] = m
    if 'lag' in which:
        L = lag_feats(S).loc[days]
        for c in L: f['lag_' + c] = np.sign(L[c].values)[:, None] * ones   # sign of trailing mean, all-day
        f['lagsamehour2'] = np.sign(S.shift(2).loc[days].values)          # same-hour D-2 sign
    if H is not None:
        for c in [c for c in which if c in H.columns]:
            M = H.pivot(index='day', columns='h', values=c).reindex(days).values
            if c in ('wind_fc', 'solar_fc', 'load_fc'):
                M = (M - np.nanmean(M)) / np.nanstd(M)
            elif c in ('shat', 'nowcast', 'wind_dev', 'solar_dev'):
                f[c + '_daymean'] = np.repeat(np.nanmean(M, 1, keepdims=True), 24, 1) / 10
                M = M / 10  # per 10 EUR/MWh
            f[c] = M
    return f

def Xmat(S, f):
    s = S.values
    return pd.DataFrame({k: np.nansum(v * s, 1) for k, v in f.items()}, index=S.index)

def cv_r2(X, y, k=5):
    n = len(y); idx = np.arange(n); pred = np.full(n, np.nan)
    for fold in np.array_split(idx, k):
        tr = np.setdiff1d(idx, fold)
        b, *_ = np.linalg.lstsq(X[tr], y[tr], rcond=None); pred[fold] = X[fold] @ b
    return 1 - np.sum((y - pred) ** 2) / np.sum((y - y.mean()) ** 2)

def fit(X, y):
    X = X.values if hasattr(X, 'values') else X
    b, *_ = np.linalg.lstsq(X, y, rcond=None); r = y - X @ b
    se = np.sqrt(np.diag(np.linalg.pinv(X.T @ X)) * r.var(ddof=X.shape[1]))
    r2 = 1 - r.var() / y.var()
    return b, b / se, r2
