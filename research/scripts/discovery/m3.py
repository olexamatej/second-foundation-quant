import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250)
p=pd.read_parquet('/tmp/sfd/master2.parquet').dropna(subset=['spread_eur_mwh'])
p['imb']=p.dR-p.dL+p.dT  # system long MW
s=p.spread_eur_mwh
def ols(y,X,names):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x,float) for x in X]); b,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@b
    print(dict(zip(['c']+names,b.round(4))),'R2 %.4f rmse %.2f'%(1-r.var()/y.var(),r.std())); return b,r
ols(s.values,[p.dR,p.dL,p.dT],['dR','dL','dT'])
ols(s.values,[p.imb],['imb'])
p['b']=pd.qcut(p.imb,20)
print(p.groupby('b').agg(n=('imb','size'),imb=('imb','mean'),spread=('spread_eur_mwh','mean'),sd=('spread_eur_mwh','std'),reclear=('r_RLT','mean'),da=('day_ahead_price_eur_mwh','mean')).round(1))
p['res']=p.realised_price_eur_mwh-p.r_RLT
print('res vs imb', p.groupby('b').res.agg(['mean','std']).round(1).T)
