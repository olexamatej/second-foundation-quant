"""Step 1: is the wind forecast error predictable at gate, and does it explain EQF/Meow day PnL?
Walk-forward ridge, refit daily, training on days <= D-2 (lag>=2 for realised), min 30 training days."""
import pandas as pd, numpy as np
d='data/lead180_runaway/'
f=pd.read_parquet(d+'forecasts.parquet'); h=pd.read_parquet(d+'hours.parquet'); t=pd.read_parquet(d+'teams_day.parquet')
w=f[f.variable=='wind'].pivot_table(index=['day','hour'],columns='provider',values='forecast')
w.columns=[f'p{c}' for c in w.columns]
m=f[(f.variable=='wind')&(f.provider==1)].set_index(['day','hour'])[['da_view','actual','spread_per_mw']]
X=w.join(m).reset_index().merge(h[['day','hour','da','spread','c_wind']],on=['day','hour'])
X['err']=X.actual-X.da_view
print('check c_wind ~ spm*err corr', np.corrcoef(X.c_wind, X.spread_per_mw*X.err)[0,1], 'spm mean',X.spread_per_mw.mean())
for p in 'p1 p2 p3 p4'.split(): X['d'+p]=X[p]-X.da_view
X['disp']=X[['p1','p2','p3','p4']].std(axis=1)
X=X.sort_values(['day','hour'])
X['ramp']=X.groupby('day').da_view.diff().fillna(0)
# D-1 DA level (known at gate): day-mean DA of previous day
dm=X.groupby('day').da.mean().shift(1); X['da_prev']=X.day.map(dm)
# per-hour trailing error bias, lag 2 (days <= D-2), 14d
eb=X.pivot(index='day',columns='hour',values='err').shift(2).rolling(14,min_periods=5).mean()
X['bias14']=[eb.loc[a,b] for a,b in zip(X.day,X.hour)]
feats=['dp1','dp2','dp3','dp4','disp','da_view','ramp','da_prev','bias14']
days=sorted(X.day.unique()); X['pred']=np.nan
for i,D in enumerate(days):
    if i<32: continue
    tr=X[(X.day<=days[i-2])].dropna(subset=feats)
    te=X.day==D
    A=tr[feats].values; mu=A.mean(0); sd=A.std(0)+1e-9; Z=(A-mu)/sd
    lam=10*len(Z)/100
    b=np.linalg.solve(Z.T@Z+lam*np.eye(len(feats)), Z.T@(tr.err.values-tr.err.mean()))
    Zt=(X.loc[te,feats].fillna(0).values-mu)/sd
    X.loc[te,'pred']=Zt@b+tr.err.mean()
X['pred_cw']=X.spread_per_mw*X.pred
v=X.dropna(subset=['pred'])
r2=1-((v.err-v.pred)**2).sum()/((v.err-v.err.mean())**2).sum()
print('OOS hourly R2 wind err:',round(r2,3),' corr',round(np.corrcoef(v.err,v.pred)[0,1],3))
D=v.groupby('day').agg(err=('err','mean'),pred=('pred','mean'),cw=('c_wind','mean'),pcw=('pred_cw','mean'),spr=('spread','mean'))
print('OOS day corr err/pred',round(D.err.corr(D.pred),3),' c_wind/pred_cw',round(D.cw.corr(D.pcw),3))
P=t.pivot(index='day',columns='team',values='pnl')[['Els Quantre Fantàstics','Meow','bahnaci.cz']]; P.columns=['EQF','Meow','us']
J=D.join(P,how='inner')
for per,sel in [('all',J.index>=J.index.min()),('pre05-15',J.index<'2027-05-15'),('since05-15',J.index>='2027-05-15')]:
    s=J[sel]; out={k:(round(s[k].corr(s.cw),2),round(s[k].corr(s.pcw),2),round(s[k].corr(s.err),2)) for k in ['EQF','Meow','us']}
    print(per,len(s),'corr(pnl, realised c_wind / predicted c_wind / realised err):',out)
# OOS R2 of EQF pnl explained by predicted c_wind (walk-forward OLS lag2)
for team in ['EQF','Meow']:
    y=J[team].values; x=J.pcw.values; pr=[]
    for i in range(40,len(J)):
        b=np.polyfit(x[:i-1],y[:i-1],1); pr.append((y[i],np.polyval(b,x[i]),y[:i-1].mean()))
    pr=np.array(pr); print(team,'OOS R2 from pred c_wind',round(1-((pr[:,0]-pr[:,1])**2).sum()/((pr[:,0]-pr[:,2])**2).sum(),3))
X.to_parquet('data/runaway_wind_err/pred.parquet')
