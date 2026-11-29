import json,sys
sys.path.insert(0,'research/sf_r6_180')
import numpy as np, pandas as pd
from pathlib import Path
from check import round_data
fr=round_data([Path('/tmp/k180/rd')])
rows=[json.loads(l) for l in open('runs/live/shat_final.jsonl')]
S={}
for r in rows:
    for p,s,d in zip(r['products'],r['s_hat'],r['d_hat']):
        S[pd.Timestamp(p).tz_convert('UTC')]=(s,d,r['cap_buy'],r['day'])
H=pd.DataFrame([(t,)+v for t,v in S.items()],columns=['t','s','dhat','cap','day']).set_index('t')
H=H.join(fr[['spread','day_ahead_price_eur_mwh','realised_price_eur_mwh']],how='inner').dropna(subset=['spread'])
H['hr']=H.index.hour; H=H[H.hr>=6]
H['edge']=np.sign(H.s)*H.spread
H['side']=np.where(H.s>0,'buy','sell'); H['da_err']=H.day_ahead_price_eur_mwh-H.dhat
for cap,g in H.groupby('cap'):
    if cap==60: g=g[g.day>='2026-10-15']
    print(f'\n=== cap {cap}: {g.day.nunique()} days, n {len(g)}, mean spread {g.spread.mean():+.1f}, mean s {g.s.mean():+.1f}, corr {np.corrcoef(g.s,g.spread)[0,1]:+.2f}, buy share {(g.s>0).mean():.2f}')
    print(g.groupby('side').edge.agg(['size','mean']).round(1).T.to_string())
    print('edge by hour block:', g.groupby(pd.cut(g.hr,[5,9,13,17,20,23])).edge.mean().round(1).to_dict())
    print('daily corr(s,spread):', g.groupby('day').apply(lambda x: np.corrcoef(x.s,x.spread)[0,1]).round(2).tolist())
    print('daily mean spread:', g.groupby('day').spread.mean().round(0).tolist())
    print('daily mean s:', g.groupby('day').s.mean().round(0).tolist())
    print('corr(spread, da_err) %.2f  corr(spread, DA) %.2f' % (np.corrcoef(g.spread,g.da_err)[0,1], np.corrcoef(g.spread,g.day_ahead_price_eur_mwh)[0,1]))
print('\n==== variants (MWh-weighted €/day proxy, q=min(60,|s|·0.1/(2K)) priced at spread, no fill model)')
from bot import strategy_v2 as v2
K=v2.K_REAL
def pnl(g,s):
    q=np.minimum(60,0.1*np.abs(s)/(2*K)); return (np.sign(s)*q*g.spread).groupby(g.day).sum()
for cap,g in H.groupby('cap'):
    g=g if cap==180 else g[g.day>='2026-08-01']
    dm=g.groupby('day').s.transform('mean')
    V={'live s':g.s,'demeaned s-daymean':g.s-dm,'s-0.5daymean':g.s-0.5*dm,'buy only':g.s.where(g.s>0,0),
       'sell only':g.s.where(g.s<0,0),'skip if |daymean|>15':g.s.where(dm.abs()<=15,0),'half':g.s*0.5}
    print(f'-- cap {cap}, {g.day.nunique()} days')
    for k,s in V.items():
        p=pnl(g,s); print(f'  {k:24s} {p.mean():+9.0f}/d  t {p.mean()/p.std()*np.sqrt(len(p)):+.2f}')
print('\n==== paired vs live, cap 180')
g=H[H.cap==180]; dm=g.groupby('day').s.transform('mean'); base=pnl(g,g.s)
for k,s in {'demean':g.s-dm,'skip|dm|>10':g.s.where(dm.abs()<=10,0),'skip|dm|>15':g.s.where(dm.abs()<=15,0),'skip|dm|>20':g.s.where(dm.abs()<=20,0),
            'beta0.05':g.s*0.5,'flat (no trade)':g.s*0}.items():
    d=pnl(g,s)-base; print(f'  {k:16s} Δ {d.mean():+8.0f}/d t {d.mean()/d.std()*np.sqrt(len(d)):+.2f}  days+ {(d>0).sum()}/{len(d)}')
