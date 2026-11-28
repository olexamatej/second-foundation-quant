import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',250)
o=load('outlook_15m').set_index('delivery_utc'); b=load('base_truth_15m').set_index('delivery_utc'); q=load('prices_15m').set_index('delivery_utc')
P=[f'forecaster_{i}' for i in range(1,5)]
ws=[.366,.069,.377,.188]; ww=[.664,.212,.054,.07]
d=q.join(b.drop(columns='delivery_day')).join(o.drop(columns=['delivery_day','gate_utc']))
d['sol_bl']=sum(w*d[f'solar_{x}'] for w,x in zip(ws,P)); d['win_bl']=sum(w*d[f'wind_{x}'] for w,x in zip(ww,P)); d['load_bl']=d[[f'load_{x}' for x in P]].mean(axis=1)
# hourly DA blend (DA uses hourly averages)
hr=d.index.floor('h')
for k in ['sol_bl','win_bl','load_bl']: d[k+'_h']=d.groupby(hr)[k].transform('mean')
d['dS']=d.solar_mw-d.sol_bl_h; d['dW']=d.wind_mw-d.win_bl_h; d['dL']=d.demand_mw-d.load_bl_h; d['dT']=d.thermal_available_mw-d.thermal_announced_mw
d['imb']=d.dS+d.dW-d.dL+d.dT
d['qh']=d.index.minute//15; d['h']=d.index.hour
d.to_parquet('/tmp/sfd/q15.parquet')
s=d.spread_eur_mwh.values
def ols(y,X,names):
    X=np.column_stack([np.ones(len(y))]+[np.asarray(x,float) for x in X]); bb,*_=np.linalg.lstsq(X,y,rcond=None); r=y-X@bb
    print(dict(zip(['c']+names,bb.round(4))),'R2 %.4f rmse %.2f'%(1-r.var()/y.var(),r.std())); return bb,r
ols(s,[d.dS,d.dW,d.dL,d.dT],['dS','dW','dL','dT'])
ols(s,[d.imb],['imb'])
ols(s,[d.imb, d.imb.clip(lower=0), d.imb**2/1e4, d.imb**3/1e8],['imb','imb+','imb2','imb3'])
# spread scaled by DA price?
ols(s,[d.imb, d.imb*d.day_ahead_price_eur_mwh/100],['imb','imb*DA/100'])
