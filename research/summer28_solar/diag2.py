import numpy as np, pandas as pd
L=pd.read_parquet('/tmp/ss28/work/live.parquet')
A=pd.read_parquet  # noqa
import glob
fs=sorted(glob.glob('/home/lufy/hackathons/second-foundation/second-foundation-quant/data/history/*/prices_hourly/*.parquet'))
H=pd.concat([pd.read_parquet(f) for f in fs]); H['t']=pd.to_datetime(H.delivery_utc,utc=True)
W=np.array([0.366,0.069,0.377,0.188])
Ha=pd.DataFrame({'t':H.t,'round':'arch','da':H.day_ahead_price_eur_mwh,'rt':H.realised_price_eur_mwh,'spread':H.spread_eur_mwh})
for i in range(4): Ha[f'solar_p{i+1}']=H[f'solar_forecaster_{i+1}'].values
Ha['solar_dav']=Ha[[f'solar_p{i}' for i in range(1,5)]].values@W; Ha['solar_act']=H.solar_mw.values; Ha['solar_inst']=H.solar_installed_mw.values
Wl=np.array([.25]*4); Ww=np.array([0.664,0.212,0.054,0.07])
for tech,col,w in [('wind','wind',Ww),('load','load',Wl)]:
    for i in range(4): Ha[f'{tech}_p{i+1}']=H[f'{tech}_forecaster_{i+1}'].values
    Ha[f'{tech}_dav']=Ha[[f'{tech}_p{i}' for i in range(1,5)]].values@w
Ha['wind_act']=H.wind_mw.values; Ha['load_act']=H.demand_mw.values
Ha['t']=pd.to_datetime(Ha.t,utc=True).dt.as_unit('ns'); L['t']=pd.to_datetime(L.t,utc=True).dt.as_unit('ns')
D=pd.concat([Ha,L],ignore_index=True); D['t']=pd.to_datetime(D.t,utc=True)
D['m']=D.t.dt.month; D['h']=D.t.dt.hour; D['y']=D.t.dt.year; D['d']=D.t.dt.normalize()
D['serr']=D.solar_act-D.solar_dav; D['werr']=D.wind_act-D.wind_dav; D['lerr']=D.load_act-D.load_dav
D.to_parquet('/tmp/ss28/work/all.parquet')
S=D[D.m.between(4,9)&D.h.between(5,18)&(D.solar_dav>500)]
print('=== summer daytime (solar_dav>500): MAE by provider and dav, by year')
rows=[]
for y,g in S.groupby('y'):
    r={'y':y,'n':len(g),'dav':(g.solar_act-g.solar_dav).abs().mean(),'bias_dav':(g.solar_act-g.solar_dav).mean()}
    for i in range(1,5): r[f'p{i}']=(g.solar_act-g[f'solar_p{i}']).abs().mean()
    r['mean4']=(g.solar_act-g[[f'solar_p{i}' for i in range(1,5)]].mean(1)).abs().mean()
    r['med4']=(g.solar_act-g[[f'solar_p{i}' for i in range(1,5)]].median(1)).abs().mean()
    # spread slope on solar err
    x=g.serr; yv=g.spread; ok=x.notna()&yv.notna()
    r['slope_spread_serr']=np.polyfit(x[ok],yv[ok],1)[0]; r['corr']=np.corrcoef(x[ok],yv[ok])[0,1]
    r['corr_werr']=np.corrcoef(g.werr[ok],yv[ok])[0,1]; r['corr_lerr']=np.corrcoef(g.lerr[ok],yv[ok])[0,1]
    r['sd_spread']=yv.std()
    rows.append(r)
print(pd.DataFrame(rows).round(4).to_string())
print('=== provider dev from dav vs solar error corr (summer daytime)')
rows=[]
for y,g in S.groupby('y'):
    r={'y':y}
    for i in range(1,5):
        x=g[f'solar_p{i}']-g.solar_dav; ok=x.notna()&g.serr.notna()
        r[f'c_err_p{i}']=np.corrcoef(x[ok],g.serr[ok])[0,1]
        r[f'c_spr_p{i}']=np.corrcoef(x[ok],g.spread[ok])[0,1]
    rows.append(r)
print(pd.DataFrame(rows).round(3).to_string())
