import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd
for c in ['forecasts','outlook_15m','outlook_hourly','prices_hourly','prices_15m','day_ahead_curves','base_truth_15m','thermal_notices','commodity_quotes']:
    d=load(c); tc=[x for x in d.columns if 'utc' in x or 'date' in x]
    print('==',c,d.shape)
    for t in tc[:3]:
        print('  ',t,d[t].min(),d[t].max())
    if 'delivery_day' in d: print('  rows/day', d.groupby('delivery_day').size().describe()[['mean','min','max']].to_dict(), 'ndays',d.delivery_day.nunique())
    print(d.head(2).T.to_string()[:1500])
    print('  nulls', d.isna().sum()[d.isna().sum()>0].to_dict())
