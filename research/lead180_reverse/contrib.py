"""Attribute each team's r3 (and r2) PnL to fitted position components: contrib_k = beta_k * X_dk, by month."""
import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from compare import daily, BASE, P, M, LEAD
from fit import fit
feats = BASE + ['shat_lvl', 'shat_shape']
out = []
for r, mask in {'r2': (M.index >= '2025-07-31') & (M.index < '2026-02-18') & (M.cap == 60), 'r3': M.cap == 180}.items():
    X = daily(feats, M.index[mask])
    for t in LEAD:
        y = P.loc[X.index, t]; b, tt, r2 = fit(X, y.values)
        C = X * b; C['resid'] = y - C.sum(axis=1); C['total'] = y
        C['month'] = C.index.str[:7]
        g = C.groupby('month').sum() / 1000
        g.loc['ALL'] = C.drop(columns='month').sum() / 1000
        g['team'] = t; g['round'] = r; out.append(g.reset_index())
O = pd.concat(out)
pd.set_option('display.width', 250)
print('kEUR contributions (in-sample fit)')
print(O[O.month == 'ALL'].set_index(['team', 'round']).drop(columns='month').round(0).sort_index().to_string())
print(O[(O['round'] == 'r3')].set_index(['team', 'month'])[['one', 'mom7', 'shat_lvl', 'solar_fc_shape', 'wind_fc_lvl', 'resid', 'total']].round(0).to_string())
O.to_csv(os.path.join(os.path.dirname(__file__), 'out_contrib.csv'), index=False)
