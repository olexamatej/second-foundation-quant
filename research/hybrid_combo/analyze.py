import pandas as pd, numpy as np
B='/home/lufy/hackathons/second-foundation/second-foundation-quant/'
P=pd.read_parquet(B+'research/cleanroom_vs_prod/out/prod_extras1.parquet')
R=pd.read_parquet(B+'../cleanroom/data/r2/hourly.parquet')
o=pd.read_parquet(B+'../cleanroom/components/integrated/oos_preds.parquet'); o=o[o['drop']=='none']
J=pd.read_parquet(B+'research/cleanroom_vs_prod/out/joined_hourly.parquet')
d=P.merge(R[['delivery_utc','solar_mw','wind_mw','demand_mw','thermal_available_mw','spread_eur_mwh']],on='delivery_utc')
d['rS']=(d.solar_mw-d.solar_da)/1e3; d['rW']=(d.wind_mw-d.wind_da)/1e3; d['rD']=(d.demand_mw-d.load_da)/1e3
d['rT']=np.minimum(d.thermal_available_mw-d.thermal_announced,0)/1e3
d=d.merge(o[['delivery_utc','zS','zW','zD','zT','spread_a']],on='delivery_utc',how='left')
d['spread']=d.spread_eur_mwh
d=d.sort_values('delivery_utc').reset_index(drop=True)
d['month']=d.delivery_utc.dt.strftime('%Y-%m')
d['dts']=pd.to_datetime(d.day)
test=d.zS.notna()
months=sorted(d[test].month.unique())
RK=['rS','rW','rD','rT']
def ols(X,y):
    return np.linalg.lstsq(X,y,rcond=None)[0]
def fitc(tr):
    X=np.c_[np.ones(len(tr)),tr[RK].to_numpy()]; return ols(X,tr.spread.to_numpy())
def beta(tr,z,r):
    m=tr[z].notna()
    if m.sum()<500: return 1.0
    x=tr.loc[m,z].to_numpy(); y=tr.loc[m,r].to_numpy()
    return float(np.clip((x*y).sum()/(x*x).sum(),0,1))
out={k:pd.Series(np.nan,index=d.index) for k in ['c1','c2','c3','c4','c7']}
coefs=[]
for m in months:
    first=d[d.month==m].dts.min()
    tr=d[d.dts<first]; te=d.month==m
    c=fitc(tr)[1:]
    # candidate 2
    E=d.loc[te,['e_solar','e_wind','e_load','e_thermal']].to_numpy()
    out['c2'][te]=E@c
    # candidate 3 inputs
    bias_w=(tr.e_wind-tr.rW).mean()
    Wm=0.5*(d.loc[te,'zW']+(d.loc[te,'e_wind']-bias_w))
    Z=np.c_[d.loc[te,'zS'],Wm,d.loc[te,'zD'],d.loc[te,'e_thermal']]
    out['c3'][te]=Z@c
    # candidate 4: betas. predictors available in training: cr z only on prior test days; prod e on all
    trz=tr.copy(); trz['Wm']=0.5*(trz.zW+(trz.e_wind-bias_w))
    bs=[beta(trz,'zS','rS'),beta(trz,'Wm','rW'),beta(trz,'zD','rD'),beta(trz,'e_thermal','rT')]
    out['c4'][te]=(Z*np.array(bs))@c
    # candidate 7: intercept re-estimated on training predicted z (only prior test days have cr z)
    trm=trz[trz.zS.notna()]
    if len(trm)>=500:
        Zt=np.c_[trm.zS,trm.Wm,trm.zD,trm.e_thermal]; c0=(trm.spread-Zt@c).mean()
    else:
        Et=tr[['e_solar','e_wind','e_load','e_thermal']].to_numpy(); c0=(tr.spread-Et@c).mean()
    out['c7'][te]=Z@c+c0
    coefs.append(dict(month=m,c0=fitc(tr)[0],cS=c[0],cW=c[1],cD=c[2],cT=c[3],bS=bs[0],bW=bs[1],bD=bs[2],bT=bs[3],c7_c0=c0,bias_w=bias_w,ntr=len(tr)))
