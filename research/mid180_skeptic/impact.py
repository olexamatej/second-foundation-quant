"""(4) Impact / capacity. Month-level: 09-14 residual-component shape (krejzac, DA mispricing) vs the field's
effective midday tilt (regime.py, team PnL identity). Slope = EUR/MWh per MW of field midday tilt; capacity = MW of
extra short tilt that closes the residual edge. Also monthly persistence of the 09-14 shape and its components."""
import os, json, glob, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.join(HERE, '..', '..')
E = pd.read_csv(os.path.join(HERE, 'out_regime_expo.csv'))
F = E[E.team == 'FIELD-ex-us'].set_index('period')
rows = []
for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
    j = json.load(open(f))
    if not j.get('complete') or len(j.get('hours') or []) != 24: continue
    for h in j['hours']:
        c = h.get('spread_components_eur_mwh') or {}; rows.append(dict(day=j['day'], h=h['hour_utc'], spread=h['spread_eur_mwh'], **c))
X = pd.DataFrame(rows)
for c in ('spread', 'solar', 'residual'): X[c + '_d'] = X[c] - X.groupby('day')[c].transform('mean')
m = X[(X.h >= 9) & (X.h <= 14)].groupby('day')[['spread_d', 'solar_d', 'residual_d']].mean()
PER = [('r2 H1', '2025-07-31', '2026-03-31'), ('r2 H2', '2026-04-01', '2026-11-23'), ('r3 Nov-Dec', '2026-11-23', '2027-01-01'),
       ('r3 Jan', '2027-01-01', '2027-02-01'), ('r3 Feb', '2027-02-01', '2027-03-01'), ('r3 Mar', '2027-03-01', '2027-04-01'), ('r3 Apr', '2027-04-01', '2027-05-01')]
T = pd.DataFrame([dict(period=p, field_tilt=F.loc[p, 'tilt_mw'], field_mid=F.loc[p, 'mid_mw'],
                       **m[(m.index >= a) & (m.index < b)].mean().round(2).to_dict()) for p, a, b in PER]).set_index('period')
print(T.to_string())
r3 = T.loc[[p for p in T.index if p.startswith('r3')]]
for nm, D in (('r3 months', r3), ('all 6 periods', T)):
    b = np.polyfit(D.field_tilt, D.residual_d, 1)
    print(f'{nm}: residual_d = {b[1]:+.2f} {b[0]:+.4f} * field_tilt  -> tilt for residual 0: {-b[1]/b[0]:+.0f} MW; '
          f'corr {np.corrcoef(D.field_tilt, D.residual_d)[0,1]:+.2f}')
print('structural: game K 0.0195 EUR/MWh per MW of net -> a -12 EUR residual = ~615 MW of excess field midday buying; '
      'our max extra short (180 MW cap less live book) closes at most ~3.5 EUR of it.')
mo = m.groupby(m.index.str[:7]).mean()
print('\nmonthly persistence 2025-01..2027-04 (lag-1 month autocorr; sign repeat rate):')
for c in mo.columns:
    s = mo[c]; print(f'  {c:11s} ac1 {s.autocorr(1):+.2f}  same sign next month {(np.sign(s) == np.sign(s.shift(1)))[1:].mean():.2f}  '
                     f'months<0 {(s < 0).mean():.2f}  sd of month means {s.std():.1f}')
