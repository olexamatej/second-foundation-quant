import glob, sys, numpy as np, pandas as pd
sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant/bot')
import impact as im
pd.set_option('display.width',250)
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
V=[180,500,1000,2000,3000,5000]
rows=[]
for f in sorted(glob.glob(H+'/day_ahead_curves/*.parquet')):
    c=pd.read_parquet(f)
    for t,d in c.groupby('delivery_utc',sort=False):
        p=d.price_eur_mwh.values; S=d.cumulative_supply_mw.values; D=d.cumulative_demand_mw.values
        rows.append([t]+list(im.impact_taker(p,S,D,'buy',V))+list(-im.impact_taker(p,S,D,'sell',V)))
r=pd.DataFrame(rows,columns=['delivery_utc']+[f'b{v}' for v in V]+[f's{v}' for v in V])
r.to_parquet('/tmp/impact/big.parquet')
for s in 'bs':
    cols=[f'{s}{v}' for v in V]; q=r[cols].quantile([.25,.5,.75,.9,.99]).T; q['mean']=r[cols].mean(); q['max']=r[cols].max(); q.index=V
    print('BUY' if s=='b' else 'SELL'); print(q.round(2))
