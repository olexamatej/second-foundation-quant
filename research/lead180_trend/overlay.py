"""C. Proxy-test gate-legal trend/regime overlays on our book.
Overlay o_D MW flat over all 24 h, decided at gate from signals.py columns.
Linear proxy with own impact: dPnL_h = o*y_h - K*o*(n_h + o), n_h = our logged hourly net (krejzac our_net,
0 if flat / archive).  Combined position clipped to cap.  K = 0.0195 EUR/MWh/MW (stated own impact at 180 MW;
crowd response to our extra MW NOT modelled)."""
import numpy as np, pandas as pd, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(ROOT, 'data', 'lead180_trend')
import glob
K = 0.0195
d = pd.read_parquet(f'{D}/daily.parquet').set_index('day')
# hourly table: archive + live, with our net
x = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f'{ROOT}/data/history/*/prices_hourly/*.parquet'))])
hh = pd.DataFrame(dict(day=x.delivery_utc.dt.strftime('%Y-%m-%d').values, hour=x.delivery_utc.dt.hour.values,
                       y=x.spread_eur_mwh.values, n=0.0))
lv = pd.read_parquet(f'{D}/hours.parquet')
lv = pd.DataFrame(dict(day=lv.day, hour=lv.hour, y=lv.spread, n=lv.our_net.fillna(0.0)))
H = pd.concat([hh, lv], ignore_index=True)
H['cap'] = H.day.map(d.cap); H['era'] = H.day.map(d.era)
H.loc[H.era == 'hist', 'cap'] = 60.0   # archive proxy evaluated at 60 MW scale
# our r3 day pnl check: sum n*y vs krejzac our pnl
chk = H[H.era == 'r3/180'].assign(p=lambda q: q.n * q.y).groupby('day').p.sum()
dd = pd.read_parquet(f'{D}/days.parquet').set_index('day')
print('check: our r3 sum n*y =', round(chk.sum() / 1e3), 'k vs krejzac our =', round(dd.loc[chk.index, 'our'].sum() / 1e3), 'k')

def sd_lag(s, w=60):
    return s.shift(1).rolling(w, min_periods=20).std()   # scale from past signal values only

C = {}
C['static_short'] = lambda: pd.Series(-1.0, index=d.index)
C['static_long'] = lambda: pd.Series(1.0, index=d.index)
for s in ['mom2', 'mom7', 'mom14', 'mom30', 'da_chg', 'da_dev', 'seas_mon', 'fld7']:
    C[f'{s}_lin'] = (lambda s=s: (d[s] / sd_lag(d[s])).clip(-1, 1))
    C[f'{s}_sign'] = (lambda s=s: np.sign(d[s]))
C['da_dev_rev_lin'] = lambda: -(d['da_dev'] / sd_lag(d['da_dev'])).clip(-1, 1)

def run(name, frac):
    """frac in [-1,1] -> o = frac * M, M = cap/6 (10 MW @60, 30 MW @180)."""
    f = frac().reindex(d.index).fillna(0.0)
    q = H.copy(); q['f'] = q.day.map(f)
    M = q.cap / 6.0
    o = q.f * M
    o = np.clip(q.n + o, -q.cap, q.cap) - q.n
    q['dp'] = o * q.y - K * o * (q.n + o)
    return q.groupby('day').agg(dp=('dp', 'sum'), era=('era', 'first'))

def stats(s):
    s = s.dropna(); n = len(s)
    if n < 5: return dict(n=n)
    ex5 = s.sort_values().iloc[:-5].sum()
    return dict(n=n, mean=s.mean(), t=s.mean() / s.std(ddof=1) * np.sqrt(n), ex5=ex5)

rows, monthly = [], {}
for name, fn in C.items():
    r = run(name, fn)
    r['m'] = r.index.str[:7]
    row = dict(cand=name)
    for era in ['hist', 'r1/20', 'r2/60', 'r3/180']:
        s = stats(r[r.era == era].dp)
        row[f'{era}_mean'] = s.get('mean'); row[f'{era}_t'] = s.get('t'); row[f'{era}_ex5'] = s.get('ex5')
    r3 = r[r.era == 'r3/180']
    row['r3_months_pos'] = f"{(r3.groupby('m').dp.sum() > 0).sum()}/{r3.m.nunique()}"
    rh = r[r.era == 'hist']
    row['hist_months_pos'] = f"{(rh.groupby('m').dp.sum() > 0).sum()}/{rh.m.nunique()}"
    rows.append(row)
    monthly[name] = r[r.era.isin(['r2/60', 'r3/180'])].groupby('m').dp.mean()
R = pd.DataFrame(rows).set_index('cand')
pd.set_option('display.width', 260); pd.set_option('display.max_columns', 40)
print('\nOverlay proxy dPnL EUR/day (hist at 60 MW scale, M=10 MW; r1/r2 M=cap/6; r3 M=30 MW). ex5 = sum excl. best 5 days')
print(R.round(2).to_string())
print('\nmonthly mean dPnL EUR/d (r2+r3):')
print(pd.DataFrame(monthly).round(0).to_string())
R.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'overlay_results.csv'))
