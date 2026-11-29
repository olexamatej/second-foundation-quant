"""One hourly table 2023-01..latest r3: day, h, spread, solar_fc, wind_fc (provider means, gate), s_hat (traded/rebuilt
gate Ŝ where we have it), our_net (logged fill, krejzac/VM), period. Cache data/mid180_skeptic/hourly.parquet."""
import os, glob, json, numpy as np, pandas as pd
HERE = os.path.dirname(__file__); REPO = os.path.join(HERE, '..', '..'); D = os.path.join(REPO, 'data', 'mid180_skeptic')
def period(d):
    return '2023' if d < '2024-01-01' else '2024' if d < '2025-01-01' else 'r1' if d < '2025-07-31' else 'r2' if d < '2026-11-23' else 'r3'
def build():
    A = pd.read_parquet(os.path.join(REPO, 'data', 'lead180_reverse', 'allhours.parquet'))
    A = A[A.day < '2026-11-23'][['day', 'h', 'spread', 'solar_fc', 'wind_fc']]
    # krejzac spreads + our net for every live day (fills r2 days without forecasts)
    k = []
    for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
        j = json.load(open(f))
        if not j.get('complete') or len(j.get('hours') or []) != 24: continue
        for x in j['hours']:
            k.append(dict(day=j['day'], h=x['hour_utc'], k_spread=x['spread_eur_mwh'], our_net=x.get('our_net_mwh')))
    k = pd.DataFrame(k)
    r = []
    for f in sorted(glob.glob(os.path.join(D, 'r3_*.json'))):
        for x in json.load(open(f))['rows']:
            r.append(dict(day=x['delivery_utc'][:10], h=x['hour_utc'], spread=x['market.spread_eur_mwh'],
                          solar_fc=np.mean(x['forecasts.solar.forecasters_mw']), wind_fc=np.mean(x['forecasts.wind.forecasters_mw']),
                          vm_net=x.get('team.net_energy_mwh')))
    r = pd.DataFrame(r).drop_duplicates(['day', 'h'])
    r = r[r.groupby('day').spread.transform(lambda s: s.notna().sum()) == 24]
    H = pd.concat([A, r], ignore_index=True).merge(k, on=['day', 'h'], how='outer')
    H['spread'] = H.spread.fillna(H.k_spread)
    H['our_net'] = H.our_net.fillna(H.get('vm_net'))
    H = H[H.groupby('day').spread.transform(lambda s: s.notna().sum()) == 24]
    s = {}
    for p in ['research/deep_audit/r3_OOS/out/shat_full.parquet']:
        q = pd.read_parquet(os.path.join(REPO, p))
        for t, v in zip(q.delivery_utc, q.s_final): s[pd.Timestamp(t).strftime('%Y-%m-%d %H')] = v
    for l in open(os.path.join(REPO, 'runs', 'live', 'shat_final.jsonl')):
        j = json.loads(l)
        for p, v in zip(j['products'], j['s_hat']): s[p[:13]] = v
    H['s_hat'] = [s.get(f'{d} {h:02d}') for d, h in zip(H.day, H.h)]
    H['period'] = H.day.map(period)
    H = H.sort_values(['day', 'h']).reset_index(drop=True)
    H[['day', 'h', 'spread', 'k_spread', 'solar_fc', 'wind_fc', 's_hat', 'our_net', 'period']].to_parquet(os.path.join(D, 'hourly.parquet'))
    return H
if __name__ == '__main__':
    H = build()
    print(H.groupby('period').agg(days=('day', 'nunique'), lo=('day', 'min'), hi=('day', 'max'), shat=('s_hat', lambda x: x.notna().mean()),
                                  solar=('solar_fc', lambda x: x.notna().mean())))
    m = H.k_spread.notna() & (H.period == 'r3')
    print('r3 VM vs krejzac spread max abs diff', (H.spread - H.k_spread)[m].abs().max())
