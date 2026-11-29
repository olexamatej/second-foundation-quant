"""Build one hourly table (2023-24 archive + r2 + r3) for the DA-trend increment test.

Inputs (read-only): data/history/*/prices_hourly (2023-24), data/e180_datrend/r{2,3}_*.csv (VM agent API
rounds/<r>/analysis, fetched month by month with fetch.sh), runs/live/v2rb_shat.jsonl + shat_final.jsonl (S_hat).
Output: data/e180_datrend/hours.parquet with day, h, era, da, y (spread), wind provider mean, S_hat, logged net.
"""
import glob, json, os
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, 'data', 'e180_datrend')

# archive 2023-24
x = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f'{ROOT}/data/history/*/prices_hourly/*.parquet'))])
t = pd.to_datetime(x.delivery_utc, utc=True)
hist = pd.DataFrame(dict(t=t.values, da=x.day_ahead_price_eur_mwh.values, y=x.spread_eur_mwh.values,
                         wind=x[[f'wind_forecaster_{i}' for i in range(1, 5)]].mean(axis=1).values, net=np.nan))
hist['era'] = 'hist'

# live r2 / r3 from the VM analysis CSVs
L = []
for r in ('r2', 'r3'):
    for f in sorted(glob.glob(f'{D}/{r}_*.csv')):
        q = pd.read_csv(f)
        if q.empty:
            continue
        w = np.array([json.loads(s) if isinstance(s, str) else [np.nan] * 4 for s in q['forecasts.wind.forecasters_mw']], float)
        L.append(pd.DataFrame(dict(t=pd.to_datetime(q.delivery_utc, utc=True), da=q['market.day_ahead_price_eur_mwh'],
                                   y=q['market.spread_eur_mwh'], wind=w.mean(1), net=q['team.net_energy_mwh'], era=r)))
live = pd.concat(L, ignore_index=True)
H = pd.concat([hist, live], ignore_index=True)
H['t'] = pd.to_datetime(H.t, utc=True)
H = H.drop_duplicates('t', keep='last').sort_values('t').reset_index(drop=True)
H['day'] = H.t.dt.strftime('%Y-%m-%d'); H['h'] = H.t.dt.hour

# S_hat: v2rb log, shat_final overrides (same convention as /tmp/sf_lufy/shape_wf.py)
S = {}
for l in open(f'{ROOT}/runs/live/v2rb_shat.jsonl'):
    r = json.loads(l); S[r['delivery_utc'][:13]] = r['s_hat']
for l in open(f'{ROOT}/runs/live/shat_final.jsonl'):
    r = json.loads(l)
    for p, s in zip(r['products'], r['s_hat']):
        S[p[:13].replace(' ', 'T')] = s
H['s'] = [S.get(k) for k in H.t.dt.strftime('%Y-%m-%dT%H')]
H['s'] = H.s.astype(float)
# r2 gap 2025-07-31..11-08 has no live log: fill from data/shat_full.parquet s_v2r (corr 1.000 with the log on overlap)
F = pd.read_parquet(f'{ROOT}/data/shat_full.parquet')
fill = pd.Series(F.s_v2r.values, index=pd.to_datetime(F.delivery_utc, utc=True))
fill = fill[~fill.index.duplicated()]
m = H.s.isna() & (H.era != 'hist')
H.loc[m, 's'] = H.loc[m, 't'].map(fill).values
H.to_parquet(f'{D}/hours.parquet')
print(H.groupby('era').agg(n=('y', 'size'), settled=('y', lambda v: v.notna().sum()), first=('day', 'min'),
                           last=('day', 'max'), s_cov=('s', lambda v: v.notna().mean())))
print('last settled day:', H[H.y.notna()].day.max(), ' last S_hat day:', H[H.s.notna()].day.max())
