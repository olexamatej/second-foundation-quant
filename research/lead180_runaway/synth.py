"""Synthesis check: rescore the two near-miss overlays on the full 300-day r3 book (our_net NaN = flat, as verified in
runaway_da_curve/VERIFY_A_adapt_M15.md) and measure their day-increment correlations with each other and with team PnL.
No new parameters: configs are copied from runaway_when_earn/cand.py (WFD g2) and runaway_da_curve (A_adapt_M15, C_static)."""
import numpy as np, pandas as pd
R = '/home/dev/projects/personal/second-foundation-quant/'
D = R + 'data/lead180_runaway/'
CAP = 180; RUN = pd.Timestamp('2027-05-15')
h = pd.read_parquet(D + 'hours.parquet'); h['day'] = pd.to_datetime(h['day'])
piv = lambda c: h.pivot(index='day', columns='hour', values=c)
s = piv('spread'); da = piv('da'); q0 = piv('our_net').fillna(0)
f = pd.read_parquet(D + 'forecasts.parquet'); f = f[f.variable == 'wind']; f['day'] = pd.to_datetime(f['day'])
g = f.groupby(['day', 'hour']).agg(eqw=('forecast', 'mean'), dv=('da_view', 'first'), spm=('spread_per_mw', 'first'))
sw = (g.spm * (g.eqw - g.dv)).unstack('hour').reindex(s.index)

def inc(o, K):
    q = (q0 + o).clip(-CAP, CAP)
    return ((q - q0) * (s + K * q0) - K * (q ** 2 - q0 ** 2)).sum(axis=1)

def st(x):
    x = x.dropna(); return x.mean(), x.mean() / x.std() * np.sqrt(len(x)), len(x)

da1 = da.shift(1)
fac = -(da1.sub(da1.mean(axis=1), axis=0)).div(da1.std(axis=1), axis=0).clip(-1.5, 1.5) / 1.5
unit = (fac * s).sum(axis=1)
sig = np.sign(unit.shift(2).rolling(30, min_periods=20).sum())
ok = sig.notna() & fac.notna().all(axis=1)

t = pd.read_parquet(D + 'teams_day.parquet'); t['day'] = pd.to_datetime(t['day'])
P = pd.DataFrame({k: t[t.team == v].set_index('day').pnl for k, v in
                  {'EQF': 'Els Quantre Fantàstics', 'Meow': 'Meow', 'us': 'bahnaci.cz'}.items()})
out = {}
for K in (0.0195, 0.03):
    arms = {'WFD_g2': inc(2 * sw, K), 'A_adapt_M15': inc(fac.mul(sig, axis=0).fillna(0) * 15, K)[ok],
            'C_static_M15': inc(fac.fillna(0) * 15, K)[ok]}
    for n, d in arms.items():
        d = d.dropna(); half = d.index[len(d) // 2]; m, tt, nn = st(d)
        n60 = d.iloc[-60:]; ex5 = d.drop(d.nlargest(5).index).mean()
        print(f'K={K} {n}: {m:+.0f}/d t {tt:+.2f} n {nn} | H1 {st(d[d.index<half])[0]:+.0f} (t {st(d[d.index<half])[1]:+.2f})'
              f' H2 {st(d[d.index>=half])[0]:+.0f} (t {st(d[d.index>=half])[1]:+.2f}) | new60 {n60.mean():+.0f} (t {st(n60)[1]:+.2f})'
              f' | run {d[d.index>=RUN].mean():+.0f} | ex5 {ex5:+.0f}/d | worst {d.min():+.0f}')
        print('   months', d.groupby(d.index.to_period('M')).mean().round(0).astype(int).to_dict())
        if K == 0.0195: out[n] = d
X = pd.DataFrame(out).join(P, how='inner').dropna()
print('\nday-PnL correlations (K 0.0195, common days n=%d)' % len(X)); print(X.corr().round(2))
print('\nrunaway window only'); print(X[X.index >= RUN].corr().round(2))
c = X[['WFD_g2', 'A_adapt_M15']].sum(axis=1); print('\nWFD_g2 + A_adapt_M15 combined: %+.0f/d t %+.2f' % st(c)[:2],
      '| new60 %+.0f t %+.2f' % st(c.iloc[-60:])[:2], '| ex5 %+.0f' % c.drop(c.nlargest(5).index).mean(), '| worst %+.0f' % c.min())
