"""Shared: hourly pivots, the current live book q0 (b0.025 + nonight + nobuy10-13 + shape14x2 + jump20) and the
increment PnL proxy  inc_d = sum_h (q1-q0)*s - K*(q1^2-q0^2),  q1 = clip(q0+dq, ±cap)."""
import os, numpy as np, pandas as pd
D = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'mid180_skeptic')
H = pd.read_parquet(os.path.join(D, 'hourly.parquet'))
S = H.pivot(index='day', columns='h', values='spread')
days = list(S.index)
DV = S.sub(S.mean(1), axis=0)
SH = H.pivot(index='day', columns='h', values='s_hat').reindex(days)
SOL = H.pivot(index='day', columns='h', values='solar_fc').reindex(days)
WND = H.pivot(index='day', columns='h', values='wind_fc').reindex(days)
PER = pd.Series([H.set_index('day').period.loc[d].iloc[0] for d in days], index=days)
CAP = PER.map({'r1': 20.0, 'r2': 60.0}).fillna(180.0).values[:, None]
HRS = np.arange(24)[None, :]
def trail(X, L, lag=2, minp=None):
    """Mean over the L rows ending `lag` rows before (row = delivery day; lag 2 = ends D-2, gate-legal)."""
    return X.shift(lag).rolling(L, min_periods=minp or max(5, L // 2)).mean()
SH14 = trail(DV, 14).fillna(0).values
# wind jump z, live constants (bot/strategy.py JUMP_MU/SD)
J = pd.Series(WND[0].values - WND[23].shift(1).values, index=days)
JZ = ((J - 300.0) / 2300.0).fillna(0).values[:, None]
JW = np.where(HRS < 12, 1.0, np.where(HRS < 18, 0.5, 0.0))
def live_book(shape_mult=2.0, jump=20.0, buy_off=True, night_off=True, beta=0.025):
    q = beta * np.nan_to_num(SH.values) / 0.039 + shape_mult * SH14 + jump * JZ * JW
    if buy_off: q = np.where((HRS >= 10) & (HRS <= 13) & (q > 0), 0.0, q)
    if night_off: q = np.where(HRS < 6, 0.0, q)
    return np.clip(q, -CAP, CAP)
Q0 = live_book()
def inc(dq, K=0.0195, q0=None):
    q0 = Q0 if q0 is None else q0
    q1 = np.clip(q0 + dq, -CAP, CAP); s = S.values
    return pd.Series(np.nansum((q1 - q0) * s - K * (q1 ** 2 - q0 ** 2), 1), index=days)
def tstat(x):
    x = pd.Series(x).dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan
