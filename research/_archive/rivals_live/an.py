import json, glob
import numpy as np, pandas as pd

T = json.load(open('research/rivals_live/data/teams_all.json'))
names = {t['team_id']: t['team_name'] for t in T['teams']}
us = T['our_team']['team_id']
rows = []
for d in T['daily']:
    for tid, v in (d.get('published_pnl_eur') or {}).items():
        rows.append((d['day'], tid, v))
P = pd.DataFrame(rows, columns=['day', 'tid', 'pnl']).pivot(index='day', columns='tid', values='pnl')
P = P.rename(columns=names)
# exclude last (unsettled) day
P = P.iloc[:-1]

# hourly market
H = []
for f in sorted(glob.glob('research/rivals_live/data/range_*.json')):
    for day in json.load(open(f))['days']:
        for r in day['rows']:
            tr = r.get('team_result') or {}
            o = r.get('oracle_result') or {}
            H.append(dict(t=r['delivery_utc'], day=day['day'], da=r['day_ahead_price_eur_mwh'], rp=r['realised_price_eur_mwh'],
                          s=r['spread_eur_mwh'], us_pnl=tr.get('pnl_eur'), us_mwh=tr.get('net_energy_mwh'),
                          comp=o.get('components_eur')))
H = pd.DataFrame(H).drop_duplicates('t')
H['t'] = pd.to_datetime(H['t']); H['h'] = H.t.dt.hour
H = H[H.s.notna()]
D = H.groupby('day').agg(sum_s=('s', 'sum'), abs_s=('s', lambda x: x.abs().sum()), n=('s', 'size'))
# benchmark daily strategies @20MW
D['full_buy'] = 20 * D.sum_s
# hourly-bias benchmark: static hour sign from history (night sell, 06-08 buy)
def hb(g):
    sign = np.where(g.h.between(6, 8), 1, np.where((g.h >= 19) | (g.h <= 5), -1, 0))
    return 20 * (sign * g.s).sum()
D['hour_bias'] = H.groupby('day').apply(hb)
# lag-1 day sign: sign of yesterday's full-day mean
D['lag1'] = 20 * np.sign(D.sum_s.shift(1)) * D.sum_s
D['oracle'] = 20 * D.abs_s
# lag-1 per hour (same hour yesterday)
H = H.sort_values('t')
H['s_lag24'] = H.s.shift(24)
D['lag1_h'] = H.groupby('day').apply(lambda g: 20 * (np.sign(g.s_lag24) * g.s).sum())
D.index = D.index.astype(str)
X = P.join(D, how="inner").fillna(0)
print('days', len(X), X.index[0], X.index[-1])

top = ['Mixstars', 'bahnaci.cz', 'Els Quantre Fantàstics', 'Pastikari', 'aLLMighty aLLMonds', 'gex']
bm = ['full_buy', 'hour_bias', 'lag1', 'lag1_h', 'oracle']
print('\nbenchmarks total k:', (X[bm].sum() / 1e3).round(1).to_dict())

# correlations with benchmarks and with us
print('\ncorr(team, bench) | sum k | sd k | sharpe(d) | hit')
for t in top:
    c = {b: round(X[t].corr(X[b]), 2) for b in bm}
    s = X[t]
    print(t[:18].ljust(18), c, round(s.sum() / 1e3, 1), round(s.std() / 1e3, 2), round(s.mean() / s.std(), 2), round((s > 0).mean(), 2))

# regression of each team's daily pnl on full_buy & oracle
print('\nOLS pnl ~ full_buy + oracle (+lag1)')
for t in top:
    y = X[t].values
    A = np.c_[np.ones(len(X)), X.full_buy, X.oracle, X.lag1]
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    r2 = 1 - ((y - A @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    print(t[:18].ljust(18), np.round(b, 3), 'R2', round(r2, 2))

# phases by month
X['m'] = X.index.str[:7]
print('\nmonthly k')
print((X.groupby('m')[top + ['full_buy', 'oracle']].sum() / 1e3).round(1).to_string())

# capture vs oracle by |sum_s| quartile (big-move days)
X['q'] = pd.qcut(X.abs_s, 4, labels=['q1', 'q2', 'q3', 'q4'])
print('\nPnL/day by abs-spread quartile (k)')
print((X.groupby('q')[top + ['oracle']].mean() / 1e3).round(2).to_string())
# one-sided days
X['os'] = (X.sum_s.abs() / X.abs_s)
X['reg'] = pd.cut(X.os, [0, .3, .6, 1.01], labels=['mixed', 'semi', 'onesided'])
print('\nPnL/day by onesidedness (k)')
print((X.groupby('reg')[top + ['oracle']].mean() / 1e3).round(2).to_string(), X.reg.value_counts().to_dict())
# direction on one-sided days: did team gain when day was sell vs buy
X['dir'] = np.sign(X.sum_s)
print('\nPnL/day by day direction (k)')
print((X.groupby('dir')[top].mean() / 1e3).round(2).to_string(), X.dir.value_counts().to_dict())

# gap us vs mixstars / els: where
for r in ['Mixstars', 'Els Quantre Fantàstics']:
    g = X[r] - X['bahnaci.cz']
    print(f'\n{r} - us: total {g.sum()/1e3:.1f}k; by month', (g.groupby(X.m).sum() / 1e3).round(1).to_dict())
    print(' by reg', (g.groupby(X.reg).sum() / 1e3).round(1).to_dict(), ' by dir', (g.groupby(X.dir).sum() / 1e3).round(1).to_dict())
    print(' corr(gap, full_buy)', round(g.corr(X.full_buy), 2), 'corr(gap, oracle)', round(g.corr(X.oracle), 2))
    print(' last 30d', round(g.iloc[-30:].sum() / 1e3, 1), 'last 14d', round(g.iloc[-14:].sum() / 1e3, 1))

# identical-pnl clusters
dup = P.apply(lambda r: r.round(2).duplicated(keep=False).sum(), axis=1)
print('\ndays with identical pnl across teams (count teams):', dup[dup > 0].tail(10).to_dict())
X.to_pickle('research/rivals_live/data/X.pkl'); H.to_pickle('research/rivals_live/data/H.pkl')
