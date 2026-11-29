"""Hourly panel for the sizing grid: day, h, y (spread), solar_fc and wind_fc (provider means, gate-known),
n_act (our actual signed fills, 0 when unknown), s (our pre-tilt gate S_hat, NaN when unknown).

Sources: history 2023-24 and live 2025-01..2026-10-17 from research/lead180_reverse allhours.parquet;
r2 2025-07-31..2026-11-22 from /tmp/sf_lufy/r2_*.csv (VM r2 analysis, has our fills);
r3 2026-11-23.. from the VM r3 analysis (cached in data/mid180_size/r3_*.csv);
spreads for any remaining day (e.g. 2026-10-18..11-22 gap) from the krejzac mirror (shape windows only).
S_hat: shat_final.jsonl (latest record per day) > shat_full.parquet s_final.  Records whose strategy has the
shape/jump tilt carry the tilted S_hat; tilt.py removes it (s = s_logged - tilt*2K/beta)."""
import os, glob, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.join(HERE, '..', '..')
DATA = os.path.join(REPO, 'data', 'mid180_size'); OUT = os.path.join(DATA, 'panel.parquet')


def _vm_rows(files):
    parts = []
    for f in files:
        d = pd.read_csv(f)
        if d.empty: continue
        t = pd.to_datetime(d.delivery_utc, utc=True)
        r = pd.DataFrame({'day': t.dt.strftime('%Y-%m-%d'), 'h': t.dt.hour, 'y': d['market.spread_eur_mwh'],
                          'solar_fc': [np.mean(json.loads(x)) for x in d['forecasts.solar.forecasters_mw']],
                          'wind_fc': [np.mean(json.loads(x)) for x in d['forecasts.wind.forecasters_mw']],
                          'n_act': d['team.net_energy_mwh']})
        parts.append(r)
    return pd.concat(parts, ignore_index=True)


def build():
    A = pd.read_parquet(os.path.join(REPO, 'data', 'lead180_reverse', 'allhours.parquet'))
    A = A[A.src != 'r3'].rename(columns={'spread': 'y'})[['day', 'h', 'y', 'solar_fc', 'wind_fc']]
    A['n_act'] = np.nan; A['src'] = 'allhours'
    R2 = _vm_rows(sorted(glob.glob('/tmp/sf_lufy/r2_*.csv'))); R2['src'] = 'r2vm'
    R3 = _vm_rows(sorted(glob.glob(os.path.join(DATA, 'r3_*.csv')))); R3['src'] = 'r3vm'
    P = pd.concat([A, R2, R3], ignore_index=True)
    P = P.dropna(subset=['y']).drop_duplicates(['day', 'h'], keep='last')
    # krejzac spreads for days not covered (no forecasts)
    have = set(P.day); extra = []
    for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
        j = json.load(open(f))
        if j['day'] in have or not j.get('complete') or len(j.get('hours') or []) != 24: continue
        for x in j['hours']:
            if x['spread_eur_mwh'] is None: continue
            extra.append(dict(day=j['day'], h=x['hour_utc'], y=x['spread_eur_mwh'], solar_fc=np.nan, wind_fc=np.nan,
                              n_act=x.get('our_net_mwh'), src='krejzac'))
    P = pd.concat([P, pd.DataFrame(extra)], ignore_index=True)
    # S_hat
    S, strat = {}, {}
    sf = pd.read_parquet(os.path.join(REPO, 'data', 'shat_full.parquet'))
    for t, s in zip(pd.to_datetime(sf.delivery_utc, utc=True), sf.s_final):
        S[(t.strftime('%Y-%m-%d'), t.hour)] = s
    for l in open(os.path.join(REPO, 'runs', 'live', 'shat_final.jsonl')):
        r = json.loads(l)
        if not r.get('aligned', True): continue
        for p, s in zip(r['products'], r['s_hat']):
            t = pd.Timestamp(p).tz_convert('UTC'); S[(t.strftime('%Y-%m-%d'), t.hour)] = s
        strat[r['day']] = r['strategy']
    P['s_logged'] = [S.get((d, h), np.nan) for d, h in zip(P.day, P.h)]
    P['strategy'] = P.day.map(strat)
    P['n_act'] = P.n_act.astype(float).fillna(0.0)
    P = P.sort_values(['day', 'h']).reset_index(drop=True)
    P.to_parquet(OUT); return P


def get():
    return pd.read_parquet(OUT) if os.path.exists(OUT) else build()


if __name__ == '__main__':
    P = build()
    P['per'] = np.where(P.day < '2025-01-01', 'hist', np.where(P.day < '2025-07-31', 'r1', np.where(P.day < '2026-11-23', 'r2', 'r3')))
    print(P.groupby(['per', 'src']).agg(days=('day', 'nunique'), lo=('day', 'min'), hi=('day', 'max'),
                                        s_cov=('s_logged', lambda x: x.notna().mean()), nact=('n_act', lambda x: (x != 0).mean())))
