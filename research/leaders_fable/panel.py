"""Shared panel for leaders_fable. Hour-grain wide frame + team day PnL."""
import numpy as np, pandas as pd
D = 'data/lead180_runaway/'
EQF, MEOW, US = 'Els Quantre Fantàstics', 'Meow', 'bahnaci.cz'

def load():
    h = pd.read_parquet(D + 'hours.parquet').sort_values(['day', 'hour']).reset_index(drop=True)
    f = pd.read_parquet(D + 'forecasts.parquet')
    for v in ['wind', 'solar', 'load']:
        g = f[f.variable == v]
        w = g.pivot_table(index=['day', 'hour'], columns='provider', values='forecast')
        w.columns = [f'{v}_p{c}' for c in w.columns]
        one = g.groupby(['day', 'hour'])[['da_view', 'actual', 'spread_per_mw']].first()
        one.columns = [f'{v}_view', f'{v}_act', f'{v}_beta']
        h = h.merge(w.reset_index(), on=['day', 'hour'], how='left').merge(one.reset_index(), on=['day', 'hour'], how='left')
        h[f'{v}_err'] = h[f'{v}_act'] - h[f'{v}_view']
        h[f'{v}_pm'] = h[[f'{v}_p{i}' for i in range(1, 5)]].mean(axis=1)
    r = pd.read_parquet(D + 'r3_analysis_raw.parquet')
    r['day'] = pd.to_datetime(r['delivery_utc'].str[:10]); r['hour'] = r['hour_utc'].astype(int)
    r = r.rename(columns={'forecasts.thermal.announced_mw': 'th_ann', 'forecasts.thermal.available_mw': 'th_av',
                          'market.day_ahead_volume_mw': 'da_vol', 'diagnostic_nowcast.spread_eur_mwh': 'nowcast',
                          'oracle.net_energy_mwh': 'oracle_q'})
    h = h.merge(r[['day', 'hour', 'th_ann', 'th_av', 'da_vol', 'nowcast', 'oracle_q']], on=['day', 'hour'], how='left')
    h['th_err'] = h.th_av - h.th_ann
    h['q0'] = h.our_net.fillna(0.0)
    t = pd.read_parquet(D + 'teams_day.parquet')
    P = t.pivot(index='day', columns='team', values='pnl')
    return h, P

def wide(h, col):
    return h.pivot(index='day', columns='hour', values=col)

def incr_table(h, delta, name, K=(0.0195, 0.03)):
    """delta: Series aligned to h (MW to add to our_net). Returns dict of stats per K."""
    q0 = h.q0.values; q1 = np.clip(q0 + np.asarray(delta, float), -180, 180); d = q1 - q0
    out = []
    for k in K:
        # own impact: extra MW moves DA by K*d against us on the WHOLE new position
        inc = d * h.spread.values - k * d * q1
        x = pd.Series(inc, index=h.day).groupby(level=0).sum()
        n = len(x); m = x.mean(); tt = m / (x.std(ddof=1) / np.sqrt(n))
        l60 = x.iloc[-60:]; ex5 = x.sort_values().iloc[:-5].mean()
        hh = n // 2
        out.append(dict(name=name, K=k, eur_d=m, t=tt, new60=l60.mean(), new60_t=l60.mean() / (l60.std(ddof=1) / np.sqrt(60)),
                        ex5=ex5, worst=x.min(), H1=x.iloc[:hh].mean(), H2=x.iloc[hh:].mean(),
                        run=x[x.index >= '2027-05-15'].mean(), mean_abs_d=np.abs(d).mean()))
    return pd.DataFrame(out), x
