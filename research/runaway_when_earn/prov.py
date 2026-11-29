import pandas as pd, numpy as np
D='data/lead180_runaway/'
f=pd.read_parquet(D+'forecasts.parquet'); f['day']=pd.to_datetime(f['day'])
h=pd.read_parquet(D+'hours.parquet'); h['day']=pd.to_datetime(h['day'])
t=pd.read_parquet(D+'teams_day.parquet'); t['day']=pd.to_datetime(t['day'])
RUN=pd.Timestamp('2027-05-15')
out=[]
for v,c in [('wind','c_wind'),('solar','c_solar'),('load','c_load')]:
    g=f[f.variable==v]
    base=g[g.provider==1][['day','hour','da_view','actual','spread_per_mw']].set_index(['day','hour'])
    fc=g.pivot_table(index=['day','hour'],columns='provider',values='forecast')
    m=base.join(fc).join(h.set_index(['day','hour'])[[c,'spread']])
    m['wavg']=sum(fc[p]*g[g.provider==p].da_weight.iloc[0] for p in fc.columns)
    print(v,'da_view-wavg mean abs',(m.da_view-m.wavg).abs().mean().round(1),'chk comp corr',np.corrcoef(m.spread_per_mw*(m.actual-m.da_view),m[c])[0,1].round(3))
    for p in list(fc.columns)+['eq']:
        x=fc[p] if p!='eq' else fc.mean(1)
        sig=m.spread_per_mw*(x-m.da_view)
        for win,mask in [('pre',m.index.get_level_values(0)<RUN),('run',m.index.get_level_values(0)>=RUN)]:
            mae_p=(x-m.actual)[mask].abs().mean(); mae_da=(m.da_view-m.actual)[mask].abs().mean()
            dsig=sig[mask].groupby(level=0).sum(); dc=m[c][mask].groupby(level=0).sum()
            print(f'  {v} prov {p} {win}: MAE {mae_p:.0f} vs daview {mae_da:.0f}  hourly corr(sig,comp) {np.corrcoef(sig[mask],m[c][mask])[0,1]:.3f} day corr {np.corrcoef(dsig,dc)[0,1]:.3f}')
