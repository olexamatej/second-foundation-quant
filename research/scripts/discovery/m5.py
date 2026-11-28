import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250); pd.set_option('display.max_columns',40)
d=pd.read_parquet('/tmp/sfd/q15.parquet')
P=[f'forecaster_{i}' for i in range(1,5)]
s=d.spread_eur_mwh.values
def ols(y,X,names,show=True):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x,float) for x in X]); bb,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@bb
    if show: print(dict(zip(['c']+names,bb.round(5))),'R2 %.4f rmse %.2f'%(1-r.var()/y.var(),r.std()))
    return bb,r
cols=['solar_mw','wind_mw','demand_mw','thermal_available_mw','thermal_announced_mw']+[f'{t}_{x}' for t in ['solar','wind','load'] for x in P]
b,r=ols(s,[d[c] for c in cols],cols)
print(d[['dS','dW','dL','dT']].describe().T)
d['r']=r
print(d.groupby('h').r.agg(['mean','std']).round(2).T)
print(d.groupby('qh').r.agg(['mean','std']).round(2).T)
d['m']=d.index.to_period('M'); print(d.groupby('m').r.agg(['mean','std']).round(1).T)
print('acf lag1',pd.Series(r).autocorr(1),'lag4',pd.Series(r).autocorr(4),'lag96',pd.Series(r).autocorr(96))
