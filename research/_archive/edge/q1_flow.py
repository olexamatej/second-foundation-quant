"""Anonymous team flow from live curves (orders_<day>.csv) vs daily spread sign."""
import glob, pandas as pd, numpy as np
hrs=pd.read_csv('research/scripts/live_impact/cache/live_hours.csv',parse_dates=['delivery_start'])
H=pd.read_csv('research/edge/q1_hours.csv')
H['t']=pd.to_datetime(H.day)+pd.to_timedelta(H.hour,unit='h')
hrs['t']=hrs.delivery_start.dt.tz_localize(None)
X=hrs.merge(H[['t','side','filled']],on='t',how='left')
X['own']=np.where(X.side=='buy',1,-1)*X.filled.fillna(0)
X['others_net']=X.team_net-X.own_net
X['others_lim']=X.team_net_lim-X.own_net
# step-level stats excluding thermal artefacts (>20MW sells)
rows=[]
for f in sorted(glob.glob('research/scripts/live_impact/cache/orders_*.csv')):
    o=pd.read_csv(f); day=f[-14:-4]
    o=o[~((o.side=='sell')&(o.mw>20))]
    rows.append(dict(day=day,n_buy=(o.side=='buy').sum()/24,n_sell=(o.side=='sell').sum()/24,
        buy_mw=o[o.side=='buy'].mw.sum()/24,sell_mw=o[o.side=='sell'].mw.sum()/24,max_mw=o.mw.max()))
S=pd.DataFrame(rows).set_index('day')
D=X.groupby('day').agg(spr=('spread','mean'),others_net=('others_net','mean'),others_lim=('others_lim','mean'),
    buy_cap=('buy_cap_est','mean'),own=('own','mean'))
D=D.join(S); pd.set_option('display.width',220); print(D.round(1).to_string())
print('corr(day others_net, day spread)',round(np.corrcoef(D.others_net,D.spr)[0,1],2),
      'corr(others_lim, spr)',round(np.corrcoef(D.others_lim,D.spr)[0,1],2),
      'corr(sell_mw,spr)',round(np.corrcoef(D.sell_mw,D.spr)[0,1],2))
D['lagspr']=D.spr.shift(1)
m=D.lagspr.notna()
print('corr(others_lim, lag spr)',round(np.corrcoef(D.others_lim[m],D.lagspr[m])[0,1],2),'corr(own, spr)',round(np.corrcoef(D.own,D.spr)[0,1],2))
# hour-level: others_lim vs spread within day (demeaned)
X['spr_dm']=X.spread-X.groupby('day').spread.transform('mean'); X['ol_dm']=X.others_lim-X.groupby('day').others_lim.transform('mean')
print('hour-level within-day corr(others_lim, spread)',round(X[['spr_dm','ol_dm']].corr().iloc[0,1],3),
      'own within-day', round(np.corrcoef(X.own-X.groupby("day").own.transform("mean"),X.spr_dm)[0,1],3))
# realised impact check: team gross volume vs |spread|
print('mean gross team limit MW/h buy %.0f sell %.0f; cap-buys est %.0f'%(D.buy_mw.mean(),D.sell_mw.mean(),D.buy_cap.mean()))
