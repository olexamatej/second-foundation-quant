"""Robustness of RESD (trailing day-mean residual level, lag 2): monthly, sign-only, circular-shift placebo,
component split, and pre-180 r2 (60 MW) history."""
import sys, glob; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
pd.set_option('display.width', 250); pd.set_option('display.max_rows', 400)
h, P = load()
R = wide(h, 'c_residual'); SP = wide(h, 'spread'); Q0 = wide(h, 'q0')
assert (pd.Series(R.index).diff().dropna() == pd.Timedelta(days=1)).all(), 'gap in days'

def day_incr(sig, g, Sp=SP, q0=Q0, cap=180, K=0.0195, hrs=range(24)):
    """sig: day-indexed signal (EUR/MWh); position add = g*sig in `hrs`."""
    d = pd.DataFrame(0.0, index=Sp.index, columns=Sp.columns)
    for c in hrs: d[c] = (g * sig).fillna(0.0)
    q1 = (q0 + d).clip(-cap, cap); dd = q1 - q0
    return (dd * Sp - K * dd * q1).sum(axis=1)

def stats(x):
    x = x.dropna(); n = len(x)
    return dict(n=n, eur_d=x.mean(), t=x.mean() / (x.std(ddof=1) / np.sqrt(n)), ex5=x.sort_values().iloc[:-5].mean(), worst=x.min())

def sig_res(Rw, n):
    return Rw.mean(axis=1).shift(2).rolling(n, min_periods=n).mean()

print('=== 1. monthly, RESD n=21/30 g=2, K 0.0195 (EUR/day) and the signal mean (EUR/MWh)')
rows = {}
for n in [14, 21, 30]:
    s = sig_res(R, n); x = day_incr(s, 2); x = x[s.notna()]
    rows[f'RESD_{n}_g2'] = x.groupby(x.index.to_period('M')).mean().round(0)
    rows[f'sig_{n}'] = s.groupby(s.index.to_period('M')).mean().round(1)
rows['days'] = SP.groupby(SP.index.to_period('M')).size()
rows['spread_daymean'] = SP.mean(axis=1).groupby(SP.index.to_period('M')).mean().round(1)
rows['resid_daymean'] = R.mean(axis=1).groupby(R.index.to_period('M')).mean().round(1)
print(pd.DataFrame(rows).to_string())

