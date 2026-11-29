"""History check of the residual-shape predictor (res14) where there is no crowd (2023-24 archive), at 20 MW (r1)
and 60 MW (r2), plus r3. Residual reconstructed exactly as the dashboard does (closure checked on live days):
  fund = -0.0191*(wind_real - wind_da) - 0.0195*(solar_real - solar_da) + 0.0211*(load_real - load_da) - 0.01*(th_av - th_ann)
  da views = fixed provider blends: wind .664/.212/.054/.07, solar .366/.069/.377/.188, load equal weights.
  resid = spread - fund.
Book here has no S_hat (none in 2023-24): base = 2*sh14 tilt only (hours 06-23), cap 180 everywhere, K 0.0195.
Candidates: +c*res14 (add), swap (2*res14 instead of 2*sh14), -c*fund14 (= removing the fundamental part of sh14)."""
import glob, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import REPO, get

W = {'wind': [.664, .212, .054, .07], 'solar': [.366, .069, .377, .188], 'load': [.25] * 4}
rows = []
for f in sorted(glob.glob(os.path.join(REPO, 'data/history/*/prices_hourly/*.parquet'))):
    d = pd.read_parquet(f)
    da = {k: sum(w * d[f'{k}_forecaster_{i + 1}'] for i, w in enumerate(W[k])) for k in W}
    fund = (-0.0191 * (d.wind_mw - da['wind']) - 0.0195 * (d.solar_mw - da['solar']) + 0.0211 * (d.demand_mw - da['load'])
            - 0.01 * (d.thermal_available_mw - d.thermal_announced_mw))
    rows.append(pd.DataFrame({'day': d.delivery_day.astype(str), 'h': pd.to_datetime(d.delivery_utc).dt.hour, 'y': d.spread_eur_mwh,
                              'fund': fund, 'src': 'hist'}))
Hs = pd.concat(rows)
# r1 (krejzac components, 2025-01-01..07-30) and r2/r3 panel
kr = []
for f in sorted(glob.glob(os.path.join(REPO, 'data/krejzac/days/*.json'))):
    j = json.load(open(f))
    if j['day'] >= '2025-07-31' or not j.get('complete') or len(j.get('hours') or []) != 24: continue
    for h in j['hours']:
        c = h.get('spread_components_eur_mwh') or {}
        if h.get('spread_eur_mwh') is None or c.get('residual') is None: continue
        kr.append(dict(day=j['day'], h=h['hour_utc'], y=h['spread_eur_mwh'], fund=h['spread_eur_mwh'] - c['residual'], src='r1'))
P = get()
P = P[P.day <= '2027-04-13']
pp = P.assign(fund=P.y - P.c_residual, src=P.rnd)[['day', 'h', 'y', 'fund', 'src']]
A = pd.concat([Hs, pd.DataFrame(kr), pp]).drop_duplicates(['day', 'h'], keep='last').dropna()
# closure check of my formula on live days
chk = P.dropna(subset=['th_av'])
mine = (-0.0191 * (chk.wind_real - chk.wind_da) - 0.0195 * (chk.solar_real - chk.solar_da) + 0.0211 * (chk.load_real - chk.load_da)
        - 0.01 * (chk.th_av - chk.th_ann))
print('closure on live days: corr', round(np.corrcoef(mine, chk.y - chk.c_residual)[0, 1], 4), ' mean abs diff', round((mine - (chk.y - chk.c_residual)).abs().mean(), 3))
days = sorted(A.day.unique())
Y = A.pivot(index='day', columns='h', values='y').reindex(days)
F = A.pivot(index='day', columns='h', values='fund').reindex(days)
src = A.groupby('day').src.first().reindex(days)
dv = lambda X: X.sub(X.mean(1), axis=0)
trail = lambda X, n: X.shift(2).rolling(n, min_periods=max(5, n // 2)).mean().fillna(0).values
YD, FD = dv(Y), dv(F); RD = YD - FD
sh14, res14, fund14 = trail(YD, 14), trail(RD, 14), trail(FD, 14)
H = np.arange(24)[None, :]
K = 0.0195


def pnl(tilt):
    q = np.where(H >= 6, np.clip(tilt, -180, 180), 0)
    return np.nansum(q * Y.values - K * q * q, 1)


base = pnl(2 * sh14)
period = np.where(src.values == 'hist', np.where(np.array(days) < '2024-01-01', '2023', '2024'), src.values)


def rep(name, x):
    out = []
    for p in ('2023', '2024', 'r1', 'r2', 'r3'):
        v = x[period == p]; out.append(f'{p} {v.mean():+6.0f}({v.mean() / v.std() * np.sqrt(len(v)):+4.1f})')
    h = x[np.isin(period, ['2023', '2024'])]
    th = h.mean() / h.std() * np.sqrt(len(h))
    print(f'{name:22s} ' + '  '.join(out) + f'  | t_hist(23-24) {th:+.1f}')


print('\nOOS corr(pred, y_dv), hours 06-23, by period:')
for nm, X in (('sh14', sh14), ('res14', res14), ('fund14', fund14)):
    print(f'{nm:8s} ' + '  '.join(f'{p} {pd.Series(X[period == p][:, 6:].ravel()).corr(pd.Series(YD.values[period == p][:, 6:].ravel())):+.3f}'
                                  for p in ('2023', '2024', 'r1', 'r2', 'r3')))
print('\nmean residual shape 09-14 by period (EUR/MWh):', {p: round(np.nanmean(RD.values[period == p][:, 9:15]), 2) for p in ('2023', '2024', 'r1', 'r2', 'r3')})
print('\nIncrement over base 2*sh14 (hours 06-23, cap 180, K 0.0195), EUR/day (t):')
for c in (1, 2, 4):
    rep(f'+res14 c={c}', pnl(2 * sh14 + c * res14) - base)
rep('swap 2*sh14->2*res14', pnl(2 * res14) - base)
rep('swap 2*sh14->3*res14', pnl(3 * res14) - base)
rep('-fund14 c=2', pnl(2 * sh14 - 2 * fund14) - base)
rep('base itself (2*sh14)', base)
