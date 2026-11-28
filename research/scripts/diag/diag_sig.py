import sys; sys.path.insert(0,'.')
import pandas as pd, numpy as np, glob
from bot.strategy import hourly_signal
fs=sorted(glob.glob('data/history/*/prices_hourly/*.parquet'))
df=pd.concat([pd.read_parquet(f) for f in fs])
df['delivery_utc']=pd.to_datetime(df['delivery_utc'],utc=True)
df['spread']=df.realised_price_eur_mwh-df.day_ahead_price_eur_mwh
for tz in ['UTC','Europe/Prague','Europe/Berlin']:
    s=hourly_signal(df[['delivery_utc','spread']],tz)
    print(tz); print(s[abs(s.t)>=2].round(2))
d=df[(df.delivery_utc>='2024-12-01')]
print(d.groupby(d.delivery_utc.dt.hour).spread.agg(['mean','std','count']).round(1).T)
print(df.groupby(df.delivery_utc.dt.hour).spread.agg(['mean','std']).round(1).T)
print(df.delivery_utc.min(), df.delivery_utc.max())
