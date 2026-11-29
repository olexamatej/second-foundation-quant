"""Compare competitor interval PnL with naive proxy strategies computed on live spreads (20 MW limit era)."""
import json, pandas as pd, numpy as np
exec(open('research/edge/q1_leaderboard.py').read().split("print('--- intervals')")[0].replace('print(','(lambda *a,**k:None)('))
hrs['t']=hrs.delivery_start.dt.tz_localize(None)
hrs['hour']=hrs.t.dt.hour
# hist hourly mean spread 2024 as naive prior
import glob
ph=pd.read_parquet(glob.glob('data/history/*/prices_hourly*')[0]) if glob.glob('data/history/*/prices_hourly*') else None
X=hrs[['t','hour','spread','day_ahead_price_eur_mwh','own_net']].copy()
L=20; K=0.0195+0.0087
X['always_buy']=L*(X.spread-K*L)
X['perfect']=L*(X.spread.abs()-K*L)
if ph is not None:
    ph['delivery_utc']=pd.to_datetime(ph['delivery_utc'] if 'delivery_utc' in ph else ph['delivery_start'])
    prof=ph[ph.delivery_utc.dt.year==2024].groupby(ph.delivery_utc.dt.hour)['spread_eur_mwh'].mean()
    X['hour_prof']=L*(np.sign(X.hour.map(prof))*X.spread-K*L)
# lag-1 day sign of same hour (regime follower) and lag-1 day mean sign
X['day']=X.t.dt.normalize()
dm=X.groupby('day').spread.mean()
X['lag1day']=L*(np.sign(X.day.map(dm.shift(1)))*X.spread-K*L)
X['ours']=X.t.map(hp.set_index('t').pnl)
cols=[c for c in ['ours','always_buy','hour_prof','lag1day','perfect'] if c in X]
rows=[]
for p,c in zip(lb[:-1],lb[1:]):
    a,b=pd.Timestamp(p['as_of'][:19]),pd.Timestamp(c['as_of'][:19])
    seg=X[(X.t>=a)&(X.t<b)]
    P={t[1]:t[2] for t in p['top5']};C={t[1]:t[2] for t in c['top5']}
    r={'to':str(b)[:10],'cover':len(seg)}
    for t in ['Mixstars','Pastikari','gex']: r[t[:4]]=round(C[t]-P[t]) if t in P and t in C else np.nan
    for k in cols: r[k]=round(seg[k].sum())
    rows.append(r)
T=pd.DataFrame(rows); pd.set_option('display.width',250); print(T.to_string())
for t in ['Mixs','Past','gex']:
    m=T[t].notna()&(T.cover>=40)
    print(t, {k: round(np.corrcoef(T.loc[m,t],T.loc[m,k])[0,1],2) for k in cols}, 'n',m.sum())
print(ph.columns.tolist()[:12] if ph is not None else 'no hist')
