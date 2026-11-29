"""Step 1: do DA-curve features (gate-legal, from DA of D-1/D-2) explain EQF/Meow day PnL?
For each feature f_h (known at D gate) build the feature-strategy day PnL P_d = sum_h f_h * s_h (s = spread of D).
Then corr(team PnL, P) and walk-forward OOS R2 of team PnL on all P's (expanding OLS, start after 60 days).
Windows: before = 2026-11-23..2027-05-14, runaway = 2027-05-15..end."""
import numpy as np, pandas as pd
D='data/lead180_runaway/'
h=pd.read_parquet(D+'hours.parquet'); t=pd.read_parquet(D+'teams_day.parquet'); f=pd.read_parquet(D+'forecasts.parquet')
da=h.pivot(index='day',columns='hour',values='da'); s=h.pivot(index='day',columns='hour',values='spread')
da1=da.shift(1); da2=da.shift(2)  # DA of D-1, D-2 (known at D gate)
# fundamentals: DA-implied residual load view for each day (load - wind - solar da_view, provider-weighted)
v=f[f.variable.isin(['load','wind','solar'])].groupby(['day','hour','variable']).da_view.first().unstack()
rl=(v['load']-v['wind']-v['solar']).unstack()  # day x hour, known at the gate of that day
rl1=rl.reindex(da.index).shift(1)
# rolling-free residual: per-day cross-hour regression of DA_{D-1} on RL_{D-1} -> residual shape (no look-ahead)
def xres(a,b):
    out=a.copy()*np.nan
    for d in a.index:
        y=a.loc[d].values; x=b.loc[d].values
        if np.isnan(y).any() or np.isnan(x).any(): continue
        X=np.c_[np.ones(24),x]; beta=np.linalg.lstsq(X,y,rcond=None)[0]; out.loc[d]=y-X@beta
    return out
dm=lambda x: x.sub(x.mean(1),axis=0)
feat={
 'flat1': pd.DataFrame(1.0,index=da.index,columns=da.columns),
 'chg_d': (da1.mean(1)-da2.mean(1)).to_frame().values*np.ones((1,24)),
 'dev_d': (da1.mean(1)-da1.mean(1).shift(1).rolling(30).mean()).to_frame().values*np.ones((1,24)),
 'shape_da1': -dm(da1),            # sell high-DA hours of D-1
 'shape_chg_h': dm(da1-da2),
 'da_resid_rl': -xres(da1,rl1),    # sell hours where DA(D-1) is high vs its residual load
}
feat={k:pd.DataFrame(np.asarray(v,dtype=float),index=da.index,columns=da.columns) for k,v in feat.items()}
P=pd.DataFrame({k:(v*s).sum(1,min_count=24) for k,v in feat.items()})
P['wind_comp']=h.groupby('day').c_wind.sum()   # ex-post reference only (not gate-legal)
pn=t.pivot(index='day',columns='team',values='pnl')
teams={'EQF':'Els Quantre Fantàstics','Meow':'Meow','us':'bahnaci.cz'}
cut=pd.Timestamp('2027-05-15')
rows=[]
for tk,tn in teams.items():
    y=pn[tn]
    for w,m in [('before',P.index<cut),('runaway',P.index>=cut),('all',P.index>=P.index[0])]:
        r={'team':tk,'win':w}
        for c in P.columns:
            ok=m & P[c].notna()&y.notna(); r[c]=round(np.corrcoef(y[ok],P[c][ok])[0,1],2)
        rows.append(r)
print(pd.DataFrame(rows).to_string(index=False))
# walk-forward OOS R2 of team PnL on gate-legal feature-strategy PnLs
cols=[c for c in P.columns if c!='wind_comp']
for tk,tn in teams.items():
  for cs,name in [(cols,'all DA feats'),(['flat1'],'flat only'),(['wind_comp'],'wind comp (ex-post ref)')]:
    X=P[cs].copy(); y=pn[tn]; ok=X.notna().all(1)&y.notna(); X=X[ok]; yy=y[ok]
    pred=pd.Series(np.nan,index=X.index)
    for i in range(60,len(X)):
        A=np.c_[np.ones(i),X.values[:i]]; b=np.linalg.lstsq(A,yy.values[:i],rcond=None)[0]
        pred.iloc[i]=np.r_[1,X.values[i]]@b
    for w,m in [('before',pred.index<cut),('runaway',pred.index>=cut)]:
        e=yy[m&pred.notna()]; p=pred[m&pred.notna()]
        r2=1-((e-p)**2).sum()/((e-e.mean())**2).sum()
        print(f'{tk:5s} {name:24s} {w:8s} n={len(e):3d} OOS R2={r2:+.3f}')
