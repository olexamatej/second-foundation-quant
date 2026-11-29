"""Our hourly live PnL by the dashboard's dominant spread driver (wind/solar/load/...), per window."""
import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
hr = []
for f in sorted((ROOT/'data/krejzac/days').glob('*.json')):
    d = json.loads(f.read_text())
    for h in d['hours']:
        c = h.get('spread_components_eur_mwh') or {}
        hr.append(dict(day=d['day'], hour=h['hour_utc'], drv=h.get('dominant_driver'), spread=h['spread_eur_mwh'], our=h.get('our_pnl_eur'),
                       solar=c.get('solar'), wind=c.get('wind'), load=c.get('load'), resid=c.get('residual'), net=h.get('our_net_mwh')))
X = pd.DataFrame(hr); X['day'] = pd.to_datetime(X.day); X = X.dropna(subset=['our'])
def win(d):
    return np.select([d>='2026-05-10', d>='2026-03-05', (d>='2025-08-08')&(d<='2025-09-02')], ['NOW','GOOD','AUG'], 'rest')
X['w'] = win(X.day)
nd = X.groupby('w').day.nunique()
print('our pnl kEUR/day by driver:'); print((X.groupby(['w','drv']).our.sum().unstack()/nd.values[:,None]/1e3).round(2).to_string())
print('\nshare of hours by driver:'); print(pd.crosstab(X.w, X.drv, normalize='index').round(2).to_string())
# sign agreement of our net position with the solar component vs with the spread
for comp in ['solar','wind','load','resid']:
    m = X[comp].abs() > 5
    print(comp, 'hours |comp|>5:', {w: f"n={g.shape[0]} right-side-vs-comp {(np.sign(g.net)==np.sign(g[comp])).mean():.2f} pnl/h {g.our.mean():.0f}" for w,g in X[m].groupby('w')})
