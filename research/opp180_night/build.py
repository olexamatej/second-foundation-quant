"""Hourly table for the night/hour crowd-tax study: spread, ex-post components (residual = crowd proxy), our net.
- 2023-24: history archive, components rebuilt as in research/mid180_persist/build.py (da_view weights, per-MW coefs).
- 2025-01-01..latest: krejzac mirror days/<day>.json (complete=true only).
- Cross-check: VM rounds/r3/analysis spreads Apr-Jun 2027, fetched monthly (GET only) into data/opp180_night/vm_*.csv.
Output: data/opp180_night/hourly.parquet  (day, h, spread, c_wind, c_solar, c_load, c_thermal, c_residual, our_net, per)
  .venv/bin/python -I research/opp180_night/build.py
"""
import glob, json, os
import pandas as pd

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
D = os.path.join(R, 'data')
OUT = os.path.join(D, 'opp180_night', 'hourly.parquet')
COMP = ('wind', 'solar', 'load', 'thermal', 'residual')


def per(d):
    return 'hist' if d < '2025-01-01' else 'r1' if d < '2025-07-31' else 'r2' if d < '2026-11-23' else 'r3'


def history():
    out = []
    for f in sorted(glob.glob(os.path.join(D, 'history', '*', 'prices_hourly', '*.parquet'))):
        d = pd.read_parquet(f)
        dv = lambda k, w: sum(wi * d[f'{k}_forecaster_{i + 1}'] for i, wi in enumerate(w))
        cw = -0.0191 * (d.wind_mw - dv('wind', (.664, .212, .054, .07)))
        cs = -0.0195 * (d.solar_mw - dv('solar', (.366, .069, .377, .188)))
        cl = 0.0211 * (d.demand_mw - dv('load', (.25, .25, .25, .25)))
        ct = -0.01 * (d.thermal_available_mw - d.thermal_announced_mw)
        out.append(pd.DataFrame({'day': d.delivery_day.astype(str), 'h': pd.to_datetime(d.delivery_utc).dt.hour,
                                 'spread': d.spread_eur_mwh, 'c_wind': cw, 'c_solar': cs, 'c_load': cl,
                                 'c_thermal': ct, 'c_residual': d.spread_eur_mwh - cw - cs - cl - ct, 'our_net': 0.0}))
    H = pd.concat(out).drop_duplicates(['day', 'h'])
    return H[H.day < '2025-01-01']


def krejzac():
    rows = []
    for f in sorted(glob.glob(os.path.join(D, 'krejzac', 'days', '*.json'))):
        j = json.load(open(f))
        if not j.get('complete') or len(j.get('hours') or []) != 24:
            continue
        for h in j['hours']:
            c = h.get('spread_components_eur_mwh') or {}
            rows.append(dict(day=j['day'], h=h['hour_utc'], spread=h['spread_eur_mwh'],
                             our_net=h.get('our_net_mwh') or 0.0, **{f'c_{k}': c.get(k) for k in COMP}))
    return pd.DataFrame(rows)


if __name__ == '__main__':
    K = krejzac()
    X = pd.concat([history(), K], ignore_index=True).dropna(subset=['spread']).sort_values(['day', 'h'])
    X['per'] = X.day.map(per)
    X.to_parquet(OUT)
    V = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(D, 'opp180_night', 'vm_*.csv')))])
    V['day'] = V.delivery_utc.str[:10]; V['h'] = V.delivery_utc.str[11:13].astype(int)
    m = V.dropna(subset=['market.spread_eur_mwh']).merge(K, on=['day', 'h'])
    print('VM vs krejzac spread: n', len(m), 'max|diff|', float((m['market.spread_eur_mwh'] - m.spread).abs().max()),
          'VM last settled', V.dropna(subset=['market.spread_eur_mwh']).delivery_utc.max())
    print(X.groupby('per').agg(days=('day', 'nunique'), lo=('day', 'min'), hi=('day', 'max'),
                               res_ok=('c_residual', lambda s: s.notna().mean())))
