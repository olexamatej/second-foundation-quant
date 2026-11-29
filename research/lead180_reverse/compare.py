"""Fit each team's day PnL on per-hour position features (GW-scaled forecasts, lvl/shape split, our S_hat, lagged momentum)
separately for r2 (60 MW) and r3 (180 MW). Coefs are MW of position per unit feature. CV R2 by 5 contiguous folds.
Coefs are also reported as % of cap to compare styles across the cap switch."""
import sys, os, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import load
from allhours import get
from fit import cv_r2, fit, LEAD
REPO = os.path.join(os.path.dirname(__file__), '..', '..')
S, T, M = load()
P = T.pivot_table(index='day', columns='team', values='pnl')
A = get().copy()
for k in ('wind_fc', 'solar_fc', 'load_fc'):
    A[k] = A[k] / 1000
    A[k + '_lvl'] = A.groupby('day')[k].transform('mean'); A[k + '_shape'] = A[k] - A[k + '_lvl']
# S_hat: r2 from shat_full (s_final), r3 from gate log
sf = pd.read_parquet(os.path.join(REPO, 'data', 'shat_full.parquet'))
sf['h'] = pd.to_datetime(sf.delivery_utc).dt.hour; sf['day'] = sf.day.astype(str)
sh = {(r.day, r.h): r.s_final for r in sf.itertuples()}
for l in open(os.path.join(REPO, 'runs', 'live', 'shat_final.jsonl')):
    d = json.loads(l)
    if d['day'] >= '2026-11-23':
        for h, v in enumerate(d['s_hat']): sh[(d['day'], h)] = v
A['shat'] = [sh.get((d, h), np.nan) / 10 for d, h in zip(A.day, A.h)]
A['shat_lvl'] = A.groupby('day').shat.transform('mean'); A['shat_shape'] = A.shat - A.shat_lvl
# lag momentum (sign of trailing 7d mean spread ending D-2), all-day
dm = S.mean(axis=1); mom = np.sign(dm.shift(2).rolling(7, min_periods=3).mean())
A['mom7'] = A.day.map(mom)
A['one'] = 1.0
BASE = ['one', 'wind_fc_lvl', 'wind_fc_shape', 'solar_fc_shape', 'load_fc_shape', 'mom7']
def daily(feats, days):
    a = A[A.day.isin(days)]
    X = a.groupby('day').apply(lambda g: pd.Series({f: (g[f] * g.spread).sum() for f in feats}))
    return X.dropna()
if __name__ == '__main__':
    rnd = {'r2': (M.index >= '2025-07-31') & (M.cap == 60), 'r3': (M.cap == 180)}
    res = []
    for r, mask in rnd.items():
        days = M.index[mask]
        for feats, tag in [(BASE, 'fund'), (BASE + ['shat_lvl', 'shat_shape'], 'fund+shat')]:
            X = daily(feats, days); cap = 60 if r == 'r2' else 180
            for t in LEAD:
                y = P.loc[X.index, t].values
                b, tt, r2 = fit(X, y)
                res.append(dict(round=r, spec=tag, team=t, n=len(y), r2_in=round(r2, 2), r2_cv=round(cv_r2(X.values, y), 2),
                                **{f: f'{100*v/cap:+.0f}%({s:+.1f})' for f, v, s in zip(feats, b, tt)}))
    R = pd.DataFrame(res)
    pd.set_option('display.width', 300); pd.set_option('display.max_columns', 30)
    for tag in ('fund', 'fund+shat'):
        print(f'== {tag}: coef as % of cap per GW (shape/lvl) or per 10 EUR/MWh (shat) or per sign (one/mom7); (t)')
        print(R[R.spec == tag].drop(columns='spec').set_index(['team', 'round']).sort_index().to_string())
    R.to_csv(os.path.join(os.path.dirname(__file__), 'out_compare.csv'), index=False)
