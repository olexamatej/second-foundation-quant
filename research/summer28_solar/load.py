import json, numpy as np, pandas as pd
from pathlib import Path
RAW = Path('/tmp/ss28/raw')
def arr(s):
    return np.array([json.loads(x) if isinstance(x,str) and x.startswith('[') else [np.nan]*4 for x in s], float)
def load_live():
    fr=[]
    for r in ['r1','r2','r3']:
        d=pd.read_csv(RAW/f'{r}.csv', low_memory=False); d['round']=r; fr.append(d)
    d=pd.concat(fr, ignore_index=True)
    d['t']=pd.to_datetime(d['delivery_utc'], utc=True)
    out=pd.DataFrame({'t':d['t'],'round':d['round'],'cap':d['capacity_phase_mw'],
        'da':d['market.day_ahead_price_eur_mwh'],'rt':d['market.realised_price_eur_mwh'],'spread':d['market.spread_eur_mwh'],
        'pnl':d['team.pnl_eur'],'net':d['team.net_energy_mwh'],'opnl':d['oracle.pnl_eur'],'strategy':d['strategy']})
    for tech in ['solar','wind','load']:
        P=arr(d[f'forecasts.{tech}.forecasters_mw'])
        for i in range(4): out[f'{tech}_p{i+1}']=P[:,i]
        out[f'{tech}_dav']=d[f'forecasts.{tech}.da_view_mw']; out[f'{tech}_act']=d[f'forecasts.{tech}.realised_mw']
    out['th_ann']=d['forecasts.thermal.announced_mw']; out['th_av']=d['forecasts.thermal.available_mw']
    out=out.drop_duplicates('t', keep='last').sort_values('t').reset_index(drop=True)
    return out
def load_arch():
    root=Path('/home/lufy/hackathons/second-foundation/second-foundation-quant/data/history')
    files=sorted(root.glob('*/prices_hourly/*.parquet'))
    d=pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    return d
if __name__=='__main__':
    L=load_live(); L.to_parquet('/tmp/ss28/work/live.parquet')
    print(L.shape, L.t.min(), L.t.max()); print(L.isna().mean().round(3).to_dict())
    A=load_arch(); print(A.shape); print(list(A.columns))
