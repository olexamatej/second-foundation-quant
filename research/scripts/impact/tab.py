import pandas as pd, numpy as np
pd.set_option('display.width',250); pd.set_option('display.max_columns',40)
r=pd.read_parquet('/tmp/impact/imp.parquet')
V=[5,10,20,40,60,90,120,180,250,360]
print('== overall (EUR/MWh adverse) ==')
for side in 'bs':
    cols=[f'{side}{v}' for v in V]
    q=r[cols].quantile([.1,.25,.5,.75,.9]).T; q['mean']=r[cols].mean(); q['P(0)']=(r[cols]==0).mean()
    q.index=V; print('BUY' if side=='b' else 'SELL'); print(q.round(3))
print('== median by hour ==')
for side in 'bs':
    t=r.groupby('hour')[[f'{side}{v}' for v in [20,60,120,180]]].median(); t2=r.groupby('hour')[[f'{side}{v}' for v in [20,60,180]]].mean().add_suffix('_mean')
    print('BUY' if side=='b' else 'SELL'); print(pd.concat([t,t2],axis=1).round(2).T.to_string())
print('== by DA price bucket, 60/180 median ==')
r['pb']=pd.cut(r.da,[-1e9,0,30,60,90,120,150,200,1e9])
print(r.groupby('pb',observed=True)[['b60','b180','s60','s180']].agg(['median','mean']).round(2))
print(r.groupby('pb',observed=True).size())
print('== spread abs distr by hour ==')
print(r.groupby('hour').spread_eur_mwh.agg(lambda x: x.abs().median()).round(1).to_string())
print(r.spread_eur_mwh.abs().describe())
