import glob, numpy as np, pandas as pd
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
rows=[]
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet')):
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        j=np.searchsorted(p,0.0,side='right')-1
        rows.append((t,S[j] if j>=0 else 0.0,D[-1]))
c=pd.DataFrame(rows,columns=['delivery_utc','ren_sched','load_sched'])
P=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(H+'/prices_hourly/*.parquet'))])
m=c.merge(P,on='delivery_utc')
m['ren_err']=m.solar_mw+m.wind_mw-m.ren_sched
m['load_err']=m.demand_mw-m.load_sched
m['therm_err']=m.thermal_available_mw-m.thermal_announced_mw
m['therm_sched']=m.day_ahead_volume_mw-m.ren_sched      # thermal (incl. nuclear) scheduled in DA
m['short']=np.maximum(0,m.therm_sched-m.thermal_available_mw)
m['head']=m.thermal_available_mw-m.therm_sched           # real-time thermal headroom vs DA schedule
m.to_parquet('/tmp/impact/rt.parquet')
import numpy.linalg as la
def ols(cols, df):
    df=df.dropna(subset=cols+['spread_eur_mwh']); X=np.column_stack([np.ones(len(df))]+[df[c] for c in cols]); y=df.spread_eur_mwh.values
    b,*_=la.lstsq(X,y,rcond=None); r=y-X@b; r2=1-r.var()/y.var()
    se=np.sqrt(np.diag(la.inv(X.T@X))*r.var()); return dict(zip(['c']+cols,zip(b.round(5),se.round(5)))), round(r2,4), round(r.std(),2), len(df)
print('A ren/load/therm separate', ols(['ren_err','load_err','therm_err'],m))
m['net_long']=m.ren_err-m.load_err
print('B net_long + therm', ols(['net_long','therm_err'],m))
print('C + headroom', ols(['net_long','therm_err','head'],m))
# linearity: small |net_long|
for lo,hi in [(0,200),(0,500),(500,1500),(1500,1e9)]:
    s=m[(m.net_long.abs()>=lo)&(m.net_long.abs()<hi)]; print('|net| in',lo,hi, ols(['net_long','therm_err'],s)[0]['net_long'], len(s))
print('per hour slope net_long:', [round(ols(['net_long','therm_err'],m[m.delivery_utc.dt.hour==h])[0]['net_long'][0],4) for h in range(24)])
print('by year', [ols(['net_long','therm_err'],m[m.delivery_utc.dt.year==y])[0]['net_long'] for y in (2023,2024)])
print('sign: long vs short', ols(['net_long','therm_err'],m[m.net_long>0])[0]['net_long'], ols(['net_long','therm_err'],m[m.net_long<0])[0]['net_long'])
