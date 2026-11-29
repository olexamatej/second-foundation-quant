import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',300)
K, KS = 0.028, 0.0195
t = pd.read_pickle('research/live_impact/out/crowd_table.pkl'); t['d']=pd.to_datetime(t.d)
t = t[t.d>='2025-03-15'].sort_values('t').reset_index(drop=True)
t['cap']=np.where(t.d<'2025-07-31',20.,60.); t['q']=np.clip(t.s_hat/(2*KS),-t.cap,t.cap)
t['pre']=t.S+K*t.own.fillna(0); t['p']=t.q*(t.pre-K*t.q)
t['blk']=pd.cut(t.hr,[-1,5,11,17,23],labels=['00-05','06-11','12-17','18-23'])
t['act']=t.own*t.S; t['crowd']=t.others*t.S/20*np.where(t.d<'2025-07-31',1/3,1)
per=[('03-15..07-30','2025-03-15','2025-07-30'),('07-31..09-15','2025-07-31','2025-09-15'),('09-16..11-08','2025-09-16','2025-11-08'),('11-09..11-30','2025-11-09','2025-11-30'),('12-01..12-14','2025-12-01','2025-12-14'),('12-15..01-08','2025-12-15','2026-01-08'),('01-09..01-16','2026-01-09','2026-01-16')]
u=t.dropna(subset=['S'])
print('EUR/day by block: actual ours | crowd-average team | mean S | mean s_hat | hit(sign s_hat)')
for lab,a,b in per:
    x=u[(u.d>=a)&(u.d<=b)]; n=x.d.nunique(); out=[]
    for bl,g in x.groupby('blk',observed=True):
        h=g.dropna(subset=['s_hat']); out.append(f"{bl}: {g.act.sum()/n:7.0f} | {g.crowd.sum()/n:7.0f} | S {g.S.mean():6.1f} | sh {h.s_hat.mean():6.1f} | hit {(np.sign(h.s_hat)==np.sign(h.S)).mean():.2f}")
    print(f'{lab} n={n}  total ours {x.act.sum()/n:7.0f} crowd {x.crowd.sum()/n:7.0f}'); [print('    ',o) for o in out]
# night gate sensitivity
bp=t[t.hr<6].groupby('d').p.sum(); u2=t.dropna(subset=['S','s_hat']); base=u2.p.groupby(u2.d).sum()
print('\nnight gate: trade 00-05 only if own night proxy PnL over last k known nights >= 0')
for k in (2,3,5,7,10,14,21):
    gate=(t.d.map(bp.shift(1).rolling(k,min_periods=k).sum())<0)&(t.hr<6)
    q=t.q.where(~gate,0).reindex(u2.index); day=(q*(u2.pre-K*q)).groupby(u2.d).sum(); x=day-base
    f=lambda z: z.mean()/z.std(ddof=1)*np.sqrt(len(z))
    print(f'k={k:2d} 60MW diff/day {x["2025-07-31":].mean():6.0f} t {f(x["2025-07-31":]):5.2f} | 20MW diff {x[:"2025-07-30"].mean():6.0f} t {f(x[:"2025-07-30"]):5.2f} | per-period diff', [round(x[a:b].mean()) for _,a,b in per])
