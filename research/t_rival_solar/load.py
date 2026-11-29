import json,numpy as np,pandas as pd
S='/tmp/sfk/'
def L(p):
    h=pd.read_csv(S+p,low_memory=False); t=pd.to_datetime(h.delivery_utc,utc=True)
    o=pd.DataFrame({'day':t.dt.strftime('%Y-%m-%d'),'h':t.dt.hour,'dow':t.dt.dayofweek,
      'sr':h['forecasts.solar.realised_mw']/1e3,'sd':h['forecasts.solar.da_view_mw']/1e3,
      'wr':h['forecasts.wind.realised_mw']/1e3,'wd':h['forecasts.wind.da_view_mw']/1e3,
      'da':h['market.day_ahead_price_eur_mwh'],'s':h['market.spread_eur_mwh'],'q0':h['team.net_energy_mwh'],
      'cap':h.get('capacity_phase_mw',np.nan)})
    for k in ['wind','solar']:
        f=h[f'forecasts.{k}.forecasters_mw'].apply(lambda x: json.loads(x) if isinstance(x,str) else [np.nan]*4)
        F=np.array([ (v+[np.nan]*4)[:4] for v in f],float)/1e3
        for i in range(4): o[f'{k[0]}f{i}']=F[:,i]
    return o
def hourly():
    h=pd.concat([L('full_r2.csv'),L('full_r3.csv'),L('r3_live.csv'),L('r3_tail.csv')]).drop_duplicates(['day','h'],keep='last').sort_values(['day','h']).reset_index(drop=True)
    h['se']=h.sr-h.sd; h['we']=h.wr-h.wd
    return h
def rivals():
    d=json.load(open(S+'teams30.json')); cs=d['cumulative_series']; days=cs['days']
    return pd.DataFrame({r['team_name']:pd.Series(r['daily'],index=days[:len(r['daily'])]) for r in cs['rivals']+[cs['us']]})