T=d[test].copy()
for k in out: T[k]=out[k][test]
T['C1']=T.s_struct; T['C2']=T.c2; T['C3']=T.c3; T['C4']=T.c4; T['C5']=0.5*T.c3+0.5*T.s_struct; T['C7']=T.c7
T['SFINAL']=T.s_final; T['CRA']=T.spread_a
pd.DataFrame(coefs).to_csv('out/fold_coefs.csv',index=False)
print(pd.DataFrame(coefs).round(3).to_string())
def nw_t(x,L=7):
    x=np.asarray(x,float); n=len(x); mu=x.mean(); e=x-mu
    v=(e@e)/n
    for l in range(1,L+1):
        v+=2*(1-l/(L+1))*(e[l:]@e[:-l])/n
    return mu/np.sqrt(v/n)
def pnl_h(S,spr,cap,K):
    if K is None: return cap*np.sign(S)*spr
    q=np.minimum(cap,np.abs(S)/(2*K)); return q*(np.sign(S)*spr-K*q)
def daily(T,x): return pd.Series(x,index=T.day.values).groupby(level=0).sum()
def summ(name,S,K,cap):
    dp=daily(T,pnl_h(S,T.spread.to_numpy(),cap,K))
    mo=dp.groupby(T.groupby('day').month.first().reindex(dp.index).values).mean()
    return dp,mo
def stats(S):
    s=T.spread.to_numpy(); nz=S!=0
    return dict(skill=100*(1-((s-S)**2).sum()/(s**2).sum()),corr=np.corrcoef(S,s)[0,1],hit=100*(np.sign(S[nz])==np.sign(s[nz])).mean())
cands=['C1','C2','C3','C4','C5','C7','SFINAL','CRA']
Ks=[0.0195,0.066,0.085]
rows=[];D={}
for c in cands:
    S=T[c].to_numpy(); r=dict(cand=c,**stats(S))
    dp,mo=summ(c,S,None,60); D[(c,'sign60')]=dp
    r.update(f_sign60=dp.mean(),f_t=nw_t(dp.values),f_m=f"{(mo>0).sum()}/{(mo<0).sum()}")
    for cap in (60,180):
        for K in Ks:
            dp,mo=summ(c,S,K,cap); D[(c,cap,K)]=dp
            r[f'net{cap}_K{K}']=dp.mean(); r[f't{cap}_K{K}']=nw_t(dp.values); r[f'm{cap}_K{K}']=f"{(mo>0).sum()}/{(mo<0).sum()}"
            r[f'top5x{cap}_K{K}']=dp.sort_values().iloc[:-5].mean()
    rows.append(r)
res=pd.DataFrame(rows).set_index('cand')
# paired
pr=[]
for c in cands:
    r=dict(cand=c)
    for ref in ('C1','SFINAL'):
        for cap in (60,180):
            for K in Ks:
                df=D[(c,cap,K)]-D[(ref,cap,K)]
                mo=df.groupby(T.groupby('day').month.first().reindex(df.index).values).mean()
                r[f'vs{ref}_{cap}_K{K}_t']=nw_t(df.values) if c!=ref else np.nan
                r[f'vs{ref}_{cap}_K{K}_mp']=f"{(mo>0).sum()}/{(mo<0).sum()}"
        df=D[(c,'sign60')]-D[(ref,'sign60')]; r[f'vs{ref}_sign60_t']=nw_t(df.values) if c!=ref else np.nan
    pr.append(r)
pr=pd.DataFrame(pr).set_index('cand')
res.to_csv('out/results.csv'); pr.to_csv('out/paired.csv')
pd.set_option('display.width',250)
print(res[['skill','corr','hit','f_sign60','f_t','f_m']].round(3))
for cap in (60,180):
    print(cap); print(res[[f'net{cap}_K{K}' for K in Ks]+[f't{cap}_K{K}' for K in Ks]+[f'm{cap}_K{Ks[1]}',f'top5x{cap}_K{Ks[1]}']].round(2))
print(pr[[c for c in pr.columns if c.endswith('_t')]].round(2).T.to_string())
T.to_pickle('/tmp/hybrid_T.pkl')
import pickle; pickle.dump(D,open('/tmp/hybrid_D.pkl','wb'))
