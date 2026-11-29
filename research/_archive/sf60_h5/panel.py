"""H5 panel: hourly Ŝ, spread, wind/load/solar forecast means (/installed or z) for history (rec_* Ŝ) and live 2025 (logged Ŝ)."""
import glob, json, numpy as np, pandas as pd
H = 'data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
W = [f'wind_forecaster_{i}' for i in range(1, 5)]; S = [f'solar_forecaster_{i}' for i in range(1, 5)]; LD = [f'load_forecaster_{i}' for i in range(1, 5)]
def fe(o):
    return pd.DataFrame({'wind': o[W].mean(1) / o.wind_installed_mw, 'solar': o[S].mean(1) / o.solar_installed_mw, 'load': o[LD].mean(1)}, index=o.index)
o = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/outlook_hourly/*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc')
p = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/prices_hourly/*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc')
print(p.columns.tolist())
spc = [c for c in p.columns if 'spread' in c]
sp = p[spc[0]] if spc else p[[c for c in p.columns if 'settle' in c or 'realis' in c][0]] - p[[c for c in p.columns if 'day_ahead' in c][0]]
r = pd.concat(pd.read_parquet(f) for f in glob.glob('runs/research/sizing/rec_*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').s_hat
hist = fe(o).join(sp.rename('spread')).join(r.rename('s_hat'), how='inner'); hist['src'] = 'hist'
oo, ss = {}, {}
for f in sorted(glob.glob('/tmp/sfrefit/rd_*.json')):
    d = json.load(open(f))
    for x in d['outlook']: oo[pd.Timestamp(x['delivery_start']).tz_convert('UTC')] = x
    for x in d['market']:
        if x['realised_available']: ss[pd.Timestamp(x['delivery_start']).tz_convert('UTC')] = x['spread_eur_mwh']
ol = pd.DataFrame.from_dict(oo, orient='index')
for c in W + S + LD + ['wind_installed_mw', 'solar_installed_mw']: ol[c] = ol[c].astype(float)
lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
sl = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
live = fe(ol).join(pd.Series(ss).rename('spread')).join(sl.rename('s_hat'), how='inner'); live['src'] = 'live'
P = pd.concat([hist, live]).sort_index(); P.index.name = 't'
P = P[P.s_hat.notna()]
print(P.groupby('src').agg(n=('s_hat', 'size'), a=('s_hat', lambda x: x.index.min()), b=('s_hat', lambda x: x.index.max()), sp_na=('spread', lambda x: x.isna().sum())))
P.to_parquet('research/sf60_h5/panel.parquet')
