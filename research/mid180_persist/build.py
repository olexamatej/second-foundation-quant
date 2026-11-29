"""Build one hourly table 2023-01..latest settled r3 day.
Sources: history archive 2023-24 + live 2025-01..2026-10-17 gate forecasts (research/lead180_reverse/allhours.parquet),
krejzac mirror (spreads, ex-post driver components, our net) for 2025-01..latest,
VM rounds/r3/analysis (gate provider forecasts, da_view, realised) cached in data/lead180_oracle/r3_analysis.json
(2026-11-23..2027-03-04) and data/mid180_persist/r3_*.json (2027-02-15..latest, fetched chunked by ~2 weeks).
Output: data/mid180_persist/hourly.parquet with day, h, spread, {wind,solar,load}_fc (provider mean MW), solar_da,
c_{wind,solar,load,thermal,residual} (ex post), our_net, first_seen (real UTC when VM indexed the day), per."""
import os, glob, json, numpy as np, pandas as pd
REPO = os.path.join(os.path.dirname(__file__), '..', '..')
D = os.path.join(REPO, 'data')
OUT = os.path.join(D, 'mid180_persist', 'hourly.parquet')


def per(d):
    if d < '2025-01-01': return 'hist'
    if d < '2025-07-31': return 'r1'
    if d < '2026-11-23': return 'r2'
    return 'r3'


def build():
    A = pd.read_parquet(os.path.join(D, 'lead180_reverse', 'allhours.parquet'))
    A = A[A.src != 'r3'][['day', 'h', 'spread', 'wind_fc', 'solar_fc', 'load_fc']]
    # krejzac: spreads + components + our net for every mirrored day
    rows = []
    for f in sorted(glob.glob(os.path.join(D, 'krejzac', 'days', '*.json'))):
        j = json.load(open(f))
        if not j.get('complete') or len(j.get('hours') or []) != 24: continue
        for h in j['hours']:
            c = h.get('spread_components_eur_mwh') or {}
            rows.append(dict(day=j['day'], h=h['hour_utc'], k_spread=h['spread_eur_mwh'], our_net=h.get('our_net_mwh'),
                             **{f'c_{k}': c.get(k) for k in ('wind', 'solar', 'load', 'thermal', 'residual')}))
    K = pd.DataFrame(rows)
    # VM r3 analysis
    vm = json.load(open(os.path.join(D, 'lead180_oracle', 'r3_analysis.json')))['rows']
    for f in sorted(glob.glob(os.path.join(D, 'mid180_persist', 'r3_*.json'))):
        vm += json.load(open(f)).get('rows', [])
    vr = []
    for r in vm:
        if not r.get('realised_available') or r['market']['spread_eur_mwh'] is None: continue
        fc = r['forecasts']
        vr.append(dict(day=r['delivery_utc'][:10], h=r['hour_utc'], v_spread=r['market']['spread_eur_mwh'],
                       wind_fc=np.mean(fc['wind']['forecasters_mw']), solar_fc=np.mean(fc['solar']['forecasters_mw']),
                       load_fc=np.mean(fc['load']['forecasters_mw']), solar_da=fc['solar']['da_view_mw'],
                       first_seen=r['first_seen_utc']))
    V = pd.DataFrame(vr).drop_duplicates(['day', 'h'], keep='last')
    pre = A.merge(K, on=['day', 'h'], how='outer')
    pre = pre[pre.day < '2026-11-23']
    pre['spread'] = pre.spread.fillna(pre.k_spread)
    r3 = V.merge(K[K.day >= '2026-11-23'], on=['day', 'h'], how='outer')
    r3['spread'] = r3.v_spread.fillna(r3.k_spread)
    # history 2023-24: ex-post components rebuilt with the VM's da_view weights and per-MW coefficients
    hc = []
    for f in sorted(glob.glob(os.path.join(D, 'history', '*', 'prices_hourly', '*.parquet'))):
        d = pd.read_parquet(f)
        dv = lambda k, w: sum(wi * d[f'{k}_forecaster_{i + 1}'] for i, wi in enumerate(w))
        cw = -0.0191 * (d.wind_mw - dv('wind', (.664, .212, .054, .07)))
        cs = -0.0195 * (d.solar_mw - dv('solar', (.366, .069, .377, .188)))
        cl = 0.0211 * (d.demand_mw - dv('load', (.25, .25, .25, .25)))
        ct = -0.01 * (d.thermal_available_mw - d.thermal_announced_mw)
        hc.append(pd.DataFrame({'day': d.delivery_day.astype(str), 'h': pd.to_datetime(d.delivery_utc).dt.hour,
                                'hc_wind': cw, 'hc_solar': cs, 'hc_load': cl, 'hc_thermal': ct,
                                'hc_residual': d.spread_eur_mwh - cw - cs - cl - ct}))
    HC = pd.concat(hc).drop_duplicates(['day', 'h'])
    pre = pre.merge(HC, on=['day', 'h'], how='left')
    for k in ('wind', 'solar', 'load', 'thermal', 'residual'):
        pre[f'c_{k}'] = pre[f'c_{k}'].fillna(pre[f'hc_{k}'])
    pre = pre.drop(columns=[c for c in pre.columns if c.startswith('hc_')])
    X = pd.concat([pre, r3], ignore_index=True).drop(columns=['k_spread', 'v_spread'], errors='ignore')
    X = X.dropna(subset=['spread']).sort_values(['day', 'h']).reset_index(drop=True)
    X['per'] = X.day.map(per)
    X.to_parquet(OUT)
    return X, V, K


if __name__ == '__main__':
    X, V, K = build()
    chk = V.merge(K, on=['day', 'h'])
    print('VM vs krejzac spread max abs diff:', float((chk.v_spread - chk.k_spread).abs().max()), 'n', len(chk))
    print(X.groupby('per').agg(days=('day', 'nunique'), lo=('day', 'min'), hi=('day', 'max'),
                               solar_fc=('solar_fc', lambda s: s.notna().mean()), comp=('c_residual', lambda s: s.notna().mean())))
