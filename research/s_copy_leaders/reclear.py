"""Exact curve re-clear of copy legs, summer 2027 (curves to 2027-09-18 overlap with team data), k 0.02/0.028."""
import importlib.util, json
from pathlib import Path
import numpy as np, pandas as pd
ROOT=Path('/home/dev/projects/personal/second-foundation-quant')
spec=importlib.util.spec_from_file_location('rc',ROOT/'research/rhat_mm_verify/reclear.py'); rc=importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
L=pd.read_parquet('legs_hourly.parquet'); L=L.set_index(['day','h'])
NAMES=['CP_EQF','CP_G2','CP_TOP3']
H=pd.concat([pd.read_csv('/tmp/sfk/full_r3.csv',usecols=['delivery_utc','market.day_ahead_price_eur_mwh','market.spread_eur_mwh'])]).dropna()
t=pd.to_datetime(H.delivery_utc,utc=True); RT=dict(zip(zip(t.dt.strftime('%Y-%m-%d'),t.dt.hour),H['market.day_ahead_price_eur_mwh']+H['market.spread_eur_mwh']))
books,nets=rc.own_books(); cf=rc.curves(); mkt=lambda q: [("buy",1200.0,q)] if q>0 else [("sell",-500.0,-q)]
rows=[]
for day,f in sorted(cf.items()):
    if day not in books or not ('2027-04-01'<=day<'2027-09-19'): continue
    for pr in json.loads(Path(f).read_text())['products']:
        ts=pd.Timestamp(pr['delivery_start']).tz_convert('UTC'); key=(day,ts.hour)
        if key not in RT or key not in L.index: continue
        pp=np.asarray(pr['price_eur_mwh'],float); S=np.asarray(pr['cumulative_supply_mw'],float); D=np.asarray(pr['cumulative_demand_mw'],float)
        live=books[day].get(ts.hour,[]); q_own=nets[day].get(ts.hour,0.0); Sb,Db=rc.strip(pp,S,D,live)
        q0,cp0=rc.reclear(pp,Sb,Db,live); rec=dict(day=day,h=ts.hour,rt=RT[key],q_own=q_own,**{'OWN|q':q0,'OWN|cp':cp0})
        for n in NAMES:
            lv=L.loc[key,n]; lv=0.0 if not np.isfinite(lv) else lv
            leg=float(np.clip(q_own+lv,-180,180)-q_own)
            rec[n+'|q'],rec[n+'|cp']=(q0,cp0) if abs(leg)<0.1 else rc.reclear(pp,Sb,Db,live+mkt(leg))
        rows.append(rec)
R=pd.DataFrame(rows); R.to_parquet('reclear.parquet'); print('rows',len(R),R.day.min(),R.day.max(),'selfcheck',(abs(R['OWN|q']-R.q_own)<0.5).mean().round(3))
def daily(n,k): q,cp=R[n+'|q'],R[n+'|cp']; return (q*(R.rt-k*(q-R.q_own)-cp)).groupby(R.day).sum()
for k in (0.02,0.028):
    b=daily('OWN',k)
    for n in NAMES:
        x=daily(n,k)-b; mo=x.groupby(x.index.str[:7]).mean()
        print(f"k{k} {n:8s} n{len(x)} {x.mean():+6.0f}/d t{x.mean()/x.std()*np.sqrt(len(x)):+.2f} ex5 {x.sort_values().iloc[:-5].mean():+.0f} worst {x.min():+.0f} mo+ {(mo>0).sum()}/{len(mo)} [{' '.join(f'{v/1e3:+.1f}' for v in mo)}]")
