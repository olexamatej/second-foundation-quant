import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np
pd.set_option('display.width',250)
H_=H
c=pd.read_parquet(f'{H}/day_ahead_curves/2024-06.parquet')
t=c.delivery_utc.unique()[12]
x=c[c.delivery_utc==t].copy()
x['ds']=x.cumulative_supply_mw.diff(); x['dd']=-x.cumulative_demand_mw.diff()
print(len(x))
print(x[(x.ds.abs()>50)|(x.dd.abs()>50)].to_string())
n=load('thermal_notices'); n['p']=n.unit_id.str.extract(r'^([A-Z]+)')
print(n.groupby('p').agg(units=('unit_id','nunique'),mw=('unavailable_mw','median'),mx=('unavailable_mw','max'),ev=('event_id','nunique')))
q=load('commodity_quotes'); print(q.groupby('commodity').price.describe())
print(q.groupby('commodity').trade_date.nunique())
