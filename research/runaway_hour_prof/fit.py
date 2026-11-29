"""Hourly position reconstruction for EQF and Meow: y_d = sum_h q_dh s_dh, q_dh = sum_k b_k f_k(d,h).
Ridge (fixed lambda, standardised X), 5 contiguous folds inside each window, OOS R2 on day PnL."""
import numpy as np, pandas as pd
D='data/lead180_runaway/'
td=pd.read_parquet(D+'teams_day.parquet'); h=pd.read_parquet(D+'hours.parquet'); fc=pd.read_parquet(D+'forecasts.parquet')
h['day']=pd.to_datetime(h.day); td['day']=pd.to_datetime(td.day); fc['day']=pd.to_datetime(fc.day)
# gate-legal per-hour features
dv=fc.groupby(['day','hour','variable']).agg(view=('da_view','first'),spm=('spread_per_mw','first')).unstack('variable')
dv.columns=[f'{a}_{b}' for a,b in dv.columns]
# provider-consensus "S_hat-like": best trailing-MAE provider minus DA view, times spread_per_mw (mae_mw window unchecked -> use equal-weight provider mean)
pm=fc[fc.variable!='thermal'].groupby(['day','hour','variable']).forecast.mean().unstack('variable')
H=h.set_index(['day','hour']).join(dv).join(pm.add_prefix('pm_'))
F=pd.DataFrame(index=H.index)
for v in ['wind','solar','load']:
    x=H['view_'+v]/1000; F[v+'_lvl']=x.groupby(level=0).transform('mean'); F[v+'_shp']=x-F[v+'_lvl']
sh=sum(H['spm_'+v].fillna(0)*(H['pm_'+v]-H['view_'+v]) for v in ['wind','solar','load'])
F['shat_like']=sh/10
F['night']=((H.index.get_level_values(1)<6)|(H.index.get_level_values(1)>=22)).astype(float)
da=H['da'].unstack(); F['da_lag1']=da.shift(1).stack().reindex(H.index)/100   # D-1 DA same hour, known at gate
F['da_lag1']=F['da_lag1'].fillna(F['da_lag1'].mean())
for k in range(24): F[f'h{k}']=(H.index.get_level_values(1)==k).astype(float)
F['const']=1.0
# ex-post benchmarks (NOT gate-legal): components
for c in ['c_wind','c_solar','c_load','c_thermal']: F['X_'+c]=H[c]/10
F['X_cwind_day']=H['c_wind'].groupby(level=0).transform('mean')/10
s=H['spread']
SETS={
 'const':['const'],
 'hour24':[f'h{k}' for k in range(24)],
 'night_day':['const','night'],
 'wind':['const','wind_lvl','wind_shp'],
 'solar':['const','solar_lvl','solar_shp'],
 'load':['const','load_lvl','load_shp'],
 'shat_like':['const','shat_like'],
 'da_lag1':['const','da_lag1'],
 'fund_all':['const','night','wind_lvl','wind_shp','solar_lvl','solar_shp','load_lvl','load_shp','shat_like','da_lag1'],
 'fund+hour24':[f'h{k}' for k in range(24)]+['wind_lvl','wind_shp','solar_shp','load_shp','shat_like','da_lag1'],
 'XPOST_cwind_day':['const','X_cwind_day'],
 'XPOST_comps':['const','X_c_wind','X_c_solar','X_c_load','X_c_thermal'],
}
def X_of(cols):
    return F[cols].mul(s,axis=0).groupby(level=0).sum()
def cvr2(X,y,lam=0.01,k=5):
    n=len(y); idx=np.array_split(np.arange(n),k); pred=np.zeros(n)
    for te in idx:
        tr=np.setdiff1d(np.arange(n),te); sd=X[tr].std(0)+1e-9; Xt=X[tr]/sd
        b=np.linalg.solve(Xt.T@Xt+lam*n*np.eye(X.shape[1]),Xt.T@y[tr]); pred[te]=(X[te]/sd)@b
    return 1-((y-pred)**2).sum()/((y-y.mean())**2).sum()
def coefs(X,y,cols,lam=0.01):
    n=len(y);sd=X.std(0)+1e-9;Xt=X/sd;b=np.linalg.solve(Xt.T@Xt+lam*n*np.eye(X.shape[1]),Xt.T@y)/sd
    return dict(zip(cols,np.round(b,1)))
WIN={'pre':('2026-11-23','2027-05-24'),'run':('2027-05-25','2027-09-18')}
TEAMS=['Els Quantre Fantàstics','Meow','bahnaci.cz']
rows=[]
for t in TEAMS:
    y_all=td[td.team==t].set_index('day').pnl
    for w,(a,b) in WIN.items():
        for nm,cols in SETS.items():
            X=X_of(cols).loc[a:b]; y=y_all.reindex(X.index).values
            rows.append(dict(team=t[:6],win=w,set=nm,n=len(y),r2=round(cvr2(X.values,y),3)))
if __name__!="lib":
  pass
R=pd.DataFrame(rows); P=R.pivot_table(index='set',columns=['team','win'],values='r2')
print(P.to_string())
# coefficients (MW per unit) for fund_all in each window
for t in TEAMS[:2]:
    y_all=td[td.team==t].set_index('day').pnl
    for w,(a,b) in WIN.items():
        cols=SETS['fund_all'];X=X_of(cols).loc[a:b];print(t[:6],w,coefs(X.values,y_all.reindex(X.index).values,cols))
        cols=SETS['hour24'];X=X_of(cols).loc[a:b];print(t[:6],w,'hour24',list(coefs(X.values,y_all.reindex(X.index).values,cols).values()))
R.to_csv('research/runaway_hour_prof/out_fit.csv',index=False)
