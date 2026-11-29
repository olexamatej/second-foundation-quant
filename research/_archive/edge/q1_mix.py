"""Mixstars vs us per leaderboard interval, against proxies built from our own logged hours (DA, realised known)."""
import json, pandas as pd, numpy as np
lb=[json.loads(l) for l in open('runs/live/leaderboard.jsonl')]
H=pd.read_csv('research/edge/q1_hours.csv'); H['t']=pd.to_datetime(H.day)+pd.to_timedelta(H.hour,unit='h')
H['d']=pd.to_datetime(H.day)
# D-1 morning (hours 0-11) mean spread, known at gate
am=H[H.hour<12].groupby('d').spr.mean(); H['am1']=H.d.map(am.shift(1, freq='D'))
L=20; K=0.0282
H['fillall']=H.pnl+H.miss                          # our sides, all sells filled at DA
H['sellonly_fill']=np.where(H.side=='sell',H.mw*(-H.spr),H.pnl)  # same thing per hour (check)
H['lag1am']=L*(np.sign(H.am1)*H.spr-K*L)           # pure regime follower
H['ours_or_lag']=np.where(np.sign(H.am1)==H.sgn,H.fillall,H.lag1am)  # trade only... (variant: lag overrides)
H['always_buy']=L*(H.spr-K*L)
H['perfect']=L*(H.spr.abs()-K*L)
cols=['pnl','fillall','lag1am','always_buy','perfect']
rows=[]
for p,c in zip(lb[:-1],lb[1:]):
    a,b=pd.Timestamp(p['as_of'][:19]),pd.Timestamp(c['as_of'][:19])
    seg=H[(H.t>=a)&(H.t<b)]
    P={t[1]:t[2] for t in p['top5']};C={t[1]:t[2] for t in c['top5']}
    r={'to':str(b)[:10],'n':len(seg),'spr':round(seg.spr.mean(),1)}
    for t in ['Mixstars','Pastikari','gex']: r[t[:4]]=round(C[t]-P[t]) if t in P and t in C else np.nan
    for k in cols: r[k]=round(seg[k].sum())
    r['n_sell']=int((seg.side=='sell').sum()); r['sell_fill_mw']=round(seg[seg.side=='sell'].filled.sum())
    rows.append(r)
T=pd.DataFrame(rows); pd.set_option('display.width',250); print(T.to_string())
m=T.Mixs.notna()&(T.n>=40)
print('corr Mix with', {k: round(np.corrcoef(T.loc[m,'Mixs'],T.loc[m,k])[0,1],2) for k in cols})
print('sum Mix',T.loc[m,'Mixs'].sum(),{k:T.loc[m,k].sum() for k in cols})
print('Mix-us gap by interval sign of spr: neg',(T.loc[m&(T.spr<0),'Mixs']-T.loc[m&(T.spr<0),'pnl']).sum(),'pos',(T.loc[m&(T.spr>=0),'Mixs']-T.loc[m&(T.spr>=0),'pnl']).sum())
d=H[H.day.isin(['2025-02-05','2025-02-11','2025-02-14','2025-02-15'])].groupby('day').agg(
  pnl=('pnl','sum'),spr=('spr','mean'),am1=('am1','first'),n_buy=('side',lambda s:(s=='buy').sum()),
  sell_mw=('mw',lambda s:s[H.loc[s.index,'side']=='sell'].sum()),sell_fill=('filled',lambda s:s[H.loc[s.index,'side']=='sell'].sum()),
  fillall=('fillall','sum'),lag1am=('lag1am','sum'),perfect=('perfect','sum'),hit=('right','mean'))
print(d.round(1).to_string())
print('--- regress Mix on proxies (intervals with Mix, n>=40)')
M=T[m]
for cols in (['pnl'],['fillall'],['lag1am'],['fillall','lag1am'],['pnl','lag1am'],['always_buy','perfect']):
    X=M[cols].values; y=M.Mixs.values
    b,res,_,_=np.linalg.lstsq(X,y,rcond=None); e=y-X@b; r2=1-(e@e)/((y-y.mean())@(y-y.mean()))
    print(cols,np.round(b,2),'R2',round(r2,2),'resid sd',round(e.std()))
