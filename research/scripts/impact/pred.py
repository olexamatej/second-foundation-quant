import pandas as pd, numpy as np
pd.set_option('display.width',250)
r=pd.read_parquet('/tmp/impact/imp.parquet').sort_values('delivery_utc').reset_index(drop=True)
for c in ['b60','b180','s180']:
    lag1=r.groupby('hour')[c].shift(1); lag2=r.groupby('hour')[c].shift(2)
    print(c,'corr lag1',round(r[c].corr(lag1),3),'lag2',round(r[c].corr(lag2),3),'spearman lag1',round(r[c].corr(lag1,method='spearman'),3))
r['rl']=r.resid_fc-r.thermal_announced_mw*0  # residual load forecast
r['rlb']=pd.qcut(r.resid_fc,10)
g=r.groupby('rlb',observed=True); print(pd.DataFrame({'da':g.da.mean(),'b60':g.b60.mean(),'b180':g.b180.mean(),'b180_med':g.b180.median(),'b180_p90':g.b180.quantile(.9),'s180':g.s180.mean()}).round(2))
r['margin']=r.thermal_announced_mw-r.resid_fc
r['mb']=pd.qcut(r.margin,10)
print(r.groupby('mb',observed=True)[['da','b180','s180']].mean().round(2))
# big impacts: where?
big=r[r.b180>5]; print('n b180>5',len(big),'da quantiles',big.da.quantile([.1,.5,.9]).round(1).tolist())
print(pd.crosstab(pd.cut(r.da,[-1e9,0,30,60,90,120,150,200,1e9]), r.b180>5, normalize='index').round(3))
