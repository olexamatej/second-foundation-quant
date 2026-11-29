import numpy as np, pandas as pd
L=pd.read_parquet('/tmp/ss28/work/live.parquet')
L['m']=L.t.dt.month; L['h']=L.t.dt.hour; L['y']=L.t.dt.year; L['d']=L.t.dt.normalize()
L['summer']=L.m.between(4,9)
L['serr']=L.solar_act-L.solar_dav
# PnL by year x summer x daylight-block
L['blk']=pd.cut(L.h,[-1,5,9,14,18,23],labels=['00-05','06-09','10-14','15-18','19-23'])
g=L.groupby(['y','summer','blk'],observed=True).agg(days=('d','nunique'),pnl=('pnl','sum'),opnl=('opnl','sum'))
g['pnl_d']=g.pnl/g.days; g['opnl_d']=g.opnl/g.days
print(g[['days','pnl_d','opnl_d']].round(0).to_string())
# by round & season total per day
g2=L.groupby(['round','y','summer']).agg(days=('d','nunique'),pnl=('pnl','sum'))
g2['pnl_d']=g2.pnl/g2.days; print(g2.round(0).to_string())
