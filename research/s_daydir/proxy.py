import numpy as np,pandas as pd
H=pd.read_parquet('hourly.parquet'); P=pd.read_parquet('pred.parquet')[['pd','pm']]
H['dd']=pd.to_datetime(H.day); H=H.merge(P,left_on='dd',right_index=True,how='left')
Q0=H.groupby('day').q0.sum(); 
print('corr(pred_d, live daily net q0):',{w:round(np.corrcoef(*pd.concat([P.pd,Q0.set_axis(pd.to_datetime(Q0.index))],axis=1).dropna()[lambda x:(x.index>=a)&(x.index<b)].values.T)[0,1],3) for w,(a,b) in {'S26':('2026-04','2026-10'),'S27':('2027-04','2027-10')}.items()})
def st(x):
    x=x.dropna(); n=len(x); m=x.mean(); t=m/x.std()*np.sqrt(n) if n>2 else np.nan
    ex=x.drop(x.nlargest(5).index).mean(); mo=x.groupby(x.index.str[:7]).sum()
    return f'n{n:3d} {m:+7.0f} t{t:+5.2f} ex5 {ex:+6.0f} worst {x.min():+7.0f} mo{(mo>0).sum()}+/{(mo<0).sum()}-'
W={'S26':('2026-04-01','2026-10-01'),'S27':('2027-04-01','2027-10-01'),'M28':('2028-03-01','2028-04-01'),'W26/27':('2026-10-01','2027-04-01'),'new60':('2028-01-19','2028-04-01')}
def run(H,tag):
  for leg,c,hrs,dv in (('D','pd',range(24),24),('M','pm',range(10,16),6)):
    for g in (2,4):
      for K in (0.0195,0.03):
        x=H[H.h.isin(hrs)].copy(); cap=60.0
        x['dq']=np.clip(g*x[c]/dv,-cap,cap)
        x['inc']=x.dq*x.s-K*x.dq*(x.q0+x.dq)
        d=x.groupby('day').inc.sum()
        # scale R2 era (60MW) x3 per brief
        print(tag,leg,f'g{g} K{K}',' | '.join(f'{w} {st(d[(d.index>=a)&(d.index<b)])}' for w,(a,b) in W.items() if w in('S26','S27','M28')))
run(H,'REAL')
# placebo: circular shift of prediction by 37 days
Pp=P.copy(); Pp[:]=np.roll(P.values,37,axis=0)
Hp=H.drop(columns=['pd','pm']).merge(Pp,left_on='dd',right_index=True,how='left'); run(Hp,'PLAC')
