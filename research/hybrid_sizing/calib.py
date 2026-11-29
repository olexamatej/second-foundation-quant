import numpy as np,pandas as pd,runpy,io,contextlib
with contextlib.redirect_stdout(io.StringIO()): g=runpy.run_path('analyze.py')
d=g['d']; f=g['f']; pF=g['pF']; pA=g['pA']; nw=g['nw_t']; daily=g['daily']
d['s0cf']=d.spread_eur_mwh-(f(d.N,pF)-f(d.N-d.sell,pF))   # zero-own spread under agg model
out=[]
def P(*a): print(*a); out.append(' '.join(map(str,a)))
for nm,x in [('train Oct-Mar',d[~d.half2]),('test Apr-Aug',d[d.half2])]:
    for sig in ('prod_S_final','prod_s_struct'):
        b=np.polyfit(x[sig],x.s0cf,1); xs=x[sig].clip(-40,40); bw=np.polyfit(xs,x.s0cf.clip(-100,100),1)
        P(nm,sig,'slope',round(b[0],3),'winsor slope',round(bw[0],3),'corr',round(x[sig].corr(x.s0cf),3))
x=d[~d.half2]; x=x.assign(bin=pd.qcut(x.prod_S_final,10,duplicates='drop')); P(x.groupby('bin',observed=True).agg(S=('prod_S_final','mean'),sp=('s0cf','mean')).round(2).to_string())
# calibrated sizing on test half: q = clip(beta*S/(2K)), beta from train
T=d[d.half2].reset_index(drop=True); beta=np.polyfit(d[~d.half2].prod_S_final,d[~d.half2].s0cf,1)
P('beta,alpha train',beta)
for C in (60,180):
  for K in (0.0195,0.0845):
    for lab,Ss in [('raw',T.prod_S_final.values),('calibrated',beta[0]*T.prod_S_final.values+beta[1])]:
        q=np.clip(Ss/(2*K),-C,C)
        P(f'cap {C} K {K} {lab}: agg',round(daily(T,q*g['sp_agg'](T,q,pA)).mean()),' lin.0845',round(daily(T,q*g['sp_lin'](T,q,.0845)).mean()),' lin.13',round(daily(T,q*g['sp_lin'](T,q,.13)).mean()),'mean|q|',round(np.abs(q).mean(),1))
open('calib_out.txt','w').write('\n'.join(out))
