import json, numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
L=[json.loads(l) for l in open(ROOT/'runs/live/pnl.jsonl')]
rows=[];hrs=[]
for r in L:
    if r.get('voided_by'): continue
    rows.append(dict(day=r['day'],pnl=r['pnl_eur'],mwh=r['traded_mwh'],hit=r['hit_rate'],strat=r['strategy'],n=r['n_orders'],sub=r['submitted_utc']))
    for h in r['hours']: hrs.append(dict(day=r['day'],**{k:h.get(k) for k in ('hour','side','mw','filled','da','realised','pnl','price')}))
d=pd.DataFrame(rows).drop_duplicates('day',keep='last').set_index('day').sort_index(); d.index=pd.to_datetime(d.index)
H=pd.DataFrame(hrs); H['day']=pd.to_datetime(H.day)
print(len(d), d.index.min().date(), d.index.max().date())
d['m']=d.index.to_period('M')
g=d.groupby('m').agg(days=('pnl','size'),pnl_d=('pnl','mean'),tot=('pnl','sum'),mwh=('mwh','mean'),hit=('hit','mean'))
g['eur_mwh']=g.pnl_d/g.mwh; print(g.round(1).to_string())
print(d.groupby('strat').agg(first=('sub','min'),last=('sub','max'),days=('pnl','size'),pnl_d=('pnl','mean')).sort_values('first').to_string())
H['spread']=H.realised  # check meaning
print(H[['da','realised','price','pnl','filled']].describe().round(1).to_string())

print('\nstrategy day ranges:')
print(d.reset_index().groupby('strat').agg(d0=('day','min'),d1=('day','max'),n=('pnl','size'),pnl_d=('pnl','mean'),sd=('pnl','std'),mwh=('mwh','mean')).sort_values('d0').round(0).to_string())
H['edge']=np.where(H.side=='buy',1,-1)*(H.realised-H.da)
x=H[H.day>='2026-01-01'].copy(); x['per']=np.where(x.day>='2026-03-05','Mar5+','Jan-Mar4')
print('\nby side:'); print(x.groupby(['per','side']).agg(pnl_d=('pnl','sum'),mw=('filled','mean'),n=('pnl','size')).assign(pnl_d=lambda t:t.pnl_d/x.groupby('per').day.nunique().reindex(t.index.get_level_values(0)).values).round(0).to_string())
x['blk']=pd.cut(x.hour.astype(int),[-1,5,9,15,19,23],labels=['00-05','06-09','10-15','16-19','20-23'])
print('\nby block kEUR/day:'); print((x.groupby(['per','blk']).pnl.sum().unstack()/x.groupby('per').day.nunique().values[:,None]/1e3).round(2).to_string())
dd=H.groupby('day').agg(abs_dev=('realised',lambda s: 0), )
v=H.groupby('day').apply(lambda t:(t.realised-t.da).abs().mean()).rename('absdev')
s=H.groupby('day').apply(lambda t:(t.realised-t.da).mean()).rename('meandev')
z=d.join(v).join(s); z=z[z.index>='2026-01-01']
print('\ncorr pnl vs |RT-DA| , mean dev:', z[['pnl','absdev','meandev']].corr().round(2).loc['pnl'].to_dict())
print(z.groupby(z.index>='2026-03-05')[['pnl','absdev','meandev','mwh','hit']].mean().round(1).to_string())
