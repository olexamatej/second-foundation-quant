"""Descriptive: is the r3 midday overpricing persistent, and how is it evolving through spring 2027?
rel_h = spread_h - day mean spread. t is over days (one obs per day per hour/block)."""
import os, numpy as np, pandas as pd
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
X = pd.read_parquet(os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'mid180_persist', 'hourly.parquet'))
X = X[X.groupby('day').h.transform('count') == 24].copy()
X['rel'] = X.spread - X.groupby('day').spread.transform('mean')
X['mon'] = X.day.str[:7]; X['m'] = X.day.str[5:7]; X['yr'] = X.day.str[:4]
X['sol_shape'] = (X.solar_fc - X.groupby('day').solar_fc.transform('mean')) / 1000
for c in ('wind', 'solar', 'load', 'thermal', 'residual'):
    X[f'r_{c}'] = X[f'c_{c}'] - X.groupby('day')[f'c_{c}'].transform('mean')
BL = {'n00-05': range(0, 6), 'm06-07': (6, 7), 'p08': (8,), 'mid09-14': range(9, 15), 'core10-13': range(10, 14),
      'a15-17': range(15, 18), 'e18-21': range(18, 22), 'l22-23': (22, 23)}


def tstat(v):
    v = pd.Series(v).dropna()
    return v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 else np.nan


def blocks(df, col='rel'):
    out = {}
    for b, hs in BL.items():
        out[b] = df[df.h.isin(hs)].groupby('day')[col].mean()
    return pd.DataFrame(out)


def fmt(v):
    return f'{v.mean():+6.1f}({tstat(v):+4.1f})'


def table(df, by, col='rel', label=''):
    print(f'\n== {label}: block mean of {col} EUR/MWh (t over days), by {by}')
    B = blocks(df, col); g = df.groupby('day')[by].first()
    print(f'{by:10s} {"n":>3s} ' + ' '.join(f'{b:>13s}' for b in BL))
    for k, sub in B.groupby(g):
        print(f'{str(k):10s} {len(sub):3d} ' + ' '.join(f'{fmt(sub[b]):>13s}' for b in BL))


r3 = X[X.per == 'r3'].copy()
# 1) r3 hour x month
print('== r3 hour x month: rel = spread_h - daymean, mean (t)')
H = r3.pivot_table(index='h', columns='mon', values='rel', aggfunc='mean')
T = r3.pivot_table(index='h', columns='mon', values='rel', aggfunc=tstat)
N = r3.groupby('mon').day.nunique()
print('days per month:', dict(N))
print(pd.DataFrame({m: [f'{a:+6.1f}({b:+4.1f})' for a, b in zip(H[m], T[m])] for m in H.columns}, index=H.index).to_string())
print('\n== r3 hour x month: raw spread_h, mean (t)')
H = r3.pivot_table(index='h', columns='mon', values='spread', aggfunc='mean')
T = r3.pivot_table(index='h', columns='mon', values='spread', aggfunc=tstat)
print(pd.DataFrame({m: [f'{a:+6.1f}({b:+4.1f})' for a, b in zip(H[m], T[m])] for m in H.columns}, index=H.index).to_string())

# 2) halves of each r3 month
r3['half'] = r3.mon + np.where(r3.day.str[8:10].astype(int) <= 15, 'a', 'b')
table(r3, 'half', label='r3 half-months')
table(r3, 'half', col='spread', label='r3 half-months RAW')

# 3) same calendar months in other years / rounds
X['ym'] = X.yr + '-' + X.m + '-' + X.per
for m in ('11', '12', '01', '02', '03', '04'):
    table(X[X.m == m], 'ym', label=f'calendar month {m} across years')

# 4) solar normalised: per-day regression slope of rel_h on solar shape (EUR/MWh per GW), hours 6-18
def slope(df):
    d = df[(df.h >= 6) & (df.h <= 18)].dropna(subset=['sol_shape', 'rel'])
    if len(d) < 8: return np.nan
    x = d.sol_shape.values; y = d.rel.values
    if np.nanstd(x) < 0.05: return np.nan
    return np.polyfit(x, y, 1)[0]
S = X.groupby('day').apply(slope)
g = X.groupby('day')[['ym', 'per', 'mon']].first()
print('\n== slope of rel on solar shape (EUR/MWh per GW, hrs 6-18), per day; mean (t) by calendar month x period')
gg = pd.DataFrame({'s': S, 'm': g.ym.str[5:7], 'p': g.ym.str[:4] + g.per})
print(gg.pivot_table(index='m', columns='p', values='s', aggfunc=lambda v: f'{v.mean():+5.2f}({tstat(v):+4.1f},{len(v)})').to_string())
print('\nr3 by month:', ' '.join(f'{k}:{fmt(v)}' for k, v in S[g.per == 'r3'].groupby(g.mon[g.per == 'r3'])))

# 5) decomposition of midday rel into ex-post driver components (r1/r2/r3; krejzac components)
print('\n== mid09-14 rel decomposed: fundamental drivers vs residual (EUR/MWh, t)')
for p in ('r1', 'r2', 'r3'):
    for mon, sub in X[X.per == p].groupby('mon') if p == 'r3' else [(p, X[X.per == p])]:
        m = sub[sub.h.isin(BL['mid09-14'])].groupby('day')
        print(f'{mon:8s} rel {fmt(m.rel.mean())} ' + ' '.join(f'{c}:{fmt(m[f"r_{c}"].mean())}' for c in ('wind', 'solar', 'load', 'thermal', 'residual')))
