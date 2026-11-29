import glob,numpy as np,pandas as pd
from scipy import stats as ss
fs=sorted(glob.glob('data/history/*/prices_hourly/*.parquet'))
a=pd.concat([pd.read_parquet(f) for f in fs]); a['t']=pd.to_datetime(a.delivery_utc,utc=True)
a=a.drop_duplicates('t'); a['day']=a.t.dt.strftime('%Y-%m-%d')
A=a.groupby('day').spread_eur_mwh.agg(['mean','count']); A=A[A['count']==24]['mean']
H=pd.read_parquet('/tmp/sf_asym/kz_hours.parquet'); D=pd.read_parquet('/tmp/sf_asym/kz_days.parquet').set_index('day')
K=H.groupby('day').y.mean()
ser=pd.concat([A,K[~K.index.isin(A.index)]]).sort_index()
E=[('arch23','2023','2024'),('arch24','2024','2025'),('r1','2025-01-01','2025-07-31'),('r2','2025-07-31','2026-11-23'),('r3','2026-11-23','2027-04-05'),('r3 04-05..07-30','2027-04-05','2027-07-31'),('r3 Aug-Sep','2027-07-31','2099')]
print('daily mean spread (24h), by era: n mean sd skew  p5 p95  share<-16 share>19  mean|y| of tails (neg/pos)')
for n,a_,b_ in E:
    x=ser[(ser.index>=a_)&(ser.index<b_)]
    print(f'{n:16s} n{len(x):4d} mean{x.mean():+6.1f} sd{x.std():5.1f} skew{ss.skew(x):+5.2f} kurt{ss.kurtosis(x):+5.1f} p5{x.quantile(.05):+6.1f} p95{x.quantile(.95):+6.1f} '
          f'neg-tail mean{x[x<x.quantile(.1)].mean():+6.1f} pos-tail mean{x[x>x.quantile(.9)].mean():+6.1f}')
# our realised book (krejzac our_net_mwh) day-mean component, by sign of qbar
H['qbar']=H.groupby('day').q.transform('mean'); H['ybar']=H.groupby('day').y.transform('mean')
g=H.groupby('day').apply(lambda d: pd.Series(dict(qbar=d.q.mean(),ybar=d.y.mean(),dm=24*d.q.mean()*d.y.mean(),intra=((d.q-d.q.mean())*(d.y-d.y.mean())).sum(),pnl=d.pnl.sum())))
g=g.join(D[['regime','cap']])
for n,a_,b_ in E[2:]:
    x=g[(g.index>=a_)&(g.index<b_)]
    if not len(x): continue
    print(f'\n== {n}  n{len(x)} cap {x.cap.median():.0f}  mean qbar {x.qbar.mean():+.1f} MW  share long {np.mean(x.qbar>0):.2f}  corr(qbar,ybar) {np.corrcoef(x.qbar,x.ybar)[0,1]:+.2f}')
    for lab,m in [('qbar>0',x.qbar>0),('qbar<0',x.qbar<=0)]:
        s=x[m]
        print(f'  {lab}: n{m.sum():3d} pnl{s.pnl.mean():+8,.0f} daymean-comp{s.dm.mean():+8,.0f} intra{s.intra.mean():+8,.0f} |qbar|{s.qbar.abs().mean():5.1f}  ybar{s.ybar.mean():+6.1f} hit{np.mean(np.sign(s.qbar)==np.sign(s.ybar)):.2f} skew(dm){ss.skew(s.dm):+.2f} worst dm{s.dm.min():+8,.0f} best{s.dm.max():+8,.0f}')
    for r in ['one_sided_sell','one_sided_buy','mixed']:
        s=x[x.regime==r]
        print(f'  {r:15s} n{len(s):3d} pnl{s.pnl.mean():+8,.0f} dm{s.dm.mean():+8,.0f} intra{s.intra.mean():+8,.0f} qbar{s.qbar.mean():+6.1f} long-share{np.mean(s.qbar>0):.2f}')
g.to_parquet('/tmp/sf_asym/g.parquet')
