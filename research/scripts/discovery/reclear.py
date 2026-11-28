import sys; sys.path.insert(0,'/tmp/sfd'); from load import *
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
p=pd.read_parquet('/tmp/sfd/master.parquet')
P=[f'forecaster_{i}' for i in range(1,5)]
ws=[.366,.069,.377,.188]; ww=[.664,.212,.054,.07]
p['sol_bl']=sum(w*p[f'solar_{x}'] for w,x in zip(ws,P)); p['win_bl']=sum(w*p[f'wind_{x}'] for w,x in zip(ww,P))
p['load_bl']=p[[f'load_{x}' for x in P]].mean(axis=1)
p['dR']=(p.solar_mw+p.wind_mw)-(p.sol_bl+p.win_bl); p['dL']=p.demand_mw-p.load_bl; p['dT']=p.thermal_available_mw-p.thermal_announced_mw
c=load('day_ahead_curves')
def clear(pr,S,D):
    i=np.argmax(S>=D)
    if not (S>=D).any(): return pr[-1]
    return pr[i]
out={}
for t,x in c.groupby('delivery_utc',sort=False):
    if t not in p.index or np.isnan(p.at[t,'dR']): continue
    pr=x.price_eur_mwh.values; S=x.cumulative_supply_mw.values; D=x.cumulative_demand_mw.values
    dR,dL,dT=p.at[t,'dR'],p.at[t,'dL'],p.at[t,'dT']
    da=clear(pr,S,D)
    # renewables shift: apply to points with price>=-? : scale portion where price<=0 ; simple: add dR for price>=0
    S1=S+np.where(pr>=0,dR,0)
    # thermal shift: remove dT from top -> approximate: shift points above nuclear (price>20) by dT
    S2=S1+np.where(pr>20,dT,0)
    D1=D+dL
    out[t]=dict(da_re=da,r_R=clear(pr,S1,D),r_RL=clear(pr,S1,D1),r_RLT=clear(pr,S2,D1))
o=pd.DataFrame(out).T; o.index.name='delivery_utc'
p=p.join(o); p.to_parquet('/tmp/sfd/master2.parquet')
y=p.realised_price_eur_mwh
print('DA recon err', (p.da_re-p.day_ahead_price_eur_mwh).abs().describe())
for k in ['day_ahead_price_eur_mwh','r_R','r_RL','r_RLT']:
    e=(y-p[k]).dropna(); print(k,'corr %.4f mae %.2f rmse %.2f bias %.2f'%(np.corrcoef(y.dropna(),p.loc[y.notna(),k])[0,1],e.abs().mean(),np.sqrt((e**2).mean()),e.mean()))
