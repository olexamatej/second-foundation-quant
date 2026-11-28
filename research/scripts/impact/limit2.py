import glob, sys, numpy as np, pandas as pd
sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant/bot')
import impact as im
pd.set_option('display.width',250)
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
r=pd.read_parquet('/tmp/impact/imp.parquet').sort_values('delivery_utc').reset_index(drop=True)
# causal signal: trailing 60-day mean spread per hour, known 2 days back
r['day']=r.delivery_utc.dt.floor('D')
sig=r.groupby('hour').spread_eur_mwh.transform(lambda x: x.shift(2).rolling(60,min_periods=30).mean())
r['sig']=sig; r['side']=np.where(sig>0,'buy','sell'); r=r[sig.notna()&(sig.abs()>3)]
sel=r.set_index('delivery_utc')
V=180; out=[]
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet')):
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        if t not in sel.index: continue
        row=sel.loc[t]; side=row.side; sg=1 if side=='buy' else -1
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        p0=im.clear(p,S,D)[0]; rp=row.realised_price_eur_mwh
        for W in (0,500,1000):
            S2,D2=(S+W,D) if side=='sell' else (S,D+W)   # herd: other teams' price takers, same side
            for delta in (None,3,'0.25s','0.5s','1s'):
                dd=delta if not isinstance(delta,str) else float(delta[:-1])*abs(row.sig)
                L=None if delta is None else p0+sg*dd
                P,fill=im.clear_with_order(p,S2,D2,side,V,L)
                out.append((t,W,'taker' if delta is None else f'L=DA0±{delta}',side,fill,P-p0,sg*fill*(rp-P)))
o=pd.DataFrame(out,columns=['t','herd','order','side','fill','dP','pnl'])
g=o.groupby(['herd','order']).agg(fill=('fill','mean'),adverse_dP=('dP',lambda x: np.nan),pnl_eur_per_h=('pnl','mean'),pnl_total_k=('pnl',lambda x:x.sum()/1e3))
o['adv']=np.where(o.side=='buy',o.dP,-o.dP); g['adverse_dP']=o.groupby(['herd','order']).adv.mean()
print('hours traded',o.t.nunique()); print(g.round(2))
