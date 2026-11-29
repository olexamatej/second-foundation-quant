import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all.parquet')
D=D.sort_values('t').reset_index(drop=True)
for i in range(1,5): D[f'x{i}']=D[f'solar_p{i}']-D.solar_dav
F=['x1','x2','x3','x4']
D['summer']=D.m.between(4,9); D['day']=D.solar_dav>300
live=D['round']!='arch'
def fit(tr):
    X=tr[F].values; y=tr.serr.values; ok=np.isfinite(X).all(1)&np.isfinite(y)
    X=X[ok]; y=y[ok]; lam=1e-3*len(y)*np.var(X,0).mean()
    return np.linalg.solve(X.T@X+lam*np.eye(4), X.T@y)
# walk-forward ŝerr: for each summer year, fit on live summer daytime rows strictly before Apr 1 of that year (2025: leave-one-out 'other' as sign check)
D['shat']=np.nan
S=D[live&D.summer&D.day]
for y in [2025,2026,2027,2028]:
    tr=S[(S.y<y)] if y>2025 else S[(S.y.isin([2026,2027]))]
    b=fit(tr); m=live&D.summer&D.day&(D.y==y); D.loc[m,'shat']=D.loc[m,F].values@b
    print(y,'beta',b.round(3))
# archive: fit on live 2025-27 apply to archive (sign check only)
b=fit(S[S.y<=2027]); m=(~live)&D.summer&D.day; D.loc[m,'shat']=D.loc[m,F].values@b
# S8 anomaly: dav - mean(dav D-21..D-1 same hour), active if q90>1000
D['h']=D.t.dt.hour
D['dav_m21']=D.groupby('h').solar_dav.transform(lambda s: s.shift(1).rolling(21,min_periods=7).mean())
D['dav_q90']=D.groupby('h').solar_dav.transform(lambda s: s.shift(1).rolling(21,min_periods=7).quantile(0.9))
D['anom']=np.where(D.dav_q90>1000, D.solar_dav-D.dav_m21, 0.0)
def run(sig_mw_per_mw, cap_leg, name, sigcol, K, sub):
    g=sub.copy(); net=g.net.fillna(0).values if g['round'].iloc[0]!='arch' else np.zeros(len(g))
    capg=g.cap.fillna(180).values if 'cap' in g else np.full(len(g),180.)
    if g['round'].iloc[0]=='arch': capg=np.full(len(g),60.)
    q=np.clip(-sig_mw_per_mw*g[sigcol].fillna(0).values, -cap_leg*capg/180, cap_leg*capg/180)
    q=np.clip(net+q,-capg,capg)-net
    d=q*(g.spread.values-K*(net+q))
    g['d']=d; daily=g.groupby('d' if False else g.t.dt.normalize()).d.sum()
    return daily
res=[]
for sigcol,gains in [('shat',[0.02,0.04,0.08]),('anom',[0.008,0.016])]:
  for G in gains:
    for era,mask in [('sum2023',(~live)&(D.y==2023)),('sum2024',(~live)&(D.y==2024)),('sum2025',live&(D.y==2025)),('sum2026',live&(D.y==2026)),('sum2027',live&(D.y==2027)),('lateS27',live&(D.y==2027)&(D.m>=7))]:
      sub=D[mask&D.summer&D.spread.notna()]
      for K in [0.0087,0.02,0.028]:
        dl=run(G,50,f'{sigcol}',sigcol,K,sub)
        n=len(dl); mu=dl.mean(); t=mu/(dl.std()/np.sqrt(n)); ex5=dl.sort_values().iloc[:-5].mean()
        mon=sub.assign(dd=sub.t.dt.normalize()).groupby(sub.t.dt.month).size()
        res.append(dict(sig=sigcol,G=G,era=era,K=K,n=n,mean=round(mu),t=round(t,2),ex5=round(ex5)))
R=pd.DataFrame(res)
print(R[R.K==0.02].pivot_table(index=['sig','G'],columns='era',values=['mean','t'],aggfunc='first').round(2).to_string())
print(R[R.K==0.028].pivot_table(index=['sig','G'],columns='era',values=['mean','ex5'],aggfunc='first').round(0).to_string())
D.to_parquet('/tmp/ss28/work/all_sig.parquet')
