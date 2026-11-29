import sys, os, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import load
from features import hourly
from fit import design, Xmat, cv_r2, fit, LEAD
S, T, M = load(); H = hourly()
P = T.pivot_table(index='day', columns='team', values='pnl')
days = sorted(set(M[M.cap == 180].index) & set(H.dropna(subset=['spread']).day) & set(H.dropna(subset=['shat']).day))
S3 = S.loc[days]
# our true hourly q -> sanity: our pnl ~= sum q*s
specs = {
  'const': ('const',),
  'blocks': ('blocks',),
  'shat': ('shat',),
  'shat_dm': ('shat',),  # day-mean + intraday shat
  'fc': ('nowcast', 'wind_fc', 'solar_fc', 'load_fc'),
  'blocks+fc': ('blocks', 'nowcast', 'wind_fc', 'solar_fc', 'load_fc'),
  'lag': ('lag', 'const'),
  'all': ('blocks', 'shat', 'nowcast', 'wind_fc', 'solar_fc', 'load_fc', 'lag'),
}
rows = []
for t in LEAD + ['our_true']:
    y = P.loc[days, t].values if t != 'our_true' else None
    for name, w in specs.items():
        f = design(S3, H, w)
        if name == 'shat': f = {'shat': f['shat']}
        X = Xmat(S3, f)
        if t == 'our_true':
            continue
        b, tt, r2 = fit(X, y)
        rows.append(dict(team=t, spec=name, r2_in=r2, r2_cv=cv_r2(X.values, y), k=X.shape[1],
                         coefs=' '.join(f'{k}={v:.0f}({s:.1f})' for k, v, s in zip(X.columns, b, tt))))
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 200)
print(R.pivot(index='team', columns='spec', values='r2_cv').round(2))
print(R.pivot(index='team', columns='spec', values='r2_in').round(2))
for t in LEAD:
    for sp in ('blocks', 'fc', 'all', 'shat_dm'):
        print(t, sp, R[(R.team == t) & (R.spec == sp)].coefs.values[0])
R.to_csv(os.path.join(os.path.dirname(__file__), 'out_fit_r3.csv'), index=False)
