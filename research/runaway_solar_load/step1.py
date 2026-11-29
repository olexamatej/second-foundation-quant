import pandas as pd, numpy as np
D='data/lead180_runaway/'
td=pd.read_parquet(D+'teams_day.parquet'); h=pd.read_parquet(D+'hours.parquet')
h['day']=pd.to_datetime(h['day'])
td['day']=pd.to_datetime(td['day'])
comp=h.groupby('day')[['spread','c_wind','c_solar','c_load','c_thermal','c_residual']].sum()
# midday solar component (hours 9-15) and long-on-solar exposures
pv=td.pivot(index='day',columns='team',values='pnl')
T={'EQF':'Els Quantre Fantàstics','Meow':'Meow','us':'bahnaci.cz'}
X=comp.join(pv[[v for v in T.values()]])
def oos_r2(y,x):
    # expanding-window OOS: fit on days < d (min 40)
    pr=[];ys=[]
    for i in range(40,len(y)):
        xa=np.c_[np.ones(i),x[:i]];b=np.linalg.lstsq(xa,y[:i],rcond=None)[0]
        pr.append(np.r_[1,x[i]]@b);ys.append(y[i])
    pr=np.array(pr);ys=np.array(ys)
    return 1-((ys-pr)**2).sum()/((ys-ys.mean())**2).sum()
for win,(a,b) in {'all':('2026-11-23','2027-09-18'),'pre05-15':('2026-11-23','2027-05-14'),'run05-15+':('2027-05-15','2027-09-18')}.items():
    S=X.loc[a:b]
    print('==',win,len(S))
    for k,t in T.items():
        y=S[t].values
        cs={c:np.corrcoef(y,S[c])[0,1] for c in ['spread','c_wind','c_solar','c_load','c_thermal','c_residual']}
        xs=S[['c_solar','c_load']].values; xw=S[['c_wind']].values; xall=S[['c_wind','c_solar','c_load','c_thermal','c_residual']].values
        # in-sample R2 solar+load
        xa=np.c_[np.ones(len(y)),xs];bb=np.linalg.lstsq(xa,y,rcond=None)[0];r2=1-((y-xa@bb)**2).sum()/((y-y.mean())**2).sum()
        print(k,' '.join(f'{c}:{v:+.2f}' for c,v in cs.items()),f'| IS R2 sol+load {r2:.3f} beta {bb[1:].round(0)} | OOS R2 sol+load {oos_r2(y,xs):.3f} wind {oos_r2(y,xw):.3f} all5 {oos_r2(y,xall):.3f}')
