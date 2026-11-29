"""Where does the midday r3 effect come from, and what is it tied to?
- residual (crowd/non-fundamental) component of rel by hour x r3 month
- solar-error component at midday by calendar month in r1/r2/r3 (is spring solar error seasonal?)
- r3 conditioning: sunny vs cloudy (gate solar forecast tercile within month), weekday vs weekend, wind level."""
import os, numpy as np, pandas as pd
pd.set_option('display.width', 250)
X = pd.read_parquet(os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'mid180_persist', 'hourly.parquet'))
X = X[X.groupby('day').h.transform('count') == 24].copy()
X['rel'] = X.spread - X.groupby('day').spread.transform('mean')
for c in ('wind', 'solar', 'load', 'thermal', 'residual'):
    X[f'r_{c}'] = X[f'c_{c}'] - X.groupby('day')[f'c_{c}'].transform('mean')
X['mon'] = X.day.str[:7]; X['m'] = X.day.str[5:7]


def t(v):
    v = pd.Series(v).dropna(); return v.mean() / v.std() * np.sqrt(len(v)) if len(v) > 2 else np.nan


def f(v): return f'{np.mean(v):+6.1f}({t(v):+4.1f})'


r3 = X[X.per == 'r3']
print('== residual component of rel (crowd/non-fundamental) by hour x r3 month, EUR/MWh (t)')
H = r3.pivot_table(index='h', columns='mon', values='r_residual', aggfunc='mean')
T = r3.pivot_table(index='h', columns='mon', values='r_residual', aggfunc=t)
print(pd.DataFrame({m: [f'{a:+6.1f}({b:+4.1f})' for a, b in zip(H[m], T[m])] for m in H.columns}, index=H.index).to_string())
print('\n== solar-error component of rel by hour x r3 month')
H = r3.pivot_table(index='h', columns='mon', values='r_solar', aggfunc='mean')
T = r3.pivot_table(index='h', columns='mon', values='r_solar', aggfunc=t)
print(pd.DataFrame({m: [f'{a:+6.1f}({b:+4.1f})' for a, b in zip(H[m], T[m])] for m in H.columns}, index=H.index).loc[6:18].to_string())

mid = X[X.h.between(9, 14)].groupby('day').agg(rel=('rel', 'mean'), res=('r_residual', 'mean'), sol=('r_solar', 'mean'),
                                                  wind=('r_wind', 'mean'), solfc=('solar_fc', 'mean'), per=('per', 'first'),
                                                  m=('m', 'first'), mon=('mon', 'first'))
day = X.groupby('day').agg(windfc=('wind_fc', 'mean'), dmean=('spread', 'mean'))
mid = mid.join(day)
mid['wd'] = pd.to_datetime(mid.index).weekday
print('\n== midday 09-14 components by calendar month and round (r1 2025, r2 2025-26, r3): rel | residual | solar-error')
for p in ('r1', 'r2', 'r3'):
    s = mid[mid.per == p]
    print(p, ' '.join(f'{k}:{f(g.rel)}|{f(g.res)}|{f(g.sol)}' for k, g in s.groupby('mon')))

print('\n== r3 midday by phase')
r3m = mid[mid.per == 'r3'].copy()
r3m['phase'] = np.where(r3m.index < '2027-02-01', 'A 11-23..01-31', 'B 02-01..latest')
for k, g in r3m.groupby('phase'):
    print(f'{k:16s} n{len(g):3d} rel {f(g.rel)} residual {f(g.res)} solar-err {f(g.sol)} wind-err {f(g.wind)}')

print('\n== r3 sunny vs cloudy: tercile of gate midday solar forecast within month (gate-legal)')
r3m['sun'] = r3m.groupby('mon').solfc.transform(lambda s: pd.qcut(s.rank(method='first'), 3, labels=['cloudy', 'mid', 'sunny']))
for ph, gp in r3m.groupby('phase'):
    for k, g in gp.groupby('sun', observed=True):
        print(f'{ph:16s} {k:7s} n{len(g):3d} solfc {g.solfc.mean()/1e3:5.1f}GW rel {f(g.rel)} residual {f(g.res)} solar-err {f(g.sol)}')
print('corr(midday rel, gate solar fc level) r3:', round(r3m[['rel', 'solfc']].corr().iloc[0, 1], 3),
      ' within-month demeaned:', round(np.corrcoef(r3m.rel - r3m.groupby('mon').rel.transform('mean'),
                                                  r3m.solfc - r3m.groupby('mon').solfc.transform('mean'))[0, 1], 3))

print('\n== r3 weekday vs weekend')
for ph, gp in r3m.groupby('phase'):
    for k, g in gp.groupby(gp.wd >= 5):
        print(f'{ph:16s} {"weekend" if k else "weekday":7s} n{len(g):3d} rel {f(g.rel)} residual {f(g.res)}')
print('\n== r3 by gate wind forecast tercile (day level)')
r3m['wt'] = pd.qcut(r3m.windfc.rank(method='first'), 3, labels=['calm', 'mid', 'windy'])
for k, g in r3m.groupby('wt', observed=True):
    print(f'{k:6s} n{len(g):3d} wind {g.windfc.mean()/1e3:5.1f}GW rel {f(g.rel)} residual {f(g.res)}')
print('\n== r3 by sign of lag-2 day mean spread (gate-legal field-mood proxy)')
r3m['lag2'] = np.sign(r3m.dmean.shift(2))
for k, g in r3m.groupby('lag2'):
    print(f'lag2 sign {k:+.0f} n{len(g):3d} rel {f(g.rel)} residual {f(g.res)}')
print('\n== r3 by sign of same-day mean spread (ex post: field long days vs short days)')
for k, g in r3m.groupby(np.sign(r3m.dmean)):
    print(f'day sign {k:+.0f} n{len(g):3d} rel {f(g.rel)} residual {f(g.res)}')

print('\n== midday 09-14 residual vs solar-error by calendar month, history 2023-24 pooled (components rebuilt in build.py)')
h = mid[mid.per == 'hist']
print(' '.join(f'{k}:{f(g.rel)}|{f(g.res)}|{f(g.sol)}' for k, g in h.groupby('m')))
