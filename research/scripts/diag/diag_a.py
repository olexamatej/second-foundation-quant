import json, numpy as np, pandas as pd, glob
D='runs/live/diag/'
c=json.load(open(D+'curves_r0.json')); r=json.load(open(D+'results_r0.json'))
p=c['products'][6]; print({k:(len(v) if isinstance(v,list) else v) for k,v in p.items()})
sp=np.array([x['spread_eur_mwh'] for x in r['prices']])
print('day spreads', np.round(sp,1)); print('day mean %.1f, #neg %d/24'%(sp.mean(),(sp<0).sum()))
# historical: how often is daily-mean spread this negative; z of hours 6,7
fs=sorted(glob.glob('data/history/*/prices_hourly/*.parquet'))
h=pd.concat([pd.read_parquet(f) for f in fs]); h['t']=pd.to_datetime(h.delivery_utc,utc=True)
h['s']=h.realised_price_eur_mwh-h.day_ahead_price_eur_mwh
dm=h.groupby(h.t.dt.date).s.mean(); print('hist daily mean spread pct of',sp.mean(),':',(dm<=sp.mean()).mean())
last=h[h.t>=h.t.max()-pd.Timedelta(days=60)]
for hr in (6,7):
  x=last[last.t.dt.hour==hr].s; print(hr,'mean %.1f sd %.1f z %.2f P(<=)%.3f'%(x.mean(),x.std(),(sp[hr]-x.mean())/x.std(),(x<=sp[hr]).mean()))
  y=h[h.t.dt.hour==hr].s; print('  full 2y mean %.1f sd %.1f'%(y.mean(),y.std()))
# avg spread hours 6-7 on holidays / Jan 1 2024
print(h[(h.t>='2024-01-01')&(h.t<'2024-01-02')][['t','s']].iloc[5:9])
