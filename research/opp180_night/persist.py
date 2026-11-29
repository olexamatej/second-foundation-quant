"""Q1: did the April crowd-tax shape (residual < 0 at 01-05 UTC, > 0 at 14-15 and 17-19) persist into May-Jun 2027?
rel = spread - day mean; res = ex-post residual component (spread minus wind/solar/load/thermal forecast-error parts)
minus its day mean. Also raw spread level and raw residual level at night (night book trades levels, not shape).
t over days. Output: out_persist.txt."""
import os
import numpy as np, pandas as pd

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
X = pd.read_parquet(os.path.join(R, 'data', 'opp180_night', 'hourly.parquet'))
X['rel'] = X.spread - X.groupby('day').spread.transform('mean')
X['res'] = X.c_residual - X.groupby('day').c_residual.transform('mean')
X['m'] = X.day.str[:7]


def tt(v):
    v = v.dropna(); return v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 else np.nan


def table(col, sub, keys, lab):
    print(f'\n--- {lab}: hour x period mean (t)')
    print('h  ' + ' '.join(f'{k:>13s}' for k in keys))
    for h in range(24):
        s = sub[sub.h == h]
        print(f'{h:02d} ' + ' '.join(f'{s[s.k == k][col].mean():+6.1f}({tt(s[s.k == k][col]):+4.1f})' for k in keys))


r3 = X[X.per == 'r3'].copy()
r3['k'] = r3.m
months = sorted(r3.k.unique())
for col, lab in (('res', 'residual shape (crowd)'), ('rel', 'spread shape rel'), ('c_residual', 'residual LEVEL'),
                 ('spread', 'spread LEVEL')):
    table(col, r3, months, f'r3 {lab}')

# half-months for the night block and the April "positive" hours
r3['hm'] = r3.m + np.where(r3.day.str[8:10].astype(int) <= 15, 'a', 'b')
print('\n--- r3 half-months: block means of per-day averages (t)')
blocks = {'01-05': range(1, 6), '00-05': range(6), '14-15': (14, 15), '17-19': (17, 18, 19), '22-23': (22, 23)}
for col in ('res', 'rel', 'c_residual', 'spread'):
    print(col)
    for b, hs in blocks.items():
        d = r3[r3.h.isin(hs)].groupby(['hm', 'day'])[col].mean().reset_index()
        print(f'  {b}: ' + ' '.join(f'{k}:{g[col].mean():+5.1f}({tt(g[col]):+3.1f})' for k, g in d.groupby('hm')))

# same calendar months in other years (no 180 MW crowd) for the night block residual
print('\n--- residual shape at 01-05 and 17-19 by calendar month, all years (per-day block mean, t)')
for b in ('01-05', '14-15', '17-19'):
    d = X[X.h.isin(blocks[b])].groupby(['m', 'day']).res.mean().reset_index()
    g = d.groupby('m').res.agg(['mean', lambda v: tt(v)])
    for mo in ('04', '05', '06'):
        print(f'  {b} month {mo}: ' + ' '.join(f'{i}:{r["mean"]:+5.1f}({r["<lambda_0>"]:+3.1f})' for i, r in g.iterrows()
                                              if i.endswith('-' + mo)))
# our actual night net in r3 by month
print('\n--- our mean net 00-05 and 14-19 (MW) by r3 month')
for k, g in r3.groupby('k'):
    print(f'  {k}: night {g[g.h < 6].our_net.mean():+6.1f}  |night| {g[g.h < 6].our_net.abs().mean():5.1f}'
          f'  14-19 {g[g.h.between(14, 19)].our_net.mean():+6.1f}')
