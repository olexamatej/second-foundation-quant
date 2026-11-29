"""Regime map: history 2023-24 + live 2025. Writes data/regimes/regimes.parquet (daily labels).
Run: .venv/bin/python research/sf_re_re2/regimes.py
Gate-legal input for day D: spreads up to D-1 10:00 UTC (hour 10 inclusive start -> settled by 11:00)."""
import sys, json, glob
from pathlib import Path
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
from bot import features, _v2_core
C = 60.0
BLOCKS = {'night': range(0, 6), 'morning': range(6, 11), 'midday': range(11, 17), 'evening': range(17, 24)}

def hist_hourly():
    g = features.gate_frame(_v2_core._archive())
    h = pd.DataFrame({'s': g.spread_eur_mwh.values, 'hour': g.index.hour,
                      'day': g.index.tz_convert(None).normalize()})
    err = pd.DataFrame({'day': h.day, 'wind': (g.wind_mw - g.wind_da).values,
                        'solar': (g.solar_mw - g.solar_da).values, 'load': (g.demand_mw - g.load_da).values})
    # driver = largest mean |error| MW (load error enters with opposite sign but magnitude is what matters)
    drv = err.groupby('day')[['wind', 'solar', 'load']].apply(lambda d: d.abs().mean()).idxmax(axis=1)
    return h, drv

def live_hourly():
    rows = {}; comp = {}
    for f in sorted(glob.glob('/tmp/sfm/r_*.json')):
        for d in json.load(open(f))['days']:
            for r in d['rows']:
                if r.get('spread_eur_mwh') is None: continue
                t = pd.Timestamp(r['delivery_utc']).tz_convert(None)
                rows[t] = r['spread_eur_mwh']
                c = (r.get('oracle_result') or {}).get('components_eur') or {}
                comp[t] = {k: abs(c.get(k, 0)) for k in ('wind', 'solar', 'load')}
    for f in ['/tmp/sfm/pnl.jsonl', str(ROOT / 'runs/live/pnl.jsonl')]:
        for l in open(f):
            j = json.loads(l)
            for o in j['hours']:
                t = pd.Timestamp(j['day']) + pd.Timedelta(hours=int(o['hour']))
                if t not in rows and o.get('realised') is not None and o.get('da') is not None:
                    rows[t] = o['realised'] - o['da']
    s = pd.Series(rows).sort_index()
    h = pd.DataFrame({'s': s.values, 'hour': s.index.hour, 'day': s.index.normalize()})
    cd = pd.DataFrame(comp).T
    drv = cd.groupby(cd.index.normalize()).sum().idxmax(axis=1) if len(cd) else pd.Series(dtype=object)
    return h, drv

def daily(h, drv, src):
    p = h.pivot_table(index='day', columns='hour', values='s')
    d = pd.DataFrame(index=p.index)
    d['src'] = src; d['n_hours'] = p.notna().sum(1)
    d['mean'] = p.mean(1); d['sd'] = p.std(1)
    for b, hrs in BLOCKS.items(): d[b] = p[[c for c in hrs if c in p]].mean(1)
    sgn = np.sign(p.sub(0)); ds = np.sign(d['mean'])
    d['agree'] = (sgn.eq(ds, axis=0) & p.notna()).sum(1) / d.n_hours   # share of hours with day sign
    d['day_type'] = np.where(d.agree >= 0.75, 'trend', 'mixed')
    d['trend_dir'] = np.where(d.day_type == 'trend', np.where(ds > 0, 'long', 'short'), 'none')
    d['midday_sign'] = np.sign(d.midday)
    d['driver'] = drv.reindex(d.index)
    d['weekend'] = d.index.dayofweek >= 5
    d['season'] = d.index.month.map(lambda m: ['DJF', 'DJF', 'MAM', 'MAM', 'MAM', 'JJA', 'JJA', 'JJA', 'SON', 'SON', 'SON', 'DJF'][m - 1])
    # gate-legal x: mean of hours D-2 11..23 and D-1 00..10  (24 h ending at D-1 10:00)
    s = h.set_index(h.day + pd.to_timedelta(h.hour, 'h')).s.sort_index()
    full = s.reindex(pd.date_range(s.index.min().normalize(), s.index.max().normalize() + pd.Timedelta(hours=23), freq='h'))
    roll = full.rolling(24, min_periods=8).mean()
    d['x_gate'] = roll.reindex(d.index - pd.Timedelta(days=1) + pd.Timedelta(hours=10)).values
    d['m_gate'] = full.rolling(11, min_periods=4).mean().reindex(d.index - pd.Timedelta(days=1) + pd.Timedelta(hours=10)).values  # D-1 00..10
    # level regimes (calendar, ex-post): weekly / monthly block means
    wk = d.index.to_period('W'); mo = d.index.to_period('M')
    for b in ['mean', 'midday', 'morning', 'evening', 'night']:
        d[f'wk_{b}'] = d.groupby(wk)[b].transform('mean'); d[f'mo_{b}'] = d.groupby(mo)[b].transform('mean')
    d['level'] = pd.cut(d.wk_mean, [-1e9, -5, 5, 1e9], labels=['short', 'flat', 'long']).astype(str)
    d['vol'] = pd.qcut(d.sd.rank(method='first'), 3, labels=['lo', 'mid', 'hi']).astype(str)
    return d

if __name__ == '__main__':
    hh, hd = hist_hourly(); lh, ld = live_hourly()
    D = pd.concat([daily(hh, hd, 'hist'), daily(lh, ld, 'live')])
    out = ROOT / 'data/regimes'; out.mkdir(parents=True, exist_ok=True)
    D.to_parquet(out / 'regimes.parquet')
    print(D.groupby('src').agg(n=('mean', 'size'), first=('n_hours', lambda x: x.index.min()), last=('n_hours', lambda x: x.index.max()), full24=('n_hours', lambda x: (x == 24).sum())))
