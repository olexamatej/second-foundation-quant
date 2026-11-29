"""Edge of each gate-known hourly forecast feature the leaders load on, by period.
X_d = sum_h f_dh * spread_dh  (EUR/day per 1 MW per unit of f). f in GW; 'lvl' = day mean, 'shape' = intraday deviation."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from allhours import get
A = get().copy()
A['rl'] = A.load_fc - A.wind_fc - A.solar_fc
for k in ('wind_fc', 'solar_fc', 'load_fc', 'rl'):
    A[k] = A[k] / 1000
    A[k + '_lvl'] = A.groupby('day')[k].transform('mean')
    A[k + '_shape'] = A[k] - A[k + '_lvl']
A['one'] = 1.0
def per(day):
    if day < '2024-01-01': return '2023'
    if day < '2025-01-01': return '2024'
    if day < '2025-07-31': return '2025H1(r1)'
    if day < '2026-01-01': return '2025H2(r2)'
    if day < '2026-11-23': return '2026(r2)'
    return 'r3'
A['per'] = A.day.map(per)
feats = ['one', 'wind_fc_lvl', 'wind_fc_shape', 'solar_fc_lvl', 'solar_fc_shape', 'load_fc_lvl', 'load_fc_shape', 'rl_lvl', 'rl_shape']
D = A.groupby(['per', 'day']).apply(lambda g: pd.Series({f: (g[f] * g.spread).sum() for f in feats})).reset_index()
def mt(x): return f'{x.mean():7.1f} ({x.mean()/x.std()*np.sqrt(len(x)):5.1f})'
out = D.groupby('per')[feats].agg(mt).T
print('EUR/day per 1 MW per GW (t)'); print(out.to_string())
D.to_parquet(os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'lead180_reverse', 'feature_daily.parquet'))
