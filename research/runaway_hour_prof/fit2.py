"""Robustness: stronger ridge for hour profiles, 5-block profile, solar coefs."""
import numpy as np, pandas as pd, runpy
g=runpy.run_path('research/runaway_hour_prof/fit.py',run_name='lib')
F,X_of,cvr2,coefs,td,WIN=g['F'],g['X_of'],g['cvr2'],g['coefs'],g['td'],g['WIN']
hr=F.index.get_level_values(1)
for nm,(a,b) in dict(night=(0,6),morn=(6,10),solar=(10,16),eve=(16,21),late=(21,24)).items(): F['b_'+nm]=((hr>=a)&(hr<b)).astype(float)
B=['b_night','b_morn','b_solar','b_eve','b_late']
for t in ['Els Quantre Fantàstics','Meow']:
    y_all=td[td.team==t].set_index('day').pnl
    for w,(a,b) in WIN.items():
        out={}
        for lam in [0.1,1.0]:
            X=X_of([f'h{k}' for k in range(24)]).loc[a:b]; out[f'hour24_l{lam}']=round(cvr2(X.values,y_all.reindex(X.index).values,lam),3)
        X=X_of(B).loc[a:b]; out['blocks5']=round(cvr2(X.values,y_all.reindex(X.index).values),3)
        cols=['const','solar_lvl','solar_shp']; X=X_of(cols).loc[a:b]; out['solar_coef']=coefs(X.values,y_all.reindex(X.index).values,cols)
        out['blocks5_coef']=coefs(X_of(B).loc[a:b].values,y_all.reindex(X.index).values,B)
        print(t[:6],w,out)
