import numpy as np,pandas as pd,runpy,io,contextlib
with contextlib.redirect_stdout(io.StringIO()): g=runpy.run_path('analyze.py')
d=g['d']; pA=g['pA']; pF=g['pF']; nw=g['nw_t']; daily=g['daily']; sa=g['sp_agg']; sl=g['sp_lin']; qc=g['q_crowd']
out=[]
def P(*a): print(*a); out.append(' '.join(map(str,a)))
Ks=[0.0195,0.045,0.066,0.085,0.11,0.13,0.17,0.22,0.30]
for lab,x in [('OOS Apr-Aug, UTC 03-06 hours',d[d.half2&d.hour.between(3,6)]),('all test days (agg f in-sample), UTC 03-06',d[d.hour.between(3,6)]),('OOS Apr-Aug, other hours at cap 60 K .085 (60 MW phase)',d[d.half2&~d.hour.between(3,6)])]:
    x=x.reset_index(drop=True); S=x.prod_S_final.values; fp=pA if 'OOS' in lab else pF
    caps=[180] if 'UTC 03' in lab else [60]
    P('\n==',lab,' days',x.day.nunique(),' mean|S|',round(np.abs(S).mean(),1))
    for C in caps:
        rows={}
        for K in Ks:
            q=np.clip(S/(2*K),-C,C); T={'agg':sa(x,q,fp),'lin.066':sl(x,q,.066),'lin.0845':sl(x,q,.0845),'lin.13':sl(x,q,.13)}
            rows[K]={k:daily(x,q*v) for k,v in T.items()}
        q=qc(S,np.full(len(x),d.Noth.mean()),C,fp); T={'agg':sa(x,q,fp),'lin.066':sl(x,q,.066),'lin.0845':sl(x,q,.0845),'lin.13':sl(x,q,.13)}; rows['crowdmean']={k:daily(x,q*v) for k,v in T.items()}
        q0=np.clip(S/(2*.0195),-60,60); Tz={'agg':sa(x,q0,fp),'lin.066':sl(x,q0,.066),'lin.0845':sl(x,q0,.0845),'lin.13':sl(x,q0,.13)}; rows['prod60']={k:daily(x,q0*v) for k,v in Tz.items()}
        best={k:max(r[k].mean() for r in rows.values()) for k in Tz}
        P(f'cap {C}: rule -> EUR/day agg | lin.066 | lin.0845 | lin.13 ; t vs prod K.0195 cap {C} (agg, lin.0845); max regret over {{agg,lin.0845,lin.13}}')
        for K,r in rows.items():
            ref=rows[0.0195]; reg=max(best[k]-r[k].mean() for k in ('agg','lin.0845','lin.13'))
            P(f'  {str(K):10s}',' '.join(f'{r[k].mean():8.0f}' for k in ('agg','lin.066','lin.0845','lin.13')),' t:',' '.join(f'{nw((r[k]-ref[k]).values):+5.1f}' if K!=0.0195 else '  -  ' for k in ('agg','lin.0845')),' regret',round(reg))
open('c180_out.txt','w').write('\n'.join(out))
