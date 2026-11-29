"""(4) variance reduction via exact curve re-clear of OUR logged book. Pre-registered configs (before results):
 MID90  : hours 08-15, scale book so max one-sided volume <= cap/2 (90 MW R3, 30 MW R2)
 MIDx0.5: hours 08-15, all order volumes x0.5
 ALL90  : all hours, one-sided volume <= cap/2
PnL = q*(rt - k*(q-q_own) - cp), k in {0, 0.02}; rt = logged DA + spread."""
import importlib.util, json, numpy as np, pandas as pd
from pathlib import Path
ROOT=Path('/home/dev/projects/personal/second-foundation-quant')
sp=importlib.util.spec_from_file_location('rc',ROOT/'research/rhat_mm_verify/reclear.py'); rc=importlib.util.module_from_spec(sp); sp.loader.exec_module(rc)
books,nets=rc.own_books(); cf=rc.curves()
M=pd.concat([pd.read_csv(f,usecols=['delivery_utc','market.day_ahead_price_eur_mwh','market.spread_eur_mwh','team.pnl_eur']) for f in ['/tmp/sfk/full_r2.csv','/tmp/sfk/full_r3.csv']]).drop_duplicates('delivery_utc',keep='last')
M['t']=pd.to_datetime(M.delivery_utc,utc=True); M=M.set_index('t'); M['rt']=M['market.day_ahead_price_eur_mwh']+M['market.spread_eur_mwh']
def capbook(o,c):
    b=sum(v for s,_,v in o if s=='buy'); s_=sum(v for s,_,v in o if s=='sell'); m=max(b,s_)
    a=1.0 if m<=c else c/m; return [(s,l,v*a) for s,l,v in o]
rows=[]
for day,f in sorted(cf.items()):
    if day not in books or not (('2026-04'<=day<'2026-10') or ('2027-04'<=day<'2027-10') or day>='2027-10'): continue
    cap=180.0 if day>=rc.R180 else 60.0
    for pr in json.loads(Path(f).read_text())['products']:
        t=pd.Timestamp(pr['delivery_start']).tz_convert('UTC'); h=t.hour
        if t not in M.index: continue
        live=books[day].get(h,[]); pp=np.asarray(pr['price_eur_mwh'],float)
        Sb,Db=rc.strip(pp,np.asarray(pr['cumulative_supply_mw'],float),np.asarray(pr['cumulative_demand_mw'],float),live)
        mid=8<=h<=15
        C={'BASE':live,'MID90':capbook(live,cap/2) if mid else live,'MIDx0.5':[(s,l,v*.5) for s,l,v in live] if mid else live,'ALL90':capbook(live,cap/2)}
        r=dict(day=day,h=h,rt=M.at[t,'rt'],da=M.at[t,'market.day_ahead_price_eur_mwh'],q_own=nets[day].get(h,0.0),act=M.at[t,'team.pnl_eur'])
        for n,o in C.items():
            q,cp=rc.reclear(pp,Sb,Db,o); r[n+'|q'],r[n+'|cp']=q,cp
        rows.append(r)
R=pd.DataFrame(rows); R.to_parquet('/tmp/sfk/eqf_risk.parquet')
def daily(n,k): q,cp=R[n+'|q'],R[n+'|cp']; return (q*(R.rt-k*(q-R.q_own)-cp)).groupby(R.day).sum()
print('sanity BASE k0 vs actual pnl: corr',round(daily('BASE',0).corr(R.groupby('day').act.sum()),3),'mean',round(daily('BASE',0).mean()),'vs',round(R.groupby('day').act.sum().mean()))
W=[('summer26 (60MW)','2026-04','2026-10'),('summer27 (180MW)','2027-04','2027-10'),('Q4-27 (180MW)','2027-10','2028')]
out=[]
for k in (0.0,0.02):
    for wl,a,b in W:
        base=daily('BASE',k); base=base[(base.index>=a)&(base.index<b)]
        for n in ['BASE','MID90','MIDx0.5','ALL90']:
            x=daily(n,k); x=x[(x.index>=a)&(x.index<b)]; dlt=x-base
            out.append(dict(k=k,win=wl,cfg=n,n=len(x),mean=round(x.mean()),sd=round(x.std()),sharpe=round(x.mean()/x.std(),3),worst=round(x.min()),
                d_mean=round(dlt.mean()),t=round(dlt.mean()/dlt.std()*np.sqrt(len(dlt)),2) if dlt.std()>0 else 0,d_sd_pct=round(100*(x.std()/base.std()-1),1)))
O=pd.DataFrame(out); O.to_csv(__file__.rsplit('/',1)[0]+'/risk_reclear.csv',index=False); print(O.to_string(index=False))
