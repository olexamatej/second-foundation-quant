import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all.parquet')
D=D[D['round']!='arch'].copy()
P=[f'solar_p{i}' for i in range(1,5)]
for i in range(1,5): D[f'x{i}']=D[f'solar_p{i}']-D.solar_dav
D['summer']=D.m.between(4,9); D['day']=D.solar_dav>300
# features: provider deviations (MW); fit serr ~ x1,x3,x4 (x2 redundant-ish) with ridge, per-season daytime only
F=['x1','x2','x3','x4']
def fit(tr):
    X=tr[F].values; y=tr.serr.values; ok=np.isfinite(X).all(1)&np.isfinite(y)
    X=X[ok]; y=y[ok]; lam=1e-3*len(y)*np.var(X,0).mean()
    return np.linalg.solve(X.T@X+lam*np.eye(X.shape[1]), X.T@y)
def ev(g,pred,name):
    ok=np.isfinite(pred)&g.serr.notna()&g.spread.notna()
    g=g[ok]; p=pred[ok]
    mae0=g.serr.abs().mean(); mae1=(g.serr-p).abs().mean()
    return dict(set=name,n=len(g),mae_dav=round(mae0),mae_new=round(mae1),c_err=round(np.corrcoef(p,g.serr)[0,1],3),
                c_spr=round(np.corrcoef(p,g.spread)[0,1],3),c_net=round(np.corrcoef(p,g.net.fillna(0))[0,1],3) if g.net.notna().any() else None,
                slope=round(np.polyfit(p,g.spread,1)[0],4))
rows=[]
S=D[D.summer&D.day]
for test in [2025,2026,2027]:
    for trset in ['prior','other']:
        tr=S[S.y<test] if trset=='prior' else S[(S.y!=test)&(S.y<=2027)]
        if len(tr)<500: continue
        b=fit(tr); g=S[S.y==test]; pred=g[F].values@b
        r=ev(g,pred,f'{test}<-{trset}'); r['beta']=np.round(b,3).tolist(); rows.append(r)
# all-season training (prior) tested on summer
for test in [2026,2027]:
    tr=D[D.day&(D.y<test)]; b=fit(tr); g=S[S.y==test]; r=ev(g,g[F].values@b,f'{test}<-prior_allseason'); r['beta']=np.round(b,3).tolist(); rows.append(r)
print(pd.DataFrame(rows).to_string())
# full-sample fit on 2025-27 summer
b=fit(S[S.y<=2027]); print('full beta', b.round(3))
# winter check
Wn=D[(~D.summer)&D.day]
for test in [2026,2027]:
    tr=Wn[Wn.y<test]; bb=fit(tr); g=Wn[Wn.y==test]; print('winter',test, ev(g,g[F].values@bb,'w'), bb.round(3))
