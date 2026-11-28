import json,glob,sys
import numpy as np, pandas as pd
R='/home/dev/projects/personal/second-foundation-quant/'
sys.path.insert(0,R)
from bot import strategy_v0 as strategy
f=sorted(glob.glob(R+'data/history/*/prices_hourly/*.parquet'))
d=pd.concat([pd.read_parquet(x) for x in f])
d['t']=pd.to_datetime(d.delivery_utc,utc=True); d['spread']=d.realised_price_eur_mwh-d.day_ahead_price_eur_mwh
print('spread col check', (d.spread-d.spread_eur_mwh).abs().max(), d.t.min(), d.t.max(), d.spread.notna().sum())
r0=json.load(open(R+'runs/live/diag/results_r0.json'))['prices']
s0=pd.DataFrame(r0); print('r0 spreads by hour', s0.spread_eur_mwh.round(1).tolist())
print('r0 day mean', s0.spread_eur_mwh.mean())
# reproduce decide on brief
b=json.load(open(R+'runs/live/diag/brief_r0.json'))
known=d[(d.t+pd.Timedelta(hours=1))<=pd.Timestamp(b['simulated_gate_at'])][['t','spread']].rename(columns={'t':'delivery_utc'})
sig=strategy.hourly_signal(known,'UTC'); print(sig.round(2))
print(strategy.decide(b,known))
d['h']=d.t.dt.hour; d['dow']=d.t.dt.dayofweek; d['date']=d.t.dt.date
for day in ['2023-01-01','2024-01-01','2023-12-25','2023-12-26','2024-12-25','2024-12-26','2023-04-10','2024-04-01','2023-05-01','2024-05-01']:
    x=d[d.t.dt.strftime('%Y-%m-%d')==day]
    print(day, x.t.iloc[0].day_name()[:3], 'h6,7:',x[x.h.isin([6,7])].spread.round(1).tolist(),'day mean',round(x.spread.mean(),1))
