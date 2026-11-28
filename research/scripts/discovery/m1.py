import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np
pd.set_option('display.width',250); pd.set_option('display.max_columns',40)
p=load('prices_hourly').set_index('delivery_utc')
f=pd.read_parquet('/tmp/sfd/curvefeat.parquet')
p=p.join(f)
P=[f'forecaster_{i}' for i in range(1,5)]
for t in ['solar','wind','load']:
    p[t+'_fmean']=p[[f'{t}_{x}' for x in P]].mean(1)
    p[t+'_fmed']=p[[f'{t}_{x}' for x in P]].median(1)
p['ren_fmean']=p.solar_fmean+p.wind_fmean
p['ren_real']=p.solar_mw+p.wind_mw
p.to_parquet('/tmp/sfd/master.parquet')
# DA renewable supply vs forecasts
for cand in ['ren_fmean']+[f'_{x}' for x in P]:
    if cand.startswith('_'): v=p['solar'+cand]+p['wind'+cand]
    else: v=p[cand]
    d=p.sup_le0-v; print('sup_le0 -',cand, 'mean %.1f sd %.1f corr %.4f'%(d.mean(),d.std(),np.corrcoef(p.sup_le0,v)[0,1]))
for cand in ['load_fmean','load_fmed']+[f'load_{x}' for x in P]:
    d=p.dem_min-p[cand]; print('dem_min -',cand,'mean %.1f sd %.1f'%(d.mean(),d.std()))
import statsmodels.api as sm
X=sm.add_constant(p[[f'solar_{x}' for x in P]+[f'wind_{x}' for x in P]]); print(sm.OLS(p.sup_le0,X).fit().params.round(3), sm.OLS(p.sup_le0,X).fit().rsquared)
X=sm.add_constant(p[[f'load_{x}' for x in P]]); r=sm.OLS(p.dem_min,X).fit(); print(r.params.round(3), r.rsquared, np.sqrt(r.mse_resid))
print((p.dem_max-p.dem_min).describe())
print(p[['day_ahead_price_eur_mwh','realised_price_eur_mwh','spread_eur_mwh']].describe().T)
