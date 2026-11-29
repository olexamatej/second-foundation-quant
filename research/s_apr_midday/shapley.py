"""Exact Shapley split of reconstructed midday net (ladder of centre-DA) into centre components; PnL_i = q_i * spread."""
import itertools, math, numpy as np, pandas as pd
h = pd.read_parquet('recon.parquet'); h = h[(h.day >= '2027-10-01') & (h.day <= '2028-04-25')].copy()
u = np.linspace(0, 1, 10); OFF = 8 + 36 * u; WT = (0.2 + u) ** 1.5; WT /= WT.sum(); QT = np.floor(180 * WT * 1000) / 1000
lad = lambda x: (QT[None] * (x[:, None] >= OFF[None])).sum(1) - (QT[None] * (-x[:, None] >= OFF[None])).sum(1)
m = h[h.h.between(8, 15)].dropna(subset=['radj', 'q']).copy(); m['mon'] = m.day.str[:7]
C = {'shat': 0.6 * m.q_shat.fillna(0), 'shape': 0.6 * m.q_shape, 'jump': 0.6 * m.q_jump.fillna(0), 'rest': 0.6 * m.q_rest.fillna(0) + m.extra.fillna(0),
     'bias': 0.5 * (m.b2 + m.ba), 'raw_vs_da': 0.5 * (m.v2 + m.ar) - m.da}
K = list(C); A = np.c_[[C[k].values for k in K]].T; n = len(K)
resid = (m.radj - m.da).values - A.sum(1); A[:, K.index('rest')] += resid  # keep exact total
phi = np.zeros_like(A)
for i in range(n):
    others = [j for j in range(n) if j != i]
    for r in range(n):
        for S in itertools.combinations(others, r):
            wgt = math.factorial(r) * math.factorial(n - r - 1) / math.factorial(n)
            base = A[:, list(S)].sum(1) if S else np.zeros(len(A))
            phi[:, i] += wgt * (lad(base + A[:, i]) - lad(base))
for i, k in enumerate(K): m['q_' + k] = phi[:, i]; m['p_' + k] = phi[:, i] * m.y; m['c_' + k] = A[:, i]
m['qhat2'] = lad(A.sum(1))
assert np.allclose(phi.sum(1), m.qhat2)
# momentum regressors: trailing-7d midday spread (lag 2), same-day
dm = m.groupby('day').agg(y=('y', 'mean'), se=('se', 'mean'), q=('q', 'mean'), mon=('mon', 'first'), pnl=('pnl', 'sum'), **{f'q_{k}': (f'q_{k}', 'mean') for k in K}, **{f'c_{k}': (f'c_{k}', 'mean') for k in K})
for k in K: dm['p_' + k] = m.groupby('day')['p_' + k].sum()
full = h[h.h.between(8, 15)].groupby('day').y.mean(); full.index = pd.to_datetime(full.index); full = full.asfreq('D')
m7 = full.shift(2).rolling(7, min_periods=4).mean(); m7.index = m7.index.strftime('%Y-%m-%d'); dm['m7'] = m7
pd.set_option('display.width', 250)
print('daily midday MW by leg: sd / corr with actual q / corr with trailing-7d spread (lag2) / corr with same-day spread')
print(pd.DataFrame({k: [dm['q_' + k].std(), dm['q_' + k].corr(dm.q), dm['q_' + k].corr(dm.m7), dm['q_' + k].corr(dm.y)] for k in K} | {'q': [dm.q.std(), 1, dm.q.corr(dm.m7), dm.q.corr(dm.y)]}, index=['sd', 'c_q', 'c_m7', 'c_same']).round(2).to_string())
print('var share of q (cov(q_i,q)/var q):', {k: round(dm['q_' + k].cov(dm.q) / dm.q.var(), 2) for k in K})
T = dm.groupby('mon')[['pnl'] + [f'p_{k}' for k in K]].sum().div(1e3).round(0)
print('\nmonthly midday PnL k EUR, Shapley by leg (no-impact)'); print(T.to_string())
print('\nmonthly mean midday MW by leg'); print(dm.groupby('mon')[['q'] + [f'q_{k}' for k in K]].mean().round(0).to_string())
print('\nApril vs March: corr(q_leg, y) daily'); print(dm.groupby('mon').apply(lambda g: pd.Series({k: g['q_' + k].corr(g.y) for k in K})).round(2).to_string())
dm.to_parquet('shap_daily.parquet'); m.to_parquet('shap_hourly.parquet')
