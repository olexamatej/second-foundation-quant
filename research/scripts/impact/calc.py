import glob, sys, time, numpy as np, pandas as pd
sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant/bot')
import impact as im
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
V=[5,10,20,40,60,90,120,180,250,360]
rows=[]; t0=time.time()
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet')):
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        b=im.impact_taker(p,S,D,'buy',V); s=-im.impact_taker(p,S,D,'sell',V)
        rows.append([t,im.clear(p,S,D)[0]]+list(b)+list(s))
print('time',time.time()-t0)
r=pd.DataFrame(rows,columns=['delivery_utc','da']+[f'b{v}' for v in V]+[f's{v}' for v in V])
P=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(H+'/prices_hourly/*.parquet'))])
P['load_fc']=P[[f'load_forecaster_{i}' for i in range(1,5)]].mean(1)
P['ren_fc']=P[[f'solar_forecaster_{i}' for i in range(1,5)]].mean(1)+P[[f'wind_forecaster_{i}' for i in range(1,5)]].mean(1)
P['resid_fc']=P.load_fc-P.ren_fc
r=r.merge(P[['delivery_utc','spread_eur_mwh','realised_price_eur_mwh','resid_fc','thermal_announced_mw','load_fc','ren_fc']],on='delivery_utc')
r['hour']=r.delivery_utc.dt.hour; r['month']=r.delivery_utc.dt.month
r.to_parquet('/tmp/impact/imp.parquet'); print(len(r))
