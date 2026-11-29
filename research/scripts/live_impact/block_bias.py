import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
pd.set_option('display.width',300)
K, KS = 0.028, 0.0195
t = pd.read_pickle('research/live_impact/out/crowd_table.pkl'); t['d']=pd.to_datetime(t.d)
t = t[t.d>='2025-03-15'].sort_values('t').reset_index(drop=True)
t['cap']=np.where(t.d<'2025-07-31',20.,60.)
t['pre']=t.S+K*t.own.fillna(0); t['res']=t.pre-t.s_hat
t['blk']=pd.cut(t.hr,[-1,5,11,17,23],labels=[0,1,2,3]).astype(int)
per=[('03-15..07-30','2025-03-15','2025-07-30'),('07-31..09-15','2025-07-31','2025-09-15'),('09-16..11-08','2025-09-16','2025-11-08'),('11-09..11-30','2025-11-09','2025-11-30'),('12-01..12-14','2025-12-01','2025-12-14'),('12-15..01-08','2025-12-15','2026-01-08'),('01-09..01-16','2026-01-09','2026-01-16')]
def book(sh): return np.clip(sh/(2*KS),-t.cap,t.cap)
u=t.dropna(subset=['S','s_hat']).index
def ev(q):
    return (q*(t.pre-K*q)).loc[u].groupby(t.d.loc[u]).sum()
base=ev(book(t.s_hat)); f=lambda z: z.mean()/z.std(ddof=1)*np.sqrt(len(z))
def show(name,q):
    x=ev(q)-base
    print(f'{name:34s} 60MW {x["2025-07-31":].mean():6.0f} t {f(x["2025-07-31":]):5.2f} | 20MW {x[:"2025-07-30"].mean():6.0f} t {f(x[:"2025-07-30"]):5.2f} |', [round(x[a:b].mean()) for _,a,b in per])
print('diff vs full book, EUR/day; periods:', [p[0] for p in per])
rb=t.groupby(['d','blk']).res.mean().unstack()     # per-day mean residual by block
ra=t[t.hr<12].groupby('d').res.mean()               # D-1 morning, all known hours
for k in (3,5,7,10,14,21):
    for w in (0.5,1.0):
        sh={}
        for b in range(4):
            lagd=1 if b<2 else 2
            sh[b]=rb[b].shift(lagd).rolling(k,min_periods=k).mean()
        s=pd.Series([sh[b].get(d,np.nan) for d,b in zip(t.d,t.blk)],index=t.index).fillna(0)
        show(f'block bias k={k} w={w}', book(t.s_hat+w*s))
    # only evening+night blocks
    s2=s.where(t.blk.isin([0,3]),0); show(f'  night+evening only k={k} w=1', book(t.s_hat+s2))
    g=rb.mean(axis=1).shift(2).rolling(k,min_periods=k).mean(); sg=t.d.map(g).fillna(0)
    show(f'  global bias k={k} w=1', book(t.s_hat+sg))
