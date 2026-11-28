import sys; sys.path.insert(0,'/tmp/sfd')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250); pd.set_option('display.max_columns',40)
p=pd.read_parquet('/tmp/sfd/master.parquet')
def ols(y,X,names):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x) for x in X]); b,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@b
    print(dict(zip(['c']+names,b.round(3))),'R2 %.4f rmse %.1f'%(1-r.var()/y.var(),r.std())); return b,r
P=[f'forecaster_{i}' for i in range(1,5)]
ols(p.sup_le0.values,[p[f'solar_{x}'] for x in P]+[p[f'wind_{x}'] for x in P],[f's{i}' for i in range(1,5)]+[f'w{i}' for i in range(1,5)])
ols(p.dem_min.values,[p[f'load_{x}'] for x in P],P)
print((p.dem_max-p.dem_min).describe())
print(p[['day_ahead_price_eur_mwh','realised_price_eur_mwh','spread_eur_mwh']].describe().T)
# supply between 0 and 20: nuclear vs thermal_announced?
print((p.sup_le20-p.sup_le0).describe())
print((p.sup_max-p.sup_le0 - p.thermal_announced_mw).describe())
