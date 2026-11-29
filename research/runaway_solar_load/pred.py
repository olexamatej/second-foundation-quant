import pandas as pd, numpy as np
D='data/lead180_runaway/'
f=pd.read_parquet(D+'forecasts.parquet'); f['day']=pd.to_datetime(f['day'])
h=pd.read_parquet(D+'hours.parquet'); h['day']=pd.to_datetime(h['day'])
out={}
for v in ['solar','load']:
    g=f[f.variable==v]
    w=g.pivot_table(index=['day','hour'],columns='provider',values='forecast')
    base=g.groupby(['day','hour'])[['da_view','actual','spread_per_mw']].first()
    dev=w.sub(base.da_view,axis=0)            # provider k minus DA view (gate-legal)
    base['dis_mean']=dev.mean(1); base['dis_sd']=w.std(1)
    # per-provider trailing day-level MAE lag2 (gate-legal): pick provider with lowest MAE over D-15..D-2
    err=w.sub(base.actual,axis=0).abs().groupby(level=0).mean()
    mae=err.shift(2).rolling(14,min_periods=7).mean()
    best=mae.dropna(how="all").idxmin(axis=1)
    bd=pd.Series([dev.loc[(d,hh),best.get(d)] if pd.notna(best.get(d)) else np.nan for d,hh in dev.index],index=dev.index)
    base['dis_best']=bd
    base['err']=base.actual-base.da_view
    base['comp']=h.set_index(['day','hour'])['c_'+v]
    day=base.groupby(level=0).agg(err=('err','mean'),comp=('comp','sum'),dis_mean=('dis_mean','mean'),dis_best=('dis_best','mean'),spm=('spread_per_mw','mean'))
    day['trail7']=day.err.shift(2).rolling(7,min_periods=5).mean()
    day['trail28']=day.err.shift(2).rolling(28,min_periods=14).mean()
    print('==',v, 'chk spm sign corr(err*spm,comp)=',round(np.corrcoef((base.err*base.spread_per_mw).fillna(0),base.comp.fillna(0))[0,1],2))
    for win,(a,b) in {'pre':('2026-11-23','2027-05-14'),'run':('2027-05-15','2027-09-18'),'all':('2026-11-23','2027-09-18')}.items():
        S=day.loc[a:b].dropna()
        print(win,len(S),' '.join(f'{c}:{np.corrcoef(S[c],S.err)[0,1]:+.2f}' for c in ['dis_mean','dis_best','trail7','trail28']))
    out[v]=day; base.to_parquet(f'data/runaway_solar_load/{v}_hourly.parquet')
