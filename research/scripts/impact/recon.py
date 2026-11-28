import glob, numpy as np, pandas as pd, sys
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
rows=[]
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet')):
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        assert np.all(np.diff(p)>0)
        ok=S>=D
        if not ok.any(): rows.append((t,np.nan,np.nan,np.nan,0,0)); continue
        i=int(np.argmax(ok))
        a=p[i]
        sup_step = i==0 or S[i]>S[i-1]
        dem_step = i>0 and D[i]<D[i-1]
        buyer = i>0 and S[i-1]>=D[i]
        b=p[i-1] if buyer else p[i]
        vv=min(S[i-1],D[i-1]) if buyer else min(S[i],D[i])
        rows.append((t,a,b,vv,sup_step,dem_step))
r=pd.DataFrame(rows,columns=['delivery_utc','p_first','p_rule','vol','sup_step','dem_step'])
P=pd.concat([pd.read_parquet(f,columns=['delivery_utc','day_ahead_price_eur_mwh','day_ahead_volume_mw']) for f in sorted(glob.glob(H+'/prices_hourly/*.parquet'))])
m=r.merge(P,on='delivery_utc',how='outer')
m.to_parquet('/tmp/impact/recon.parquet')
for col in ['p_first','p_rule']:
    e=(m[col]-m.day_ahead_price_eur_mwh).abs()
    print(col,'n',e.notna().sum(),'exact(<1e-3)',(e<1e-3).mean().round(5),'mean abs',e.mean(),'max',e.max())
ev=(m.vol-m.day_ahead_volume_mw).abs(); print('vol exact(<1e-2)',(ev<1e-2).mean(),'max',ev.max())
print('crossings on buyer-only step:',(~m.sup_step.astype(bool)).sum(), 'missing DA', m.day_ahead_price_eur_mwh.isna().sum(), 'missing curve', m.p_first.isna().sum())
bad=m[(m.p_rule-m.day_ahead_price_eur_mwh).abs()>1e-3]; print(bad.head(10).to_string())
