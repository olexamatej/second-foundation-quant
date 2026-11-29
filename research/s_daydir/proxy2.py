import numpy as np,pandas as pd
H=pd.read_parquet('hourly.parquet'); P=pd.read_parquet('pred.parquet')[['pd','pm']]
H['dd']=pd.to_datetime(H.day)
def st(x):
    x=x.dropna(); n=len(x); m=x.mean(); t=m/x.std()*np.sqrt(n)
    ex=x.drop(x.nlargest(5).index).mean(); mo=x.groupby(x.index.str[:7]).sum()
    return f'n{n:3d} {m:+6.0f} t{t:+5.2f} ex5 {ex:+6.0f} wst {x.min()/1e3:+4.0f}k mo{(mo>0).sum()}+/{(mo<0).sum()}-',t
W={'S26x3':('2026-04-01','2026-10-01'),'S27':('2027-04-01','2027-10-01'),'R2oos x3':('2026-01-01','2026-11-23'),'R3':('2026-11-23','2029'),'new60':('2028-01-19','2029'),'M28':('2028-03-01','2029')}
def run(P,tag,K):
  x=H.merge(P,left_on='dd',right_index=True,how='left'); x=x[x.day>='2026-01-01']
  cap=np.where(x.day<'2026-11-23',60.,180.)
  x['dq']=np.clip(x.q0+np.clip(2*x.pd/24,-60,60),-cap,cap)-x.q0
  x['inc']=(x.dq*x.s-K*x.dq*(x.q0+x.dq))*np.where(x.day<'2026-11-23',3,1)
  d=x.groupby('day').inc.sum(); out=[];ts={}
  for w,(a,b) in W.items():
      s,t=st(d[(d.index>=a)&(d.index<b)]); out.append(f'{w} {s}'); ts[w]=t
  print(tag,K,'\n   '+'\n   '.join(out),f"\n   combined z(R2oos,R3)={(ts['R2oos x3']+ts['R3'])/np.sqrt(2):+.2f}  z(S26,S27)={(ts['S26x3']+ts['S27'])/np.sqrt(2):+.2f}")
for K in (0.0195,0.03): run(P,'REAL D g2',K)
for sh in (37,91,183):
    Pp=P.copy(); Pp[:]=np.roll(P.values,sh,axis=0); run(Pp,f'PLAC shift{sh}',0.0195)
