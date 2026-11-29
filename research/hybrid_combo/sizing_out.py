import pandas as pd,numpy as np,pickle
exec(open('analyze.py').read().split("cands=['C1'")[0].split("T=d[test].copy()")[0].split("out={k")[0]) if False else None
T=pd.read_pickle('/tmp/hybrid_T.pkl')
def nw_t(x,L=7):
    x=np.asarray(x,float); n=len(x); mu=x.mean(); e=x-mu; v=(e@e)/n
    for l in range(1,L+1): v+=2*(1-l/(L+1))*(e[l:]@e[:-l])/n
    return mu/np.sqrt(v/n)
def dpnl(S,cap,K,mode):
    s=T.spread.to_numpy()
    q=np.where(mode=='sign',cap,np.minimum(cap,np.abs(S)/(2*K)))
    h=q*(np.sign(S)*s-K*q); return pd.Series(h,index=T.day.values).groupby(level=0).sum()
rows=[]
for c in ['C5','C2','SFINAL']:
    S=T[c].to_numpy()
    for cap in (60,180):
        for K in (0.0195,0.066,0.085):
            for mode in ('sign','prop'):
                dp=dpnl(S,cap,K,mode)
                ref=dpnl(T.SFINAL.to_numpy(),cap,K,'prop')
                rows.append(dict(cand=c,cap=cap,K=K,mode=mode,net=dp.mean(),t=nw_t(dp.values),t_vs_sfinal_prop=nw_t((dp-ref).values) if c!='SFINAL' or mode!='prop' else np.nan))
r=pd.DataFrame(rows);r.to_csv('out/sizing.csv',index=False)
print(r.round(2).to_string())
# recipe hourly
O=T[['delivery_utc','day','month','spread','e_solar','e_wind','e_load','e_thermal','s_struct','SFINAL','C2','C3','C5','CRA']].rename(columns={'C2':'recipe_S','SFINAL':'prod_s_final','CRA':'cr_spread_a','C3':'hybrid_c3','C5':'blend_c5'})
O.to_parquet('out/recipe_hourly.parquet',index=False); print(O.shape)
