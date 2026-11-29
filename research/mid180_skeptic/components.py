"""Which spread component carries the 09-14 shape? krejzac spread_components (wind, solar, load, thermal, residual;
residual = spread - c0 - sum c_k e_k, i.e. DA mispricing vs fundamentals = where the crowd shows up). Shape = component
at hour minus its day mean, averaged over 09-14, by period and r3 month."""
import os, json, glob, numpy as np, pandas as pd
REPO = os.path.join(os.path.dirname(__file__), '..', '..')
rows = []
for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
    j = json.load(open(f))
    if not j.get('complete') or len(j.get('hours') or []) != 24: continue
    for h in j['hours']:
        c = h.get('spread_components_eur_mwh') or {}
        rows.append(dict(day=j['day'], h=h['hour_utc'], spread=h['spread_eur_mwh'], **c))
X = pd.DataFrame(rows); C = ['spread', 'wind', 'solar', 'load', 'thermal', 'residual']
for c in C: X[c + '_d'] = X[c] - X.groupby('day')[c].transform('mean')
m = X[(X.h >= 9) & (X.h <= 14)].groupby('day')[[c + '_d' for c in C]].mean()
per = lambda d: 'r1' if d < '2025-07-31' else ('r2a' if d < '2026-04-01' else 'r2b') if d < '2026-11-23' else 'r3 ' + d[:7]
g = m.groupby(m.index.map(per))
out = g.mean().round(1); out['n'] = g.size()
t = (g.mean() / g.std() * np.sqrt(g.size())).round(1)
print('09-14 shape by component, EUR/MWh (t below)'); print(out.to_string()); print(t.to_string())
r3 = m[m.index >= '2026-11-23']; print('\nr3 all:', r3.mean().round(1).to_dict()); print('t:', (r3.mean() / r3.std() * np.sqrt(len(r3))).round(2).to_dict())
print('\nsolar_d and residual_d 09-14 by calendar month, all live days (seasonality check):')
mm = m.groupby(m.index.str[:7])[['spread_d', 'solar_d', 'residual_d']].mean().round(1)
print(mm.T.to_string())
