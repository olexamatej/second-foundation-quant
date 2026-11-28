import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np
from bot.features import load_category
H='/home/dev/projects/personal/second-foundation-quant/data/history/bf318d540b5eada3e4afe38afe0c48655caa0b6ba33acfc8f43970ff12353c3f'
c=load_category(H,'day_ahead_curves')
def clear(pr,S,D):
    ok=S>=D; return pr[np.argmax(ok)] if ok.any() else pr[-1]
res=[]
for t,x in c.groupby('delivery_utc',sort=False):
    pr=x.price_eur_mwh.values; S=x.cumulative_supply_mw.values; D=x.cumulative_demand_mw.values
    p0=clear(pr,S,D)
    res.append((p0,clear(pr,S,D+180)-p0,clear(pr,S+180,D)-p0,clear(pr,S,D+60)-p0))
r=pd.DataFrame(res,columns=['da','buy180','sell180','buy60'])
print(r.describe().round(2).T)
