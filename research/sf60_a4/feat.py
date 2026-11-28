"""A4: gate-legal midday (08-14 UTC) solar features + residual of our Ŝ, history and live. Writes panel parquet."""
import glob, json, numpy as np, pandas as pd
H = 'data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
F = [f'solar_forecaster_{i}' for i in range(1, 5)]
MID = range(8, 15)

def hist():
    o = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/outlook_hourly/*.parquet'))
    b = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/base_truth_15m/*.parquet'))
    b = b.set_index('delivery_utc').solar_mw.resample('1h').mean()
    p = pd.concat(pd.read_parquet(f) for f in glob.glob(f'{H}/prices_hourly/*.parquet'))
    sp = (p.set_index('delivery_utc'))
    spc = [c for c in sp.columns if 'spread' in c]
    if spc: s = sp[spc[0]]
    else:
        s = sp[[c for c in sp.columns if 'settle' in c or 'realis' in c][0]] - sp[[c for c in sp.columns if 'day_ahead' in c][0]]
    r = pd.concat(pd.read_parquet(f) for f in glob.glob('runs/research/sizing/rec_*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').s_hat
    o = o.drop_duplicates('delivery_utc').set_index('delivery_utc')
    return o[F + ['solar_installed_mw']], b.rename('solar_act'), s.rename('spread'), r

def live():
    o, b, s = {}, {}, {}
    for f in sorted(glob.glob('/tmp/sfrefit/rd_*.json')):
        d = json.load(open(f))
        for r in d['outlook']: o[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = {k: r[k] for k in F + ['solar_installed_mw']}
        for r in d['realised_fundamentals']:
            if r['realised_available']: b[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['solar_mw']
        for r in d['market']:
            if r['realised_available']: s[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['spread_eur_mwh']
    lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
    r = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
    return pd.DataFrame(o).T.astype(float).sort_index(), pd.Series(b, name='solar_act').sort_index(), pd.Series(s, name='spread').sort_index(), r

def panel(o, act, s, shat):
    df = o.join(act, how='left').join(s, how='left').join(shat.rename('s_hat'), how='left')
    df['day'] = df.index.floor('D'); df['h'] = df.index.hour
    m = df[df.h.isin(MID)]
    g = m.groupby('day')
    inst = g.solar_installed_mw.mean()
    fc = g[F].mean()                      # per-forecaster midday mean
    act_d = g.solar_act.mean()
    out = pd.DataFrame(index=fc.index)
    out['lvl'] = fc.mean(1) / inst
    out['disp'] = fc.std(1) / inst
    out['spread'] = g.spread.mean(); out['s_hat'] = g.s_hat.mean(); out['res'] = out.spread - out.s_hat
    err = fc.sub(act_d, axis=0)           # fc_i - actual (D's midday), known after D
    # gate for D is D-1 12:00: full midday actuals known through D-2; D-1 08..11 known too (morning err)
    e2 = err.shift(2)
    for N in (7, 14):
        b = e2.rolling(N, min_periods=3).mean()
        corr = fc - b.values               # bias-corrected per forecaster
        out[f'short{N}'] = (fc.mean(1) - corr.mean(1)) / inst   # = mean trailing bias; >0 means fcs over -> shortfall
        mae = e2.abs().rolling(N, min_periods=3).mean()
        best = mae.values.argmin(1) if mae.notna().all(1).any() else None
        bestfc = np.where(mae.notna().all(1), fc.values[np.arange(len(fc)), np.nan_to_num(mae.values, nan=1e9).argmin(1)], np.nan)
        out[f'best{N}'] = (fc.mean(1) - bestfc) / inst
    mo = df[df.h.isin([8, 9, 10])].groupby('day')
    me = (mo[F].mean().mean(1) - mo.solar_act.mean()) / mo.solar_installed_mw.mean()
    out['morn_err1'] = me.shift(1)        # D-1 08..10 forecast-actual (known by 11:00 D-1)
    out['res_lag'] = out.res.shift(2)
    out['doy'] = out.index.dayofyear
    return out

if __name__ == '__main__':
    ph = pd.read_parquet('research/sf60_a4/panel_hist.parquet')
    pl = panel(*live()); pl.to_parquet('research/sf60_a4/panel_live.parquet')
    for n, p in (('hist', ph), ('live', pl)):
        p = p.dropna(subset=['res'])
        print(n, len(p), p.index.min().date(), p.index.max().date())
        for c in ['lvl', 'disp', 'short7', 'short14', 'best7', 'best14', 'morn_err1', 'res_lag']:
            q = p[[c, 'res', 'spread']].dropna()
            print(f'  {c:10s} corr(res) {q[c].corr(q.res):+.3f}  corr(spread) {q[c].corr(q.spread):+.3f} n{len(q)}')
