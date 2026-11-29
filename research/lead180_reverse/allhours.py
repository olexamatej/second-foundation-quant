"""Hourly table over history 2023-24 (archive), live 2025-01..2026-10 (data/live_forecasts json, latest create<=gate)
and r3 (VM analysis): day, h, spread, wind_fc, solar_fc, load_fc (provider means, MW). Cached parquet."""
import os, glob, json, numpy as np, pandas as pd
HERE = os.path.dirname(__file__); REPO = os.path.join(HERE, '..', '..')
OUT = os.path.join(REPO, 'data', 'lead180_reverse', 'allhours.parquet')
def build():
    parts = []
    hist = glob.glob(os.path.join(REPO, 'data', 'history', '*', 'prices_hourly', '*.parquet'))
    for f in sorted(hist):
        d = pd.read_parquet(f)
        r = pd.DataFrame({'day': d.delivery_day.astype(str), 'h': pd.to_datetime(d.delivery_utc).dt.hour, 'spread': d.spread_eur_mwh})
        for k in ('wind', 'solar', 'load'):
            r[k + '_fc'] = d[[f'{k}_forecaster_{i}' for i in range(1, 5)]].mean(axis=1)
        r['src'] = 'hist'; parts.append(r)
    # live days: forecasts from json, spreads from krejzac
    kd = os.path.join(REPO, 'data', 'krejzac', 'days'); spreads = {}
    for f in glob.glob(os.path.join(kd, '*.json')):
        j = json.load(open(f))
        if j.get('complete') and len(j.get('hours') or []) == 24:
            spreads[j['day']] = {h['hour_utc']: h['spread_eur_mwh'] for h in j['hours']}
    rows = []
    for f in sorted(glob.glob(os.path.join(REPO, 'data', 'live_forecasts', '*.json'))):
        j = json.load(open(f)); day = j['day']
        if day not in spreads: continue
        fc = pd.DataFrame(j['forecasts']); fc = fc[fc.create_date_utc <= j['gate']]
        fc = fc.sort_values('create_date_utc').groupby(['technology', 'forecaster', 'value_date_utc']).value_mw.last().reset_index()
        fc['h'] = pd.to_datetime(fc.value_date_utc).dt.hour
        m = fc.groupby(['technology', 'h']).value_mw.mean().unstack(0)
        for h in range(24):
            if h not in m.index: continue
            rows.append(dict(day=day, h=h, spread=spreads[day][h], wind_fc=m.loc[h].get('wind'), solar_fc=m.loc[h].get('solar'),
                             load_fc=m.loc[h].get('load'), src='live'))
    parts.append(pd.DataFrame(rows))
    r3 = json.load(open(os.path.join(REPO, 'data', 'lead180_reverse', 'r3_analysis.json')))['rows']
    rows = [dict(day=r['delivery_utc'][:10], h=r['hour_utc'], spread=r['market']['spread_eur_mwh'],
                 **{k + '_fc': np.mean(r['forecasts'][k]['forecasters_mw']) for k in ('wind', 'solar', 'load')}, src='r3') for r in r3]
    parts.append(pd.DataFrame(rows))
    A = pd.concat(parts, ignore_index=True)
    A = A.drop_duplicates(['day', 'h'], keep='last').dropna(subset=['spread']).sort_values(['day', 'h'])
    A.to_parquet(OUT); return A
def get():
    return pd.read_parquet(OUT) if os.path.exists(OUT) else build()
if __name__ == '__main__':
    A = build(); print(A.groupby('src').agg(n=('day', 'nunique'), lo=('day', 'min'), hi=('day', 'max')))
