import importlib.util,json,numpy as np,pandas as pd
from pathlib import Path
ROOT=Path('/home/dev/projects/personal/second-foundation-quant')
sp=importlib.util.spec_from_file_location('rc',ROOT/'research/rhat_mm_verify/reclear.py'); rc=importlib.util.module_from_spec(sp); sp.loader.exec_module(rc)
P=pd.read_parquet('pred.parquet')[['pd']]; Pd={d.strftime('%Y-%m-%d'):v for d,v in P.pd.items()}
Pp=dict(zip(Pd.keys(),np.roll(np.array(list(Pd.values())),37)))
H=pd.read_parquet('hourly.parquet').set_index(['day','h'])
books,nets=rc.own_books(); cf=rc.curves()
def mkt(q): return [] if abs(q)<0.1 else [('buy',1200.,q)] if q>0 else [('sell',-500.,-q)]
rows=[]
for day,f in sorted(cf.items()):
    if not('2026-04-01'<=day<'2026-10-01' or '2027-04-01'<=day<'2027-10-01') or day not in books: continue
    cap=180. if day>=rc.R180 else 60.
    for pr in json.loads(Path(f).read_text())['products']:
        t=pd.Timestamp(pr['delivery_start']).tz_convert('UTC'); h=t.hour
        if (day,h) not in H.index or not np.isfinite(Pd.get(day,np.nan)): continue
        r=H.loc[(day,h)]; rt=r.da+r.s
        pp=np.asarray(pr['price_eur_mwh'],float); S=np.asarray(pr['cumulative_supply_mw'],float); D=np.asarray(pr['cumulative_demand_mw'],float)
        Sb,Db=rc.strip(pp,S,D,books[day].get(h,[])); q0=nets[day].get(h,0.0)
        rec=dict(day=day,h=h,rt=rt)
        for n,pv in (('B',None),('R',Pd[day]),('P',Pp.get(day,0.))):
            qt=q0 if pv is None else float(np.clip(q0+np.clip(2*pv/24,-60,60),-cap,cap))
            q,cp=rc.reclear(pp,Sb,Db,mkt(qt)); rec[n]=q*(rt-cp)
        rows.append(rec)
R=pd.DataFrame(rows); R.to_parquet('reclear.parquet')
for era,a,b,sc in (('S26x3','2026-04','2026-10',3),('S27','2027-04','2027-10',1)):
    x=R[(R.day>=a)&(R.day<b)]; g=x.groupby('day')
    for n in ('R','P'):
        d=(g[n].sum()-g.B.sum())*sc; ex=d.drop(d.nlargest(5).index).mean(); mo=d.groupby(d.index.str[:7]).sum()
        print(era,n,f'n{len(d)} {d.mean():+.0f} t{d.mean()/d.std()*np.sqrt(len(d)):+.2f} ex5 {ex:+.0f} worst {d.min():+.0f} mo{(mo>0).sum()}+/{(mo<0).sum()}-')
