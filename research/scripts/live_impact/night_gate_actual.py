import numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
K, KS = 0.028, 0.0195
t = pd.read_pickle('research/live_impact/out/crowd_table.pkl'); t['d']=pd.to_datetime(t.d)
t = t[t.d>='2025-03-15'].sort_values('t').reset_index(drop=True)
t['cap']=np.where(t.d<'2025-07-31',20.,60.); t['q']=np.clip(t.s_hat/(2*KS),-t.cap,t.cap)
t['pre']=t.S+K*t.own.fillna(0); t['p']=t.q*(t.pre-K*t.q); t['act']=t.own*t.S
n=t[t.hr<6].dropna(subset=['S','s_hat']).groupby('d').agg(proxy=('p','sum'),act=('act','sum'),own=('own',lambda v:v.abs().sum()))
per=[('03-15..07-30','2025-03-15','2025-07-30'),('07-31..09-15','2025-07-31','2025-09-15'),('09-16..11-08','2025-09-16','2025-11-08'),('11-09..11-30','2025-11-09','2025-11-30'),('12-01..12-14','2025-12-01','2025-12-14'),('12-15..01-08','2025-12-15','2026-01-08'),('01-09..01-16','2026-01-09','2026-01-16')]
f=lambda z: z.mean()/z.std(ddof=1)*np.sqrt(len(z)) if len(z)>2 and z.std()>0 else float('nan')
for k in (5,7,10):
    off=n.proxy.shift(1).rolling(k,min_periods=k).sum()<0
    print(f'k={k}')
    for lab,a,b in per:
        x=n[a:b]; o=off[a:b]
        print(f'  {lab} nights {len(x):3d} off {o.mean():.2f} | proxy night PnL/day: on-nights {x.proxy[~o].mean():7.0f} off-nights {x.proxy[o].mean():7.0f} | ACTUAL night PnL/day: on {x.act[~o].mean():7.0f} off {x.act[o].mean():7.0f}')
    live=n['2025-07-31':'2025-12-14']; o=off['2025-07-31':'2025-12-14']; sav=(-live.act.where(o,0))
    print(f'  actual saved by gate 07-31..12-14 (traded nights, no impact credit): {sav.mean():.0f}/day t {f(sav):.2f}; off-nights actual mean {live.act[o].mean():.0f} t {f(live.act[o]):.2f} n {o.sum()}; on-nights actual mean {live.act[~o].mean():.0f} n {(~o).sum()}')
    l2=n['2026-01-09':]; o2=off['2026-01-09':]; print('  since 01-09:', [(str(d.date())[5:], bool(v), round(a)) for d,v,a in zip(l2.index,o2,l2.act)])
