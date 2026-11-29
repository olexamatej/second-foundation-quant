"""Step 1: do EQF/Meow PnL or implied size track gate-legal volatility proxies?"""
import numpy as np, pandas as pd
D='data/lead180_runaway/'
h=pd.read_parquet(D+'hours.parquet'); f=pd.read_parquet(D+'forecasts.parquet'); t=pd.read_parquet(D+'teams_day.parquet')
h['day']=pd.to_datetime(h.day); f['day']=pd.to_datetime(f.day); t['day']=pd.to_datetime(t.day)
days=sorted(h.day.unique())
dd=h.groupby('day').agg(da_mean=('da','mean'),da_rng=('da',lambda x:x.max()-x.min()),abs_s=('spread',lambda x:x.abs().mean()),sum_s=('spread','sum')).sort_index()
P=pd.DataFrame(index=dd.index)
# DA of D-1 known at D gate
P['da_lvl_l1']=dd.da_mean.shift(1); P['da_rng_l1']=dd.da_rng.shift(1)
# trailing realised |spread| lag>=2, 14 d
P['abs_s_tr']=dd.abs_s.shift(2).rolling(14,min_periods=5).mean()
# provider disagreement (std across providers) per variable, x spread_per_mw -> EUR/MWh scale; forecasts for D known at gate
ff=f[f.variable!='thermal']
g=ff.groupby(['day','hour','variable']).agg(sd=('forecast','std'),spm=('spread_per_mw','first')).reset_index()
g['eur']=g.sd*g.spm.abs()
pv=g.groupby(['day','variable']).eur.mean().unstack()
for c in pv: P['prov_'+c]=pv[c]
P['prov_all']=pv.sum(1)
P['solar_lvl']=ff[ff.variable=='solar'].groupby('day').da_view.mean()
P['summer']=P.index.month.isin([5,6,7,8]).astype(float)
P['oracle_abs']=dd.abs_s  # NOT gate legal, reference only
T={'EQF':'Els Quantre Fantàstics','Meow':'Meow','us':'bahnaci.cz'}
out=[]
for k,n in T.items():
    x=t[t.team==n].set_index('day').pnl.reindex(P.index)
    P['pnl_'+k]=x
    # implied flat MW on days where |sum_s| large
    im=x/dd.sum_s; im[dd.sum_s.abs()<dd.sum_s.abs().median()]=np.nan
    P['absim_'+k]=im.abs().clip(upper=250)
    P['absp_'+k]=x.abs()
feat=['da_lvl_l1','da_rng_l1','abs_s_tr','prov_wind','prov_solar','prov_load','prov_all','solar_lvl','summer','oracle_abs']
for per,(a,b) in {'pre(<05-15)':('2026-11-23','2027-05-14'),'runaway(>=05-15)':('2027-05-15','2027-09-18')}.items():
    Q=P.loc[a:b]
    print('\n==',per,len(Q))
    print(Q[[c for c in Q if c.startswith(('pnl_','absim_','absp_'))]+feat].corr(method='spearman').loc[feat,[c for c in Q if c.startswith(('pnl_','absim_','absp_'))]].round(2).to_string())
# |PnL| normalised by realised |spread|: size proxy = |pnl|/(24*abs_s) ; corr with gate proxies
print('\n== size proxy |pnl|/(24*mean|s|) spearman, all days / runaway')
for k in T:
    P['sz_'+k]=P['absp_'+k]/(24*dd.abs_s)
for a in ['2026-11-23','2027-05-15']:
    Q=P.loc[a:]
    print(a, Q[['sz_EQF','sz_Meow','sz_us']+feat].corr(method='spearman').loc[feat,['sz_EQF','sz_Meow','sz_us']].round(2).to_string())
# walk-forward OOS R2 of day pnl on gate-legal proxies (expanding OLS, start after 60 days)
gl=['da_lvl_l1','da_rng_l1','abs_s_tr','prov_wind','prov_solar','prov_load','summer']
Z=P.dropna(subset=gl)
for k in T:
    y=Z['pnl_'+k].values; X=np.c_[np.ones(len(Z)),(Z[gl]-Z[gl].mean()).values/Z[gl].std().values]
    pr=np.full(len(y),np.nan)
    for i in range(60,len(y)):
        b=np.linalg.lstsq(X[:i],y[:i],rcond=None)[0]; pr[i]=X[i]@b
    m=~np.isnan(pr); yy=y[m]; r2=1-((yy-pr[m])**2).sum()/((yy-np.cumsum(y)[np.where(m)[0]-1]/np.where(m)[0])**2).sum()
    rw=Z.index[m]>=pd.Timestamp('2027-05-15')
    r2w=1-((yy[rw]-pr[m][rw])**2).sum()/((yy[rw]-yy[rw].mean())**2).sum()
    print(f'{k}: WF OOS R2 vs expanding mean {r2:+.3f}; runaway-window R2 vs window mean {r2w:+.3f}; corr(pred,y) runaway {np.corrcoef(pr[m][rw],yy[rw])[0,1]:+.2f}')
P.to_parquet('data/runaway_vol_size/day_proxies.parquet')
