import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
D=pd.read_parquet('/tmp/ss28/work/all_sig2.parquet').sort_values('t').reset_index(drop=True)
D['shat']=D.shat.fillna(0)
ew=lambda s: s.shift(1).ewm(halflife=5,min_periods=7).mean()
D['shat_ew']=D.groupby(['src','h']).shat.transform(ew)
D['f_anom']=(D.solar_dav-D.dav_ew)
D['f_prov']=(D.shat-D.shat_ew)
D['yres']=D.spread-D.spr_bias
D['summer']=D.m.between(4,9)
M=D.summer&(D.solar_dav>500)&D.h.between(5,18)
FE=['f_anom','f_prov']
def fit(tr):
    tr=tr.dropna(subset=FE+['yres']); X=tr[FE].values; y=tr.yres.values
    return np.linalg.lstsq(X,y,rcond=None)[0]
D['shift']=np.nan
plan={('arch',2023):(D.src=='arch')&(D.y==2024),('arch',2024):(D.src=='arch')&(D.y==2023),
      ('live',2025):(D.src=='arch'),('live',2026):(D.src=='live')&(D.y==2025),('live',2027):(D.src=='live')&D.y.isin([2025,2026]),
      ('live',2028):(D.src=='live')&D.y.isin([2025,2026,2027])}
for (src,y),trm in plan.items():
    b=fit(D[M&trm]); m=M&(D.src==src)&(D.y==y); D.loc[m,'shift']=np.clip(D.loc[m,FE].fillna(0).values@b,-15,15)
    print(src,y,'coef EUR per MW',b.round(5))
D['shift']=D['shift'].fillna(0)
out=[]
for K in [0.0087,0.02,0.028]:
  for (src,y) in [('arch',2023),('arch',2024),('live',2025),('live',2026),('live',2027)]:
    g=D[(D.src==src)&(D.y==y)&D.summer&D.spread.notna()].copy()
    cap=g.cap.fillna(60).values if src=='live' else np.full(len(g),60.)
    net=g.net.fillna(0).values if src=='live' else np.zeros(len(g))
    dens=5.0*cap/180   # MW per EUR of R_hat shift (ladder density)
    q=np.clip(dens*g['shift'].values,-40*cap/180,40*cap/180); q=np.clip(net+q,-cap,cap)-net
    g['d']=q*(g.spread.values-K*(net+q))
    dl=g.groupby(g.t.dt.normalize()).d.sum()
    mon=g.groupby(g.t.dt.month).d.sum()/g.groupby(g.t.dt.month).t.apply(lambda s: s.dt.normalize().nunique())
    out.append(dict(K=K,src=src,y=y,mean=round(dl.mean()),t=round(dl.mean()/(dl.std()/np.sqrt(len(dl))),2),ex5=round(dl.sort_values().iloc[:-5].mean()),
                    months=' '.join(f'{int(v):+d}' for v in mon.values)))
print(pd.DataFrame(out).to_string())
