import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all_sig2.parquet')
D['dd']=D.t.dt.tz_convert('UTC').dt.normalize()
# D-1 morning (06-11 UTC) solar error relative (sum serr / sum dav), known at gate D-1 12:00
mor=D[D.h.between(6,11)].groupby(['src','dd']).agg(se=('serr','sum'),dv=('solar_dav','sum'))
mor['rel']=mor.se/mor.dv.clip(lower=1000)
mor=mor.reset_index(); mor['dd']=mor.dd+pd.Timedelta(days=1)  # becomes known for next day
D=D.merge(mor[['src','dd','rel']].rename(columns={'rel':'lag_rel'}),on=['src','dd'],how='left')
# trailing 7d mean of rel (to remove what EWMA already sees)
mor2=mor.sort_values(['src','dd']).copy(); mor2['rel_ew']=mor2.groupby('src').rel.transform(lambda s: s.ewm(halflife=5,min_periods=5).mean().shift(1))
D=D.merge(mor2[['src','dd','rel_ew']],on=['src','dd'],how='left')
D['lag_inc']=D.lag_rel-D.rel_ew
S=D[D.m.between(4,9)&(D.solar_dav>1000)&D.h.between(6,17)].copy()
S['x']=S.lag_inc*S.solar_dav   # implied MW error if relative error persists
rows=[]
for (src,y),g in S.groupby(['src','y']):
    g=g.dropna(subset=['x','spread','spr_bias','serr','serr_bias'])
    if len(g)<200: continue
    rows.append(dict(src=src,y=y,n=len(g),c_err=round(np.corrcoef(g.x,g.serr-g.serr_bias)[0,1],3),c_spr=round(np.corrcoef(g.x,g.spread-g.spr_bias)[0,1],3),
        c_raw_err=round(np.corrcoef(g.lag_rel*g.solar_dav,g.serr)[0,1],3)))
print(pd.DataFrame(rows).to_string())
# daily rel autocorr
for src,g in mor.groupby('src'):
    g=g.sort_values('dd'); g=g[g.dd.dt.month.between(4,9)]
    print(src,'summer daily rel-err lag1 autocorr', round(g.rel.autocorr(1),3))
