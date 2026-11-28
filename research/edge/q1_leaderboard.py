"""Q1: reconstruct competitor PnL increments from top-5 leaderboard snapshots vs our per-day PnL."""
import json, pandas as pd, numpy as np
lb=[json.loads(l) for l in open('runs/live/leaderboard.jsonl')]
pnl=pd.DataFrame([json.loads(l) for l in open('runs/live/pnl.jsonl')]).drop_duplicates('day',keep='last')
pnl['day']=pd.to_datetime(pnl['day']); pnl=pnl.set_index('day').sort_index()
cum=pnl.pnl_eur.cumsum()
hrs=pd.read_csv('research/scripts/live_impact/cache/live_hours.csv',parse_dates=['delivery_start'])
hrs['day']=pd.to_datetime(hrs['day'])
dstat=hrs.groupby('day').agg(mean_spread=('spread','mean'),abs_spread=('spread',lambda s:s.abs().mean()),
    team_net=('team_net','mean'),own_net=('own_net','mean'))
# align lag: find offset such that our cum == lb pnl
for off in range(0,4):
    errs=[]
    for d in lb:
        a=pd.Timestamp(d['as_of'][:10])-pd.Timedelta(days=off)
        if a in cum.index: errs.append(abs(cum[a]-d['pnl_eur']))
    print('offset',off,'max err',max(errs) if errs else None)
for d in lb:
    a=pd.Timestamp(d['as_of'][:10])
    print(d['as_of'][:10], round(d['pnl_eur']), [round(cum.get(a-pd.Timedelta(days=o),np.nan)) for o in range(0,4)])
print('--- partial-day check')
hp=[]
for _,r in pnl.iterrows():
    for h in r['hours']:
        hp.append((_,int(h['hour']),h.get('pnl') or 0.0))
hp=pd.DataFrame(hp,columns=['day','hour','pnl'])
hp['t']=hp.day+pd.to_timedelta(hp.hour,unit='h')
def ours_at(asof, end_hour=12):
    return hp[hp.t< asof+pd.Timedelta(hours=0)].pnl.sum()
for d in lb:
    a=pd.Timestamp(d['as_of'][:19])
    print(d['as_of'][:13], round(d['pnl_eur']), round(hp[hp.t<a].pnl.sum()), round(hp[hp.t<a-pd.Timedelta(hours=1)].pnl.sum()))
print('--- intervals')
hrs['t']=hrs.delivery_start.dt.tz_localize(None)
H=hp.merge(hrs[['t','spread','day_ahead_price_eur_mwh','team_net','team_net_lim','own_net']],on='t',how='left')
teams=['bahnaci.cz','Mixstars','Pastikari','gex','aLLMighty aLLMonds',"nahé op(i)ce"]
rows=[]
for p,c in zip(lb[:-1],lb[1:]):
    a,b=pd.Timestamp(p['as_of'][:19]),pd.Timestamp(c['as_of'][:19])
    P={t[1]:t[2] for t in p['top5']};C={t[1]:t[2] for t in c['top5']}
    seg=H[(H.t>=a)&(H.t<b)]
    r={'from':str(a)[:10],'to':str(b)[:10],'n_h':len(seg)}
    for t in teams:
        r[t[:6]]=round(C[t]-P[t]) if t in P and t in C else None
    r['us_chk']=round(seg.pnl.sum())
    r['mean_spr']=round(seg.spread.mean(),1); r['abs_spr']=round(seg.spread.abs().mean(),1)
    r['team_net']=round(seg.team_net.mean(),1)
    r['hit']=round((seg.pnl>0).mean(),2)
    rows.append(r)
T=pd.DataFrame(rows); pd.set_option('display.width',250); print(T.to_string())
for t in ['Mixsta','Pastik','gex']:
    m=T[t].notna()
    g=T.loc[m,t]-T.loc[m,'bahnac']
    print(t,'intervals',m.sum(),'sum gain vs us',g.sum(),'corr(Δthem,Δus)',round(np.corrcoef(T.loc[m,t],T.loc[m,'bahnac'])[0,1],2),
          'corr(gain,abs_spr)',round(np.corrcoef(g,T.loc[m,'abs_spr'])[0,1],2),'beta them on us',round(np.polyfit(T.loc[m,'bahnac'],T.loc[m,t],1)[0],2))
T.to_csv('research/edge/q1_intervals.csv',index=False)
