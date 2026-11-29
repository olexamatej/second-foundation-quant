"""Midday (08-15) attribution of live net/PnL 2027-10-01..2028-04-25 by leg, on the reconstructed unified-MM centre.
Leg removal: dq_i = qhat - ladder(radj - c_i - DA); PnL_i = dq_i * spread (no impact) and *(y - K*qhat) style approx.
Centre components (EUR): mm = rhat - DA (fair value vs clear), shat/shape/jump/rest = 0.6*q_leg, load = extra."""
import numpy as np, pandas as pd, sys
sys.path.insert(0, '.')
h = pd.read_parquet('recon.parquet'); h = h[(h.day >= '2027-10-01') & (h.day <= '2028-04-25')].copy()
u = np.linspace(0, 1, 10); OFF = 8 + 36 * u; WT = (0.2 + u) ** 1.5; WT /= WT.sum(); QT = np.floor(180 * WT * 1000) / 1000
lad = lambda x: (QT[None] * (x[:, None] >= OFF[None])).sum(1) - (QT[None] * (-x[:, None] >= OFF[None])).sum(1)
m = h[h.h.between(8, 15)].dropna(subset=['radj', 'q']).copy()
m['mon'] = m.day.str[:7]
C = {'shat': 0.6 * m.q_shat.fillna(0), 'shape': 0.6 * m.q_shape, 'jump': 0.6 * m.q_jump.fillna(0), 'rest': 0.6 * m.q_rest.fillna(0), 'load': m.extra.fillna(0),
     'rhat_vs_da': m.rhat - m.da}
x = (m.radj - m.da).values
for k, c in C.items():
    m['dq_' + k] = m.qhat - lad(x - c.values); m['c_' + k] = c.values
m['pnl_hat'] = m.qhat * m.y
D = m.groupby('day').agg(mon=('mon', 'first'), q=('q', 'mean'), qhat=('qhat', 'mean'), pnl=('pnl', 'sum'), pnl_hat=('pnl_hat', 'sum'), y=('y', 'mean'), se=('se', 'mean'),
                         **{f'dq_{k}': (f'dq_{k}', 'mean') for k in C}, **{f'c_{k}': (f'c_{k}', 'mean') for k in C})
for k in C: D['p_' + k] = (m['dq_' + k] * m.y).groupby(m.day).sum()
pd.set_option('display.width', 250)
print('daily-mean midday MW: sd and corr with actual q')
print(pd.DataFrame({k: [D['dq_' + k].std().round(1), D['dq_' + k].corr(D.q).round(2), D['c_' + k].std().round(1)] for k in C}, index=['sd dq MW', 'corr(dq,q)', 'sd centre EUR']).to_string())
print('sd q', D.q.std().round(1), 'sd qhat', D.qhat.std().round(1))
# variance share: regress qhat on centre components (daily)
X = D[[f'c_{k}' for k in C]]; b = np.linalg.lstsq(np.c_[X, np.ones(len(X))], D.qhat, rcond=None)[0]
print('OLS qhat ~ centre comps coef MW/EUR', dict(zip(C, b.round(2))))
print('\nmonthly midday k EUR: actual, recon, per-leg removal contribution (no impact)')
T = D.groupby('mon')[['pnl', 'pnl_hat'] + [f'p_{k}' for k in C]].sum().div(1e3).round(0)
T['q_mean'] = D.groupby('mon').q.mean().round(0); T['|q|'] = D.groupby('mon').q.apply(lambda v: v.abs().mean()).round(0)
print(T.to_string())
print('\nmonthly mean midday centre EUR by comp'); print(D.groupby('mon')[[f'c_{k}' for k in C]].mean().round(1).to_string())
print('\nmonthly corr(dq_leg, y) daily'); print(D.groupby('mon').apply(lambda g: pd.Series({k: g['dq_' + k].corr(g.y) for k in C})).round(2).to_string())
D.to_parquet('attrib_daily.parquet')
