import glob, numpy as np, pandas as pd
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
P=pd.concat([pd.read_parquet(f,columns=['delivery_utc','day_ahead_price_eur_mwh','day_ahead_volume_mw']) for f in sorted(glob.glob(H+'/prices_hourly/*.parquet'))]).set_index('delivery_utc')
rows=[]
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet'))[:3]:
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        i=int(np.argmax(S>=D)); da=P.at[t,'day_ahead_price_eur_mwh']; dv=P.at[t,'day_ahead_volume_mw']
        rows.append(dict(t=t,da=da,dv=dv,pm1=p[i-1],p0=p[i],Sm1=S[i-1],S0=S[i],Dm1=D[i-1],D0=D[i],Dm2=D[i-2]))
r=pd.DataFrame(rows)
r['hit_m1']=(r.da-r.pm1).abs()<1e-3; r['hit_0']=(r.p0-r.da).abs()<1e-3
r['between']=(r.da>r.pm1+1e-3)&(r.da<r.p0-1e-3)
print(r[['hit_m1','hit_0','between']].value_counts())
pd.set_option('display.width',250)
print(r[~r.hit_0].head(12).to_string())
