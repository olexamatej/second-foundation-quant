"""H1: provider forecast-error persistence (wind, load, solar) and an Ŝ overlay. Gate-legal: for day D, actuals known
through D-1 10:00 UTC (hour ending 11:00). Hourly panel, history (prices_hourly + rec_*.parquet Ŝ) and live (/tmp/sfrefit rd_*.json
+ /tmp/sfa4_shat.jsonl logged Ŝ). PnL = live proxy q = sgn·min(60,|Ŝ|/0.039), pnl = q·spread − 0.02q² (as sf60_a4/live_proxy.py).
  .venv/bin/python -I research/sf60_h1/h1.py
"""
import glob, json, numpy as np, pandas as pd
H = 'data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
V = {'wind': ('wind_forecaster', 'wind_mw'), 'load': ('load_forecaster', 'demand_mw'), 'solar': ('solar_forecaster', 'solar_mw')}

def hist():
    p = pd.concat(pd.read_parquet(f) for f in sorted(glob.glob(f'{H}/prices_hourly/*.parquet'))).drop_duplicates('delivery_utc').set_index('delivery_utc')
    r = pd.concat(pd.read_parquet(f) for f in glob.glob('runs/research/sizing/rec_*.parquet')).drop_duplicates('delivery_utc').set_index('delivery_utc').s_hat
    df = pd.DataFrame({'spread': p.spread_eur_mwh, 's_hat': r.reindex(p.index)})
    for v, (fc, a) in V.items():
        df[f'fc_{v}'] = p[[f'{fc}_{i}' for i in range(1, 5)]].mean(1); df[f'act_{v}'] = p[a]
    return df

