import glob,sys
import numpy as np, pandas as pd
R='/home/dev/projects/personal/second-foundation-quant/'
f=sorted(glob.glob(R+'data/history/*/prices_hourly/*.parquet'))
d=pd.concat([pd.read_parquet(x) for x in f])
d['t']=pd.to_datetime(d.delivery_utc,utc=True); d['spread']=d.realised_price_eur_mwh-d.day_ahead_price_eur_mwh
d=d.dropna(subset=['spread'])
d['h']=d.t.dt.hour; d['dow']=d.t.dt.dayofweek; d['date']=d.t.dt.tz_localize(None).dt.normalize()
hol=pd.to_datetime(['2023-01-01','2023-04-07','2023-04-10','2023-05-01','2023-05-08','2023-07-05','2023-07-06','2023-09-28','2023-10-28','2023-11-17','2023-12-24','2023-12-25','2023-12-26',
 '2024-01-01','2024-03-29','2024-04-01','2024-05-01','2024-05-08','2024-07-05','2024-07-06','2024-09-28','2024-10-28','2024-11-17','2024-12-24','2024-12-25','2024-12-26'])
d['cls']=np.where(d.date.isin(hol),'hol',np.where(d.dow>=5,'wkend','wkday'))
def tstat(x): return x.mean()/(x.std()/np.sqrt(len(x)))
print('demand by dow (MW):', d.groupby('dow').demand_mw.mean().round(0).tolist() if 'demand_mw' in d else d.columns.tolist())
print('DA price by dow:', d.groupby('dow').day_ahead_price_eur_mwh.mean().round(1).tolist())
print('demand h7 by cls', d[d.h==7].groupby('cls').demand_mw.mean().round(0).to_dict())
g=d.groupby(['cls','h']).spread.agg(['mean','count',tstat]).round(2)
print(g.unstack(0).loc[[0,3,5,6,7,8,12,16,20]])
# focus 06-07
x=d[d.h.isin([6,7])]
print('h6-7 by cls', x.groupby('cls').spread.agg(['mean','std','count',tstat]).round(2))
print('h6-7 by dow', x.groupby('dow').spread.agg(['mean','count',tstat]).round(2))
# winter (Nov-Feb) vs rest, h6-7
x=x.assign(m=x.t.dt.month)
print('h6-7 by month', x.groupby('m').spread.mean().round(1).to_dict())
print('h6-7 by year-month', x.groupby(x.t.dt.strftime('%Y-%m')).spread.mean().round(1).to_dict())
# 60d before 2025-01-01 by hour, wkday vs wkend
w=d[d.t>=pd.Timestamp('2024-11-01',tz='UTC')]
print('last 61d h6-7 by cls', w[w.h.isin([6,7])].groupby('cls').spread.agg(['mean','count',tstat]).round(2))
# daily regime persistence
dm=d.groupby('date').spread.mean()
print('daily mean spread autocorr lag1', round(dm.autocorr(1),3), 'lag7', round(dm.autocorr(7),3))
print('last 5 days daily mean', dm.tail(5).round(1).to_dict())
# day mean explains h6-7?
p=d.pivot_table(index='date',columns='h',values='spread')
other=p.drop(columns=[6,7]).mean(1); hh=p[[6,7]].mean(1)
print('corr(h6-7, rest-of-day mean same day)', round(hh.corr(other),3))
print('corr(h6-7 today, day mean yesterday)', round(hh.corr(dm.shift(1).reindex(hh.index)),3))
