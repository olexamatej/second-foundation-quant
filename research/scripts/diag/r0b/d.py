import glob, numpy as np, pandas as pd
R='/home/dev/projects/personal/second-foundation-quant/'
d=pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(R+'data/history/*/prices_hourly/*.parquet'))])
d['t']=pd.to_datetime(d.delivery_utc,utc=True); d['spread']=d.realised_price_eur_mwh-d.day_ahead_price_eur_mwh
d['h']=d.t.dt.hour; d['date']=d.t.dt.strftime('%Y-%m-%d'); d['dow']=d.t.dt.day_of_week
lf=[c for c in d.columns if c.startswith('load_forecaster')]
print('cols', [c for c in d.columns if 'load' in c or 'demand' in c])
x=d[d.h==7].set_index('date')
for day in ['2023-01-02','2024-01-01','2023-12-25','2023-12-26','2024-12-25','2024-12-26','2024-05-01','2023-05-01','2024-04-01','2024-12-24','2024-12-31']:
    t=pd.Timestamp(day); same=[ (t+pd.Timedelta(days=k)).strftime('%Y-%m-%d') for k in (-14,-7,7,14)]
    ref=x.loc[[s for s in same if s in x.index],'demand_mw'].mean()
    print(day, pd.Timestamp(day).day_name()[:3], 'demand h7', round(x.at[day,'demand_mw']), 'same-dow ±1-2wk', round(ref), 'ratio', round(x.at[day,'demand_mw']/ref,3), 'spread h7', round(x.at[day,'spread'],1))
# 2025-01-01 Wed vs Dec 2024 Wednesdays
w=x[(x.index>='2024-12-01')&(x.dow==2)]; print('Dec-2024 Wed h7 demand', w.demand_mw.round(0).tolist(), 'vs 2025-01-01 19415')
# forecast vs realised on r0: was imbalance visible at gate?
