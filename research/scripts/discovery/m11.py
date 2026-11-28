import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
pd.set_option('display.width',250)
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
df=pd.read_parquet('/tmp/sfd/gate2.parquet')
n=load_category(H,'thermal_notices')
# revision behaviour: compare consecutive versions
n=n.sort_values(['event_id','version'])
n['prev_end']=n.groupby('event_id').end_utc.shift(); n['prev_mw']=n.groupby('event_id').unavailable_mw.shift(); n['prev_start']=n.groupby('event_id').start_utc.shift()
r=n[n.version>1]
print('revisions: end extended share %.2f, shortened %.2f, mean end shift h %.1f, mw change mean %.0f'%(((r.end_utc>r.prev_end).mean()),((r.end_utc<r.prev_end).mean()),((r.end_utc-r.prev_end)/pd.Timedelta(hours=1)).mean(),(r.unavailable_mw-r.prev_mw).mean()))
v1=n[n.version==1]; lead=(v1.start_utc-v1.published_utc)/pd.Timedelta(hours=1)
print('v1 lead h quantiles', lead.quantile([.1,.25,.5,.75,.9]).round(1).to_dict(), 'share published after start', (lead<0).mean())
print('by type: share published after start', v1.assign(t=v1.unit_id.str[:3],late=lead<0).groupby('t').late.mean().round(2).to_dict())
# gate-known: outages ending in [gate, delivery hour] -> extension risk
cur_cache={}
def ending_soon(t,g,cur):
    m=(cur.end_utc>g-pd.Timedelta(hours=0))&(cur.end_utc<=t+pd.Timedelta(hours=1))&(cur.start_utc<=t)
    return cur.unavailable_mw[m].sum()
vals=[]
for d,grp in df.groupby(df.index.floor('D')):
    g=d-pd.Timedelta(hours=12); cur=notices_as_of(n,g)
    for t in grp.index: vals.append(ending_soon(t,g,cur))
df['ending_mw']=vals
print('corr post_gate_notices ~ ending_mw', np.corrcoef(df.post_gate_notices,df.ending_mw)[0,1])
df['eb']=pd.cut(df.ending_mw,[-1,0,500,1000,2000,10000])
print(df.groupby('eb').agg(n=('dT','size'),dT=('dT','mean'),postgate=('post_gate_notices','mean'),spread=('spread_eur_mwh','mean')).round(1))
# thermal coefficient vs residual load (need for thermal)
df['resid']=df.load_da-df.solar_da-df.wind_da
imbR=(df.solar_mw-df.solar_da)+(df.wind_mw-df.wind_da)-(df.demand_mw-df.load_da)
df['res_s']=df.spread_eur_mwh+0.0196*imbR
df['rb']=pd.qcut(df.resid,5)
for k,g in df.groupby('rb'):
    X=np.column_stack([np.ones(len(g)),g.dT]); b,*_=np.linalg.lstsq(X,g.res_s.values,rcond=None)
    Xr=np.column_stack([np.ones(len(g)),imbR[g.index]]); br,*_=np.linalg.lstsq(Xr,(g.spread_eur_mwh).values,rcond=None)
    print(k,'thermal coef %.4f  renew-imb coef %.4f  DA %.0f'%(b[1],br[1],g.day_ahead_price_eur_mwh.mean()))
df.to_parquet('/tmp/sfd/gate3.parquet')
