"""Mechanism of the 180 MW midday negative shape.
(d)+(c) Decompose the hourly shape (value_h - day mean) of the spread into the dashboard driver components
        (wind, solar, load, thermal, residual). Residual = what the fundamentals do not explain = price pressure
        from the field's orders (plus model error). Solar forecast error by hour (DA view - realised, provider mean).
(a)     Field hourly long mass: field day PnL (all other teams) = sum_h Q_field_h * s_dh exactly (PnL is linear,
        lead180_reverse). Regress on block sums of spreads -> MW the whole field holds per block, per round/month.
Prints to stdout (-> out_mech.txt)."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
from load import get

P = get()
P = P[P.day < '2027-04-14'].copy()
P['mon'] = P.day.str[:7]
COMP = ['c_wind', 'c_solar', 'c_load', 'c_thermal', 'c_residual']
for c in ['y'] + COMP + ['s_hat', 'q_us']:
    P[c + '_dv'] = P[c] - P.groupby('day')[c].transform('mean')
P['sol_err_da'] = P.solar_da - P.solar_real          # + = DA view over-forecasts solar
P['sol_err_fc'] = P.solar_fc - P.solar_real
P['win_err_da'] = P.wind_da - P.wind_real
P['season'] = np.where(P.day.str[5:7].isin(['11', '12', '01', '02', '03', '04']), 'winter', 'summer')


def tday(x):  # day-clustered t of a mean of hourly values in one hour bucket = plain t over days
    x = x.dropna(); return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan


pd.set_option('display.width', 250); pd.set_option('display.max_columns', 40)
print('=== (d) hourly shape of spread and its components, EUR/MWh (hour minus day mean) ===')
grp = {'r2 winter (Nov25-Apr26)': (P.rnd == 'r2') & (P.season == 'winter'), 'r2 summer': (P.rnd == 'r2') & (P.season == 'summer'),
       'r3 (180 MW)': P.rnd == 'r3'}
for name, m in grp.items():
    g = P[m].groupby('h')[[c + '_dv' for c in ['y'] + COMP]].mean().round(1)
    g.columns = ['y', 'wind', 'solar', 'load', 'thermal', 'resid']
    g['t_y'] = P[m].groupby('h').y_dv.apply(tday).round(1)
    g['t_resid'] = P[m].groupby('h').c_residual_dv.apply(tday).round(1)
    print(f'\n-- {name}: {P[m].day.nunique()} days'); print(g.loc[[0, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22, 23]].T.to_string())

print('\n=== midday block 09-14 minus day mean, by month: spread vs components (EUR/MWh) ===')
M = P[P.h.between(9, 14)].groupby(['day']).agg(**{k: (k + '_dv', 'mean') for k in ['y'] + COMP}, rnd=('rnd', 'first'))
M['mon'] = M.index.str[:7]
tab = M.groupby('mon')[['y'] + COMP].mean().round(1)
tab['n'] = M.groupby('mon').size(); tab['t_y'] = M.groupby('mon').y.apply(tday).round(1)
tab['t_res'] = M.groupby('mon').c_residual.apply(tday).round(1)
print(tab.to_string())
for r in ('r2', 'r3'):
    s = M[M.rnd == r]
    print(r, 'midday y', round(s.y.mean(), 1), 't', round(tday(s.y), 1), '| resid', round(s.c_residual.mean(), 1), 't', round(tday(s.c_residual), 1),
          '| solar comp', round(s.c_solar.mean(), 1), 't', round(tday(s.c_solar), 1), '| wind', round(s.c_wind.mean(), 1), '| load', round(s.c_load.mean(), 1))

print('\n=== (c) solar forecast error by hour, MW (DA view - realised; + = over-forecast) and solar EUR/MW map ===')
for name, m in grp.items():
    g = P[m].groupby('h').agg(sol_fc=('solar_fc', 'mean'), err_da=('sol_err_da', 'mean'), err_fc=('sol_err_fc', 'mean'),
                              ipm=('solar_ipm', 'mean'), c_solar=('c_solar', 'mean'))
    g['t_err'] = P[m].groupby('h').sol_err_da.apply(tday)
    print(f'-- {name}'); print(g.loc[7:16].round(1).T.to_string())
print('\nmonthly midday (10-13) solar DA-view error MW, solar component EUR/MWh (level), resid level')
mm = P[P.h.between(10, 13)].groupby('mon').agg(sol_fc=('solar_fc', 'mean'), err_da=('sol_err_da', 'mean'),
                                               c_solar=('c_solar', 'mean'), c_res=('c_residual', 'mean'), y=('y', 'mean'))
print(mm.round(1).T.to_string())

print('\n=== (a) field hourly mass: field day PnL = sum_b beta_b * blocksum_b (MW held by all other teams) ===')
BL = {'00-05': range(0, 6), '06-08': range(6, 9), '09-14': range(9, 15), '15-18': range(15, 19), '19-23': range(19, 24)}
Y = P.pivot(index='day', columns='h', values='y')
X = pd.DataFrame({b: Y[list(hs)].sum(1) for b, hs in BL.items()})
D = P.groupby('day').agg(field_pnl=('field_pnl', 'first'), rnd=('rnd', 'first'), cap=('cap', 'first'), n=('n_teams', 'first'))


def ols(y, X):
    Xv = X.values; b, *_ = np.linalg.lstsq(Xv, y.values, rcond=None)
    e = y.values - Xv @ b; s2 = e @ e / (len(y) - Xv.shape[1])
    se = np.sqrt(np.diag(s2 * np.linalg.inv(Xv.T @ Xv)))
    return pd.Series(b, X.columns), pd.Series(b / se, X.columns), 1 - e.var() / y.values.var()


for name, m in {'r2': D.rnd == 'r2', 'r3': D.rnd == 'r3', 'r3 Nov-Jan': (D.rnd == 'r3') & (D.index < '2027-02-01'),
                'r3 Feb-Apr': (D.rnd == 'r3') & (D.index >= '2027-02-01')}.items():
    b, t, r2 = ols(D.field_pnl[m], X[m])
    cap = D.cap[m].iloc[0]
    print(f'{name:12s} n={m.sum():3d} R2={r2:.2f}  field MW by block: ' + '  '.join(f'{k} {b[k]:+6.0f}({t[k]:+.1f})' for k in b.index)
          + f'   | per team at cap {cap:.0f}: ' + ' '.join(f'{b[k] / D.n[m].mean() / cap:+.0%}' for k in b.index))
# field mass conditional on our S_hat (crowd follows the consensus signal): regressors s_h*1 and s_h*S_hat_h by block
print('\nfield = a_b + c_b * S_hat_h (MW and MW per EUR of S_hat), days with S_hat:')
SH = P.pivot(index='day', columns='h', values='s_hat')
for name, m in {'r2': D.rnd == 'r2', 'r3': D.rnd == 'r3'}.items():
    ok = m & SH.notna().all(1)
    Xa = X.copy(); Xa.columns = ['a' + c for c in X.columns]
    Xc = pd.DataFrame({'c' + b: (Y[list(hs)] * SH[list(hs)]).sum(1) for b, hs in BL.items()})
    b, t, r2 = ols(D.field_pnl[ok], pd.concat([Xa, Xc], axis=1)[ok])
    print(f'{name} n={ok.sum()} R2={r2:.2f} ' + '  '.join(f'{k} {b[k]:+.1f}({t[k]:+.1f})' for k in b.index))
    mid = SH[ok][list(range(9, 15))].values.mean(); oth = SH[ok][[6, 7, 8, 15, 16, 17, 18]].values.mean()
    print(f'   mean S_hat 09-14 {mid:+.1f}, 06-08+15-18 {oth:+.1f}')
print('\nmean S_hat shape (hour minus day mean) by hour, and corr(S_hat_dv, y_dv) per hour:')
for r in ('r2', 'r3'):
    q = P[(P.rnd == r) & P.s_hat.notna()]
    g = q.groupby('h').agg(s=('s_hat_dv', 'mean'), qus=('q_us_dv', 'mean'))
    g['corr'] = q.groupby('h').apply(lambda x: x.s_hat_dv.corr(x.y_dv))
    print(r); print(g.loc[[0, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 22]].round(2).T.to_string())
