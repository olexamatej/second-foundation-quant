"""Our side/fill decomposition per live day and the value of unfilled orders."""
import json, pandas as pd, numpy as np
rows=[]
for l in open('runs/live/pnl.jsonl'):
    d=json.loads(l)
    if d['strategy']!='v2': continue
    for h in d['hours']:
        rows.append(dict(day=d['day'],hour=int(h['hour']),side=h['side'],price=h['price'],mw=h['mw'],filled=h.get('filled') or 0,
                         da=h.get('da'),rl=h.get('realised'),pnl=h.get('pnl') or 0))
H=pd.DataFrame(rows).drop_duplicates(['day','hour'],keep='last')
H['spr']=H.rl-H.da; H['sgn']=np.where(H.side=='buy',1,-1)
H['unf']=H.mw-H.filled
H['miss']=H.unf*H.sgn*H.spr     # PnL had the unfilled part filled at DA (no extra impact)
H['right']=(H.sgn*H.spr>0)
g=H.groupby('side').agg(n=('mw','size'),mw=('mw','sum'),filled=('filled','sum'),pnl=('pnl','sum'),miss=('miss','sum'),
                        right=('right','mean'))
g['fill']=g.filled/g.mw; print(g.round(2))
# unfilled sells: was the direction right?
us=H[(H.side=='sell')&(H.unf>0)]
print('unfilled sells n',len(us),'right-dir frac',round(us.right.mean(),2),'mean sgn*spr',round((us.sgn*us.spr).mean(),1),'miss sum',round(us.miss.sum()))
ub=H[(H.side=='buy')&(H.unf>0)]
print('unfilled buys n',len(ub),'right frac',round(ub.right.mean(),2),'miss sum',round(ub.miss.sum()))
# per-day
D=H.groupby('day').agg(pnl=('pnl','sum'),spr=('spr','mean'),n_sell=('side',lambda s:(s=='sell').sum()),
    sell_fill=('filled',lambda s: s[H.loc[s.index,'side']=='sell'].sum()),miss=('miss','sum'),hit=('right','mean'))
pd.set_option('display.width',200); print(D.round(1).to_string())
print('corr(day pnl, day mean spread)',round(np.corrcoef(D.pnl,D.spr)[0,1],2))
neg=D[D.spr<0]; pos=D[D.spr>=0]
print('neg-spread days',len(neg),'our pnl',round(neg.pnl.sum()),'miss',round(neg.miss.sum()),'| pos days',len(pos),round(pos.pnl.sum()),round(pos.miss.sum()))
# DA position of sell limit
s=H[H.side=='sell']; print('sell limit above DA frac',round((s.price>s.da).mean(),2),'median price-da',round((s.price-s.da).median(),1))
b=H[H.side=='buy']; print('buy limit above DA frac',round((b.price>b.da).mean(),2),'median price-da',round((b.price-b.da).median(),1))
H.to_csv('research/edge/q1_hours.csv',index=False)