def live():
    o, b, s = {}, {}, {}
    for f in sorted(glob.glob('/tmp/sfrefit/rd_*.json')):
        d = json.load(open(f))
        for r in d['outlook']: o[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r
        for r in d['realised_fundamentals']:
            if r['realised_available']: b[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r
        for r in d['market']:
            if r['realised_available']: s[pd.Timestamp(r['delivery_start']).tz_convert('UTC')] = r['spread_eur_mwh']
    O = pd.DataFrame(o).T; B = pd.DataFrame(b).T
    lg = pd.DataFrame([json.loads(l) for l in open('/tmp/sfa4_shat.jsonl')]); lg['t'] = pd.to_datetime(lg.delivery_utc, utc=True)
    S = lg.drop_duplicates('t', keep='last').set_index('t').s_hat
    df = pd.DataFrame({'spread': pd.Series(s)}).sort_index(); df['s_hat'] = S.reindex(df.index)
    for v, (fc, a) in V.items():
        df[f'fc_{v}'] = O[[f'{fc}_{i}' for i in range(1, 5)]].astype(float).mean(1).reindex(df.index)
        df[f'act_{v}'] = B[a].astype(float).reindex(df.index)
    return df

def feats(df):
    """Per (D,h): e = act − fc (GW). Gate-legal predictors: m1 = mean e over D-1 00..10, L2 = e(D-2,h), ew = EWMA(hl 3 d) of e(.,h) from D-2 back,
    l1 = e(D-1,h) if h<=10 else e(D-2,h)."""
    df = df.copy(); df['day'] = df.index.floor('D'); df['h'] = df.index.hour
    for v in V:
        e = (df[f'act_{v}'] - df[f'fc_{v}']) / 1e3; df[f'e_{v}'] = e
        W = e.groupby([df.day, df.h]).mean().unstack()           # day x hour
        W = W.asfreq('D')
        L2 = W.shift(2); L1 = W.shift(1)
        ew = W.shift(2).ewm(halflife=3, min_periods=2).mean()
        m1 = W.loc[:, 0:10].mean(1).shift(1)
        l1 = L2.copy(); l1.loc[:, 0:10] = L1.loc[:, 0:10]
        for nm, M in (('L2', L2), ('ew', ew), ('l1', l1)):
            st = M.stack(); st.index.names = ['day', 'h']
            df[f'{nm}_{v}'] = st.reindex(pd.MultiIndex.from_arrays([df.day, df.h])).to_numpy()
        df[f'm1_{v}'] = m1.reindex(df.day).to_numpy()
    df['res'] = df.spread - df.s_hat
    return df

def pnl(s, sp, day):
    q = np.sign(s) * np.minimum(60, np.abs(s) / 0.039); return (q * sp - 0.02 * q * q).groupby(day).sum()

def stat(d):
    d = d.dropna(); return f'Δ {d.sum()/1e3:+7.1f}k t {d.mean()/(d.std()/np.sqrt(len(d))):+.2f} ex5 {d.sort_values().iloc[:-5].sum()/1e3:+7.1f}k n{len(d)}'

def hit(s, sp, day):
    hr = (np.sign(s) == np.sign(sp)).mean(); ds, dp = s.groupby(day).mean(), sp.groupby(day).mean()
    return f'corr_h {s.corr(sp):+.3f} hit_h {hr:.3f} corr_d {ds.corr(dp):+.3f} hit_d {(np.sign(ds)==np.sign(dp)).mean():.3f}'

if __name__ == '__main__':
    Hd = feats(hist()).dropna(subset=['s_hat', 'spread']); Ld = feats(live()).dropna(subset=['s_hat', 'spread'])
    P = ['m1', 'L2', 'ew', 'l1']
    for nm, D in (('HIST', Hd), ('LIVE', Ld)):
        print(f'== {nm} {D.day.min().date()}..{D.day.max().date()} days {D.day.nunique()}')
        for v in V:
            line = ' '.join(f'{p}:{D[f"e_{v}"].corr(D[f"{p}_{v}"]):+.2f}' for p in P)
            print(f'  persist e_{v:5s} {line} | corr(res,e_act) {D.res.corr(D[f"e_{v}"]):+.3f} corr(spread,e_act) {D.spread.corr(D[f"e_{v}"]):+.3f}')
        for v in V:
            print(f'  corr(res, pred) {v:5s} ' + ' '.join(f'{p}:{D.res.corr(D[f"{p}_{v}"]):+.3f}' for p in P))
    # Overlay: res ~ b·X, X = all gate-legal predictors. History cross-fit by year; live uses full-history fit.
    X = [f'{p}_{v}' for p in P for v in V]
    def fit(D):
        q = D[X + ['res']].dropna(); b, *_ = np.linalg.lstsq(np.c_[q[X].to_numpy(), np.ones(len(q))], q.res.to_numpy(), rcond=None); return b
    def pred(D, b): return np.c_[D[X].fillna(0).to_numpy(), np.ones(len(D))] @ b - b[-1]   # no intercept shift (level corrections already failed)
    y = Hd.index.year; ov = pd.Series(0.0, index=Hd.index)
    for yr in (2023, 2024):
        b = fit(Hd[y != yr]); ov[y == yr] = pred(Hd[y == yr], b)
    bH = fit(Hd); print('full-hist coefs', dict(zip(X, np.round(bH[:-1], 2))))
    ovL = pd.Series(pred(Ld, bH), index=Ld.index)
    # also live rolling refit: fit on history + live days before month M
    ovR = pd.Series(0.0, index=Ld.index); mo = Ld.index.to_period('M')
    for m in mo.unique():
        b = fit(pd.concat([Hd, Ld[mo < m]])); ovR[mo == m] = pred(Ld[mo == m], b)
    for nm, D, o in (('HIST xfit', Hd, ov), ('LIVE histfit', Ld, ovL), ('LIVE rollfit', Ld, ovR)):
        B = pnl(D.s_hat, D.spread, D.day)
        print(f'-- {nm}: base {B.sum()/1e3:.0f}k | base {hit(D.s_hat, D.spread, D.day)}')
        for k in (0.5, 1.0, 2.0):
            s2 = D.s_hat + k * o
            dd = pnl(s2, D.spread, D.day) - B
            jl = D.day >= pd.Timestamp('2025-07-01', tz='UTC')
            extra = f' | Jul+ {stat(dd[dd.index >= pd.Timestamp("2025-07-01", tz="UTC")])}' if nm.startswith('LIVE') else ''
            print(f'   k{k}: {hit(s2, D.spread, D.day)} | {stat(dd)}{extra}')