print('\n=== 2. sign-only: delta = M * sign(sig_n), all 24 h')
for n in [14, 21, 30]:
    s = np.sign(sig_res(R, n))
    for M in [10, 20, 40]:
        x = day_incr(s, M); x = x[s.notna()]
        st = stats(x); print(f'SIGN n={n} M={M}:', {k: round(v, 2) if k == 't' else round(v) for k, v in st.items()}, 'new60', round(x.iloc[-60:].mean()), 'H1', round(x.iloc[:len(x)//2].mean()), 'H2', round(x.iloc[len(x)//2:].mean()))

print('\n=== 3. circular-shift placebo (signal path kept, misaligned by k days), n=21 and 30, g=2: t distribution')
for n in [21, 30]:
    s = sig_res(R, n); real = stats(day_incr(s, 2)[s.notna()])['t']
    ts = []
    for k in range(35, 266, 3):
        v = s.dropna(); sh = pd.Series(np.roll(v.values, k), index=v.index)
        ts.append(stats(day_incr(sh, 2)[sh.index])['t'])
    ts = np.array(ts)
    print(f'n={n}: real t {real:.2f}; placebo t mean {ts.mean():.2f} sd {ts.std():.2f} max {ts.max():.2f}; share >= real {np.mean(ts >= real):.3f}; share |t|>=|real| {np.mean(np.abs(ts) >= abs(real)):.3f}')

print('\n=== 4. which trailing component carries it (n=21, g=2 MW per EUR, increment over book)')
for v in ['c_residual', 'c_wind', 'c_solar', 'c_load', 'c_thermal', 'spread']:
    s = sig_res(wide(h, v), 21); x = day_incr(s, 2)[s.notna()]; st = stats(x)
    print(f'{v:11s}', {k: round(val, 2) if k == 't' else round(val) for k, val in st.items()}, 'new60', round(x.iloc[-60:].mean()))
h['fund'] = h.spread - h.c_residual
s = sig_res(R, 21) - sig_res(wide(h, 'fund'), 21); x = day_incr(s, 1)[s.notna()]; print('resid - fund (g=1)', {k: round(val, 2) for k, val in stats(x).items()}, 'new60', round(x.iloc[-60:].mean()))

print('\n=== 5. day-level IC: corr(signal_D, day-mean spread_D) and with our own day net')
for n in [14, 21, 30]:
    s = sig_res(R, n); m = s.notna()
    print(n, 'IC', round(np.corrcoef(s[m], SP.mean(axis=1)[m])[0, 1], 3), ' corr with our day-mean net', round(np.corrcoef(s[m], Q0.mean(axis=1)[m])[0, 1], 3),
          ' corr w/ resid_D', round(np.corrcoef(s[m], R.mean(axis=1)[m])[0, 1], 3), ' sig sd', round(s.std(), 2))

print('\n=== 6. pre-180 history: r2 live (60 MW). residual = spread - sum implied; book = team.net_energy_mwh (NaN flat)')
fr = []
for f in sorted(glob.glob('data/live180_incr/r2_*.csv')):
    fr.append(pd.read_csv(f, usecols=lambda c: c in ('delivery_utc', 'capacity_phase_mw', 'market.spread_eur_mwh', 'team.net_energy_mwh',
              'forecasts.wind.implied_spread_eur_mwh', 'forecasts.solar.implied_spread_eur_mwh', 'forecasts.load.implied_spread_eur_mwh', 'forecasts.thermal.implied_spread_eur_mwh')))
r2 = pd.concat(fr).drop_duplicates('delivery_utc')
r2['t'] = pd.to_datetime(r2.delivery_utc, utc=True); r2['day'] = r2.t.dt.tz_localize(None).dt.floor('D'); r2['hour'] = r2.t.dt.hour
r2 = r2.dropna(subset=['market.spread_eur_mwh'])
r2['res'] = r2['market.spread_eur_mwh'] - r2[[c for c in r2.columns if 'implied' in c]].sum(axis=1)
print('r2 rows', len(r2), r2.day.min(), r2.day.max(), 'caps', r2.capacity_phase_mw.value_counts().to_dict(), 'resid sd', round(r2.res.std(), 1), 'vs r3', round(h.c_residual.std(), 1))
full = pd.date_range(r2.day.min(), r2.day.max(), freq='D')
R2 = r2.pivot(index='day', columns='hour', values='res').reindex(full); S2 = r2.pivot(index='day', columns='hour', values='market.spread_eur_mwh').reindex(full)
Q2 = r2.pivot(index='day', columns='hour', values='team.net_energy_mwh').reindex(full).fillna(0.0)
ok = S2.notna().all(axis=1)
print('complete days', int(ok.sum()), 'of', len(full), '| day-mean resid autocorr L2', round(R2.mean(axis=1).autocorr(2), 3), 'r3:', round(R.mean(axis=1).autocorr(2), 3))
for n in [14, 21, 30]:
    s = sig_res(R2, n)
    for g in [2 / 3, 2]:
        x = day_incr(s, g, Sp=S2, q0=Q2, cap=60)[s.notna() & ok]
        st = stats(x); hh = len(x) // 2
        print(f'r2 RESD_{n} g={g:.2f}:', {k: round(v, 2) if k == 't' else round(v) for k, v in st.items()}, 'H1', round(x.iloc[:hh].mean()), 'H2', round(x.iloc[hh:].mean()),
              '| IC', round(np.corrcoef(s[s.notna() & ok], S2.mean(axis=1)[s.notna() & ok])[0, 1], 3))
    xs = (s * S2.sum(axis=1))[s.notna() & ok]
    print('   gross unit by half-year:', xs.groupby(xs.index.to_period('Q')).apply(lambda y: round(y.mean() / (y.std() / np.sqrt(len(y))), 1)).to_dict())
