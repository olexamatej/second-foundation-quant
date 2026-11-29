import pandas as pd, numpy as np, json, sys
d=pd.read_csv('/tmp/sfk/r3_live.csv',low_memory=False)
d['t']=pd.to_datetime(d.delivery_utc,utc=True); d['day']=d.t.dt.strftime('%Y-%m-%d'); d['h']=d.t.dt.hour
d=d.rename(columns={'market.spread_eur_mwh':'s','team.net_energy_mwh':'q','team.pnl_eur':'p','market.day_ahead_price_eur_mwh':'da','market.realised_price_eur_mwh':'r'})
print(d.day.min(),d.day.max(), d.groupby('day').p.apply(lambda x:x.notna().sum()).tail(20).to_dict())
print(d[['forecasts.wind.forecasters_mw','forecasts.solar.forecasters_mw']].dropna().iloc[0].to_dict())
d=d[d.day>='2028-01-15']
d['era']=np.where(d.day>='2028-02-15','post','pre')
day=d.groupby(['era','day']).p.sum()
print(day.groupby('era').agg(['mean','count','std']))
hh=d.groupby(['era','h']).agg(p=('p','sum'),q=('q','mean'),s=('s','mean'),aq=('q',lambda x:x.abs().mean())).unstack(0)
n=d.groupby('era').day.nunique()
hh[('p','pre')]/=n['pre']; hh[('p','post')]/=n['post']
print(hh.round(1).to_string())
d.to_pickle('/tmp/sfk_la.pkl')
