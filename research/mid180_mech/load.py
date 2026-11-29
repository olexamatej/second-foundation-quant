"""Hourly panel for r2 (60 MW) + r3 (180 MW): spreads + driver components + field PnL (krejzac),
gate forecasts / DA view / realised (VM rounds/*/analysis CSVs), our gate S_hat, our actual net.
Cache: data/mid180_mech/panel.parquet. Read-only inputs, no network (fetching is done separately, see README)."""
import glob, json, os
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
DATA = os.path.join(REPO, 'data', 'mid180_mech')
OUT = os.path.join(DATA, 'panel.parquet')
R2, R3 = '2025-07-31', '2026-11-23'


def _vm():
    fs = sorted(glob.glob(os.path.join(DATA, 'r2_*.csv'))) + sorted(glob.glob(os.path.join(DATA, 'r3_*.csv')))
    df = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    df['t'] = pd.to_datetime(df.delivery_utc, utc=True)
    df = df.drop_duplicates('t', keep='last')
    out = pd.DataFrame({'day': df.t.dt.strftime('%Y-%m-%d'), 'h': df.t.dt.hour})
    for g in ('wind', 'solar', 'load'):
        F = np.array([json.loads(x) if isinstance(x, str) else [np.nan] * 4 for x in df[f'forecasts.{g}.forecasters_mw']], float)
        out[f'{g}_fc'] = F.mean(1)
        out[f'{g}_da'] = df[f'forecasts.{g}.da_view_mw'].values
        out[f'{g}_real'] = df[f'forecasts.{g}.realised_mw'].values
        out[f'{g}_ipm'] = df[f'forecasts.{g}.spread_per_mw_eur'].values
    out['th_ann'] = df['forecasts.thermal.announced_mw'].values
    out['th_av'] = df['forecasts.thermal.available_mw'].values
    out['da'] = df['market.day_ahead_price_eur_mwh'].values
    out['vol'] = df['market.day_ahead_volume_mw'].values
    out['q_us_vm'] = df['team.net_energy_mwh'].values
    return out


def _krejzac():
    hr, dr = [], []
    for f in sorted(glob.glob(os.path.join(REPO, 'data', 'krejzac', 'days', '*.json'))):
        d = json.load(open(f))
        if d['day'] < R2 or not d.get('complete') or len(d.get('hours') or []) != 24:
            continue
        if any(h.get('spread_eur_mwh') is None for h in d['hours']):
            continue
        for h in d['hours']:
            c = h.get('spread_components_eur_mwh') or {}
            hr.append(dict(day=d['day'], h=h['hour_utc'], y=h['spread_eur_mwh'], q_us=h.get('our_net_mwh'),
                           **{f'c_{k}': c.get(k) for k in ('wind', 'solar', 'load', 'thermal', 'residual')}))
        fb = d['benchmarks']['full_buy_eur']
        oth = [t for t in d['teams'] if not t.get('is_us')]
        dr.append(dict(day=d['day'], cap=d['cap_mw'] or (180.0 if d['day'] >= R3 else 60.0), n_teams=len(oth),
                       field_pnl=sum(t['pnl_eur'] for t in oth), full_buy=fb,
                       field_mw=sum((t.get('implied_avg_mw') or 0) for t in oth)))
    return pd.DataFrame(hr), pd.DataFrame(dr)


def _shat():
    S = {}
    for l in open(os.path.join(REPO, 'runs/live/v2rb_shat.jsonl')):
        r = json.loads(l); S[r['delivery_utc'][:13]] = r['s_hat']
    for l in open(os.path.join(REPO, 'runs/live/shat_final.jsonl')):
        r = json.loads(l)
        for p, s in zip(r['products'], r['s_hat']):
            S[p[:13].replace(' ', 'T')] = s
    return S


def build():
    H, D = _krejzac()
    V = _vm()
    P = H.merge(V, on=['day', 'h'], how='left').merge(D, on='day', how='left')
    S = _shat()
    P['s_hat'] = [S.get(f'{d}T{h:02d}') for d, h in zip(P.day, P.h)]
    P['s_hat'] = P.s_hat.astype(float)
    P['rnd'] = np.where(P.day >= R3, 'r3', 'r2')
    P = P.sort_values(['day', 'h']).reset_index(drop=True)
    P.to_parquet(OUT)
    return P


def get():
    return pd.read_parquet(OUT) if os.path.exists(OUT) else build()


if __name__ == '__main__':
    P = build()
    print(P.shape, P.day.min(), P.day.max())
    print(P.groupby('rnd').agg(days=('day', 'nunique'), shat=('s_hat', lambda x: x.notna().mean()),
                               fc=('solar_fc', lambda x: x.notna().mean()), comp=('c_residual', lambda x: x.notna().mean())))
    print('last day with s_hat', P[P.s_hat.notna()].day.max(), ' last with fc', P[P.solar_fc.notna()].day.max())
