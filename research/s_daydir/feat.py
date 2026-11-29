"""Daily gate-legal features + targets. Output feat.parquet."""
import json,numpy as np,pandas as pd
S='/tmp/sfk/'
def arr(c):
    return np.array([(json.loads(x)+[np.nan]*4)[:4] if isinstance(x,str) else [np.nan]*4 for x in c],float)/1e3
def L(p,lp=None):
    h=pd.read_csv(S+p,low_memory=False); t=pd.to_datetime(h.delivery_utc,utc=True)
    o=pd.DataFrame({'t':t,'day':t.dt.strftime('%Y-%m-%d'),'h':t.dt.hour,
      'da':h['market.day_ahead_price_eur_mwh'],'s':h['market.spread_eur_mwh'],'q0':h['team.net_energy_mwh'],
      'sr':h['forecasts.solar.realised_mw']/1e3,'sd':h['forecasts.solar.da_view_mw']/1e3,
      'wr':h['forecasts.wind.realised_mw']/1e3,'wd':h['forecasts.wind.da_view_mw']/1e3})
    for k in ['wind','solar']:
        F=arr(h[f'forecasts.{k}.forecasters_mw']); o[k[0]+'pm']=np.nanmean(F,1); o[k[0]+'ps']=np.nanstd(F,1)
    if 'forecasts.load.forecasters_mw' in h:
        F=arr(h['forecasts.load.forecasters_mw']); o['lpm']=np.nanmean(F,1); o['lps']=np.nanstd(F,1); o['ld']=h['forecasts.load.da_view_mw']/1e3
    return o
def loadf(p):
    h=pd.read_csv(S+p); t=pd.to_datetime(h.delivery_utc,utc=True); F=arr(h['forecasts.load.forecasters_mw'])
    return pd.DataFrame({'t':t,'lpm':np.nanmean(F,1),'lps':np.nanstd(F,1),'ld':h['forecasts.load.da_view_mw']/1e3})
H=pd.concat([L('full_r2.csv'),L('full_r3.csv'),L('r3_tail.csv')]).drop_duplicates('t',keep='last')
LD=pd.concat([loadf('load_r2.csv'),loadf('load_r3.csv')]+[L('r3_tail.csv')[['t','lpm','lps','ld']]]).drop_duplicates('t',keep='last')
H=H.drop(columns=['lpm','lps','ld'],errors='ignore').merge(LD,on='t',how='left').sort_values('t').reset_index(drop=True)
H.to_parquet('hourly.parquet')
mid=H.h.between(10,15)
g=H.groupby('day'); gm=H[mid].groupby('day')
D=pd.DataFrame({'Yd':g.s.sum(),'Ym':gm.s.sum(),'n':g.s.count(),
 'wpm':g.wpm.mean(),'wps':g.wps.mean(),'wdv':(g.wd.mean()-g.wpm.mean()),
 'spm':g.spm.mean(),'sps':g.sps.mean(),'sdv':g.sd.mean()-g.spm.mean(),
 'smid':gm.spm.mean(),'smdv':gm.sd.mean()-gm.spm.mean(),
 'lpm':g.lpm.mean(),'lps':g.lps.mean(),'ldv':g.ld.mean()-g.lpm.mean(),
 'da_lvl':g.da.mean(),'da_mid':gm.da.mean(),
 'serr':gm.sr.mean()-gm.sd.mean(),'werr':g.wr.mean()-g.wd.mean()})
D['rl']=D.lpm-D.wpm-D.spm
D.index=pd.to_datetime(D.index)
D=D.asfreq('D')
# lagged (D-1 DA, realised lag>=2)
D['da1']=D.da_lvl.shift(1); D['dash1']=(D.da_mid-D.da_lvl).shift(1)
D['b3']=D.serr.shift(2).rolling(3,min_periods=2).mean(); D['b7']=D.serr.shift(2).rolling(7,min_periods=4).mean()
D['wb3']=D.werr.shift(2).rolling(3,min_periods=2).mean()
D['wkd']=(D.index.dayofweek>=5).astype(float)
doy=D.index.dayofyear; D['sdoy']=np.sin(2*np.pi*doy/365.25); D['cdoy']=np.cos(2*np.pi*doy/365.25)
D=D.drop(columns=['da_lvl','da_mid'])
D.to_parquet('feat.parquet'); print(D.dropna().shape, D.index.min(), D.index.max())
print(D[['Yd','Ym','serr','werr']].corr().round(2))
