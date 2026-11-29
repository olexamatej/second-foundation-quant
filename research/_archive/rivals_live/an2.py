import numpy as np, pandas as pd
X = pd.read_pickle('research/rivals_live/data/X.pkl'); H = pd.read_pickle('research/rivals_live/data/H.pkl')
teams = [c for c in X.columns if c not in ('sum_s','abs_s','n','full_buy','hour_bias','lag1','lag1_h','oracle','m','q','os','reg','dir')]
fb = X.full_buy
tol = lambda v: np.isclose(X[v], -fb, rtol=2e-3, atol=5)
tolb = lambda v: np.isclose(X[v], fb, rtol=2e-3, atol=5)
FS = pd.DataFrame({t: tol(t) for t in teams}, index=X.index)
FB = pd.DataFrame({t: tolb(t) for t in teams}, index=X.index)
X['n_fullsell'] = FS.sum(1); X['n_fullbuy'] = FB.sum(1)
X['w'] = pd.to_datetime(X.index).to_period('W').astype(str)
print('teams at full sell / full buy per day, by week (mean)')
print(X.groupby('w')[['n_fullsell','n_fullbuy']].mean().round(1).T.to_string())
print('\nper team: days full sell / full buy, last 30 days and overall')
for t in sorted(teams, key=lambda t: -X[t].sum())[:12]:
    print(t[:22].ljust(22), int(FS[t].sum()), int(FB[t].sum()), '| last30', int(FS[t].iloc[-30:].sum()), int(FB[t].iloc[-30:].sum()))
# is full side chosen by lag1 sign? on days team is at full side
lag = np.sign(X.sum_s.shift(1))
for t in ['Mixstars','Els Quantre Fantàstics','aLLMighty aLLMonds','gex','Pastikari']:
    d_full = FS[t] | FB[t]
    side = np.where(FS[t], -1, 1)
    m = d_full & lag.notna()
    print(t[:18], 'full days', int(d_full.sum()), 'agree with lag1 sign', round((side[m] == lag[m]).mean(), 2) if m.sum() else None,
          'agree with today sign', round((side[m] == np.sign(X.sum_s[m])).mean(), 2) if m.sum() else None)
# market drift: monthly mean spread, frac neg hours, mean spread by hour last 30d vs before
H['m'] = H.day.str[:7]
print('\nmonthly mean spread / frac neg hours')
print(H.groupby('m').s.agg(['mean', lambda x: (x < 0).mean(), 'std']).round(2).to_string())
last = H[H.day >= sorted(H.day.unique())[-30]]
print('\nlast 30d mean spread by hour UTC'); print(last.groupby('h').s.mean().round(1).to_dict())
# day-sign persistence over time
sgn = np.sign(X.sum_s)
pers = (sgn == sgn.shift(1)).groupby(X.m).mean().round(2)
print('\nday-sign persistence by month', pers.to_dict())
# our net position stats per month: buy share hours
H['us_side'] = np.sign(H.us_mwh)
print('\nour buy share / sell share / hit by month')
g = H[H.us_mwh.notna() & (H.us_mwh != 0)]
print(g.groupby('m').apply(lambda x: pd.Series(dict(buy=(x.us_side > 0).mean(), hit=(np.sign(x.s) == x.us_side).mean(), absmw=x.us_mwh.abs().mean()))).round(2).to_string())
# would "full sell always" from Feb have beaten us?
print('\nalways-sell 20MW by month k', (-fb.groupby(X.m).sum() / 1e3).round(1).to_dict())
print('us by month k', (X['bahnaci.cz'].groupby(X.m).sum() / 1e3).round(1).to_dict())
X.to_pickle('research/rivals_live/data/X2.pkl')
