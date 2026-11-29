"""B. Gate-legal trend / regime signals for the daily mean spread y_D (24h, realised-DA).
Gate D-1 12:00 UTC. Legal inputs: realised spreads of days <= D-2, DA prices of days <= D-1,
krejzac team data of days <= D-2, calendar. Seasonal/weekday tables are fit on 2023-24 archive only."""
import numpy as np, pandas as pd, glob, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, 'data', 'lead180_trend')

def daily():
    x = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f'{ROOT}/data/history/*/prices_hourly/*.parquet'))])
    x['day'] = x.delivery_utc.dt.strftime('%Y-%m-%d')
    hist = x.groupby('day').agg(y=('spread_eur_mwh', 'mean'), da=('day_ahead_price_eur_mwh', 'mean')).reset_index()
    hist['cap'] = 0.0
    h = pd.read_parquet(f'{D}/hours.parquet')
    live = h.groupby('day').agg(y=('spread', 'mean'), da=('da', 'mean'), cap=('cap', 'first')).reset_index()
    t = pd.read_parquet(f'{D}/teams.parquet')
    fld = t[t.team != 'bahnaci.cz'].groupby('day').mw.apply(lambda s: s.sum() if s.notna().mean() > 0.8 else np.nan)
    live['field_mw'] = live.day.map(fld)
    d = pd.concat([hist, live], ignore_index=True).sort_values('day').reset_index(drop=True)
    d['date'] = pd.to_datetime(d.day)
    assert d.date.diff().dropna().dt.days.eq(1).all(), 'gap in daily series'
    d['era'] = np.select([d.cap == 0, d.cap == 20, d.cap == 60, d.cap == 180], ['hist', 'r1/20', 'r2/60', 'r3/180'], 'na')
    d['m'] = d.day.str[:7]; d['mon'] = d.date.dt.month; d['wd'] = d.date.dt.weekday
    # --- gate-legal signals ---
    y2 = d.y.shift(2)                                    # realised spread of D-2
    d['mom2'] = y2
    for k in (3, 7, 14, 30):
        d[f'mom{k}'] = y2.rolling(k, min_periods=k).mean()   # mean spread of D-2 .. D-1-k
    d['da_chg'] = d.da.shift(1) - d.da.shift(2)          # DA level change, D-1 vs D-2 (both published before gate)
    d['da_dev'] = d.da.shift(1) - d.da.shift(2).rolling(30).mean()
    d['fld7'] = d.field_mw.shift(2).rolling(7, min_periods=2).mean()   # krejzac field net, lag>=2
    hi = d[d.era == 'hist']
    d['seas_mon'] = d.mon.map(hi.groupby('mon').y.mean())  # archive-only month-of-year table
    d['seas_wd'] = d.wd.map(hi.groupby('wd').y.mean())     # archive-only weekday table
    return d

if __name__ == '__main__':
    d = daily(); d.to_parquet(f'{D}/daily.parquet')
    sig = ['mom2', 'mom3', 'mom7', 'mom14', 'mom30', 'da_chg', 'da_dev', 'seas_mon', 'seas_wd', 'fld7']
    def tcorr(a, b):
        m = a.notna() & b.notna(); n = m.sum()
        if n < 10: return np.nan, n
        r = np.corrcoef(a[m], b[m])[0, 1]; return r, n
    print('corr(signal, y_D) [t ~ r*sqrt(n)] by era; hist split by year')
    d['grp'] = np.where(d.era == 'hist', 'hist' + d.day.str[:4], d.era)
    rows = []
    for g, e in d.groupby('grp', sort=False):
        r = dict(grp=g, n=len(e), ymean=e.y.mean(), ysd=e.y.std(), ac1=e.y.autocorr(1), ac2=e.y.autocorr(2))
        for s in sig:
            c, n = tcorr(e[s], e.y); r[s] = c; r[s + '_t'] = c * np.sqrt(n) if n else np.nan
        rows.append(r)
    R = pd.DataFrame(rows).set_index('grp')
    pd.set_option('display.width', 250)
    print(R[['n', 'ymean', 'ysd', 'ac1', 'ac2']].round(2).to_string())
    print(R[[s for s in sig]].round(3).to_string())
    print(R[[s + '_t' for s in sig]].round(2).to_string())
    print('\nmonth-of-year mean y: archive 2023, 2024, live 2025-26, 2026-27 (r3)')
    d['season'] = d.date.dt.year.where(d.mon >= 7, d.date.dt.year - 1)
    print(d[d.mon.isin([11, 12, 1, 2, 3])].pivot_table(index='season', columns='mon', values='y', aggfunc='mean').round(2).to_string())
    print('\nweekday mean y by era')
    print(d.pivot_table(index='era', columns='wd', values='y', aggfunc='mean').round(2).to_string())
