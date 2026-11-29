"""H3: day-level panel (gate-legal) + daily residual of our Ŝ, history and live. Writes panel_{hist,live}.parquet.
Features per delivery day D (all known at D-1 12:00 gate):
  wind/solar (mean of 4 forecasters, day mean / installed), load (GW), thermal_announced (GW), net = load-wind-solar (GW),
  d_* = change vs D-1's own gate forecast, dow flags; history-only: gas/co2/coal quote change (trade<=D-2), unplanned
  thermal notice MW overlapping D published before the gate (and change vs D-1).
Target: res = mean_D(spread) - mean_D(Ŝ).
  .venv/bin/python -I research/sf60_h3/feat.py
"""
import glob, json, numpy as np, pandas as pd
H = 'data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
W = [f'wind_forecaster_{i}' for i in range(1, 5)]; S = [f'solar_forecaster_{i}' for i in range(1, 5)]
LD = [f'load_forecaster_{i}' for i in range(1, 5)]


def day_feats(o):
    o = o.copy(); o['day'] = o.index.floor('D')
    o['w'] = o[W].mean(1); o['s'] = o[S].mean(1); o['l'] = o[LD].mean(1)
    g = o.groupby('day')
    f = pd.DataFrame(index=g.size().index)
    f['wind'] = g.w.mean() / g.wind_installed_mw.mean()
    f['solar'] = g.s.mean() / g.solar_installed_mw.mean()
    f['load'] = g.l.mean() / 1e3
    f['therm'] = g.thermal_announced_mw.mean() / 1e3
    f['net'] = (g.l.mean() - g.w.mean() - g.s.mean()) / 1e3
    f['wdisp'] = o.groupby('day')[W].mean().std(1) / g.wind_installed_mw.mean()
    # change vs D-1 (D-1's outlook was itself published at D-2 gate: known)
    full = pd.date_range(f.index.min(), f.index.max(), freq='D', tz='UTC')
    f = f.reindex(full)
    for c in ('wind', 'solar', 'load', 'therm', 'net'):
        f['d_' + c] = f[c] - f[c].shift(1)
    dw = f.index.dayofweek
    f['sat'] = (dw == 5) * 1.0; f['sun'] = (dw == 6) * 1.0; f['mon'] = (dw == 0) * 1.0
    return f


def target(s, shat):
    df = pd.DataFrame({'spread': s, 's_hat': shat}).dropna()
    g = df.groupby(df.index.floor('D'))
    out = pd.DataFrame({'spread': g.spread.mean(), 's_hat': g.s_hat.mean(), 'n': g.size()})
    out['res'] = out.spread - out.s_hat
    return out[out.n >= 20]


def hist():
    o = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/outlook_hourly/*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').sort_index()
    f = day_feats(o)
    # commodities: price for delivery D quoted on trade date D-2 minus D-3 (conservative gate)
    c = pd.concat(pd.read_parquet(x) for x in glob.glob(f'{H}/commodity_quotes/*.parquet'))
    c['lag'] = (c.delivery_date - c.trade_date).dt.days
    for com in ('gas', 'co2', 'coal'):
        q = c[c.commodity == com]
        front = q[q.lag == 1].set_index('trade_date').price.sort_index()  # next-day quote per trade date
        front = front[~front.index.duplicated()].reindex(f.index)
        f['p_' + com] = front.shift(2); f['dp_' + com] = front.shift(2) - front.shift(3)
    # thermal notices: unplanned (all published notices), latest version published <= gate of D, MW overlapping D
    t = pd.concat(pd.read_parquet(x) for x in glob.glob(f'{H}/thermal_notices/*.parquet'))
    mw = []
    for d in f.index:
        gate = d - pd.Timedelta(hours=12)
        k = t[t.published_utc <= gate].sort_values('version').drop_duplicates('event_id', keep='last')
        st, en = d, d + pd.Timedelta(days=1)
        ov = ((k.end_utc.clip(upper=en) - k.start_utc.clip(lower=st)).dt.total_seconds().clip(lower=0) / 86400.0)
        mw.append((ov * k.unavailable_mw).sum() / 1e3)
    f['notice'] = mw; f['d_notice'] = f.notice - f.notice.shift(1)
    p = pd.concat(pd.read_parquet(x) for x in glob.glob(f'{H}/prices_hourly/*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc')
    sc = [x for x in p.columns if 'spread' in x]
    s = p[sc[0]] if sc else p[[x for x in p.columns if 'settle' in x or 'realis' in x][0]] - p[[x for x in p.columns if 'day_ahead' in x][0]]
    r = pd.concat(pd.read_parquet(x) for x in glob.glob('runs/research/sizing/rec_*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').s_hat
    return f.join(target(s, r), how='left')


def live():
    o, s = {}, {}
    for fn in sorted(glob.glob('/tmp/sfrefit/rd_*.json')):
        d = json.load(open(fn))
        for r in d['outlook']:
            o[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = {k: r[k] for k in W + S + LD + ['wind_installed_mw', 'solar_installed_mw', 'thermal_announced_mw']}
        for r in d['market']:
            if r['realised_available']: s[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['spread_eur_mwh']
    lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
    shat = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
    f = day_feats(pd.DataFrame(o).T.astype(float).sort_index())
    return f.join(target(pd.Series(s).sort_index(), shat), how='left')


if __name__ == '__main__':
    ph = hist(); ph.to_parquet('research/sf60_h3/panel_hist.parquet')
    pl = live(); pl.to_parquet('research/sf60_h3/panel_live.parquet')
    for n, p in (('hist', ph), ('live', pl)):
        q = p.dropna(subset=['res']); print(n, len(q), q.index.min().date(), q.index.max().date(),
              'sign-hit mean Ŝ vs mean spread', round((np.sign(q.s_hat) == np.sign(q.spread)).mean(), 3))
        for c in [x for x in p.columns if x not in ('spread', 's_hat', 'n', 'res')]:
            z = q[[c, 'res', 'spread']].dropna()
            if len(z) > 30: print(f'  {c:9s} corr(res) {z[c].corr(z.res):+.3f} corr(spread) {z[c].corr(z.spread):+.3f} n{len(z)}')
