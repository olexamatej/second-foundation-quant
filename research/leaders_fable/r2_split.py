"""RESD in pre-180 history split by cap phase + check that the r2 residual construction equals c_residual on the r3 overlap."""
import sys, glob; sys.path.insert(0, 'research/leaders_fable')
import numpy as np, pandas as pd
from panel import *
h, P = load()
cols = ('delivery_utc', 'capacity_phase_mw', 'market.spread_eur_mwh', 'team.net_energy_mwh', 'forecasts.wind.implied_spread_eur_mwh',
        'forecasts.solar.implied_spread_eur_mwh', 'forecasts.load.implied_spread_eur_mwh', 'forecasts.thermal.implied_spread_eur_mwh')
def rd(pat):
    r = pd.concat([pd.read_csv(f, usecols=lambda c: c in cols) for f in sorted(glob.glob(pat))]).drop_duplicates('delivery_utc')
    r['t'] = pd.to_datetime(r.delivery_utc, utc=True); r['day'] = r.t.dt.tz_localize(None).dt.floor('D'); r['hour'] = r.t.dt.hour
    r = r.dropna(subset=['market.spread_eur_mwh']); r['res'] = r['market.spread_eur_mwh'] - r[[c for c in r.columns if 'implied' in c]].sum(axis=1); return r
r3 = rd('data/live180_incr/r3_*.csv').merge(h[['day', 'hour', 'c_residual']], on=['day', 'hour'])
print('r3 overlap rows', len(r3), 'corr(res, c_residual)', round(r3.res.corr(r3.c_residual), 4), 'mean abs diff', round((r3.res - r3.c_residual).abs().mean(), 3))
r2 = rd('data/live180_incr/r2_*.csv')
full = pd.date_range(r2.day.min(), r2.day.max(), freq='D')
R2 = r2.pivot(index='day', columns='hour', values='res').reindex(full); S2 = r2.pivot(index='day', columns='hour', values='market.spread_eur_mwh').reindex(full)
Q2 = r2.pivot(index='day', columns='hour', values='team.net_energy_mwh').reindex(full).fillna(0.0)
cap = r2.groupby('day').capacity_phase_mw.first().reindex(full)
ok = S2.notna().all(axis=1)
print('cap phases:', {c: (str(d.index.min().date()), str(d.index.max().date()), len(d)) for c, d in cap.dropna().groupby(cap.dropna())})
print('monthly day-mean residual r2:', R2.mean(axis=1).groupby(full.to_period('M')).mean().round(1).to_dict())
print('monthly day-mean residual r3:', h.groupby(h.day.dt.to_period('M')).c_residual.mean().round(1).to_dict())
for n in [14, 21, 30]:
    s = R2.mean(axis=1).shift(2).rolling(n, min_periods=n).mean()
    for c in sorted(cap.dropna().unique()):
        m = s.notna() & ok & (cap == c)
        if m.sum() < 30: continue
        g = 2 * c / 180                      # same fraction of cap as r3 g=2
        q0 = Q2[m].values; lim = np.maximum(c, np.abs(q0)); q1 = np.clip(q0 + g * s[m].values[:, None], -lim, lim); d = q1 - q0   # cap label is not exact: never re-clip the existing book
        for K in (0.0195, 0.03):
            x = (d * S2[m].values - K * d * q1).sum(1)
            print(f'RESD_{n} cap {int(c)} g={g:.2f} K={K}: n={m.sum()} eur/d {x.mean():.0f} t {x.mean() / (x.std(ddof=1) / np.sqrt(len(x))):.2f} | IC {np.corrcoef(s[m], S2.mean(axis=1)[m])[0, 1]:.3f} | mean|d| {np.abs(d).mean():.1f} | max|q0| {np.abs(q0).max():.0f}')
