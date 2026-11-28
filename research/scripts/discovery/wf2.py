import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
pd.set_option('display.width',260)
df=pd.read_parquet('/tmp/sfd/gate.parquet'); df=df[df.spread_eur_mwh.notna()].copy()
P=PROVIDERS; y=df.spread_eur_mwh.values
months=df.index.to_period('M'); tm=sorted(set(months))[3:]
Hd=pd.get_dummies(df.hour).astype(float).values
def lstsq(X,yy,l=1e-3):
    X=np.column_stack([np.ones(len(X)),X]); A=X.T@X+l*np.eye(X.shape[1]); return np.linalg.solve(A,X.T@yy)
def wf(X,target=y,l=1e-3):
    out=np.full(len(target),np.nan)
    for m in tm:
        tr=np.asarray(months<m); te=np.asarray(months==m)
        b=lstsq(X[tr],target[tr],l); out[te]=np.column_stack([np.ones(te.sum()),X[te]])@b
    return out
truth={'solar':'solar_mw','wind':'wind_mw','load':'demand_mw'}
runs=lambda t:[f'{t}_{p}_l{L}' for p in P for L in (1,9,17)]
# structural pieces: walk-forward forecast of (truth - DA view) per tech, from all runs (+hour for load)
pieces={}
for t in TECHS:
    X=df[runs(t)].values
    if t=='load': X=np.column_stack([X,Hd])
    pieces[t]=wf(X,(df[truth[t]]-df[f'{t}_da']).values)
dT=(df.thermal_available_mw-df.thermal_announced_mw).values
pieces['thermal']=wf(np.column_stack([df.returning_outage_mw.values,Hd]),dT)
struct=sum(SPREAD_PER_MW[t]*pieces[t] for t in pieces)
sig={}
sig['hour_mean']=wf(Hd)
sig['wind_rev']=wf(df[['wind_rev']].values)
sig['load_rev']=wf(df[['load_rev']].values)
sig['solar_rev']=wf(df[['solar_rev']].values)
sig['returning_outage']=wf(df[['returning_outage_mw']].values)
sig['wind_F2_minus_F1']=wf((df.wind_forecaster_2-df.wind_forecaster_1).values[:,None])
sig['wind_level']=wf(df[['wind_da']].values)
sig['struct_wind']=SPREAD_PER_MW['wind']*pieces['wind']
sig['struct_load']=SPREAD_PER_MW['load']*pieces['load']
sig['struct_solar']=SPREAD_PER_MW['solar']*pieces['solar']
sig['struct_thermal']=SPREAD_PER_MW['thermal']*pieces['thermal']
sig['struct_all']=struct
sig['struct_all_calib']=wf(struct[:,None])  # recalibrated scale+intercept on train (nan-safe below)
# full ridge on everything gate-known
gc=runs('solar')+runs('wind')+runs('load')+['solar_installed_mw','wind_installed_mw','thermal_announced_mw','returning_outage_mw','gas_px','coal_px','co2_px']
X=df[gc].values; X=(X-X.mean(0))/X.std(0)
sig['ridge_all']=wf(np.column_stack([X,Hd]),l=50.0)
pd.DataFrame(sig,index=df.index).assign(spread=y).to_parquet('/tmp/sfd/sigs2.parquet')
rows=[]
IMP=0.0195*180
for k,s in sig.items():
    s=pd.Series(s,index=df.index); m=s.notna(); sp=df.spread_eur_mwh[m]; sg=np.sign(s[m])
    pnl=180*sg*sp; days=pnl.index.floor('D'); daily=pnl.groupby(days).sum()
    adj=180*(sg*sp-IMP*(sg!=0)); dadj=adj.groupby(days).sum()
    thr=(s[m].abs()>IMP); dthr=(180*(sg*sp-IMP))[thr].groupby(days[thr]).sum().reindex(daily.index,fill_value=0)
    y24=daily.index.year==2024
    rows.append(dict(sig=k,corr=np.corrcoef(s[m],sp)[0,1],hit=(sg==np.sign(sp)).mean(),EURday=daily.mean(),EURday_2024=daily[y24].mean(),t=daily.mean()/daily.std()*np.sqrt(len(daily)),
        EURday_imp=dadj.mean(),EURday_thr_imp=dthr.mean(),t_thr_imp=dthr.mean()/dthr.std()*np.sqrt(len(dthr)),share_thr=thr.mean(),last90=daily[-90:].mean()))
R=pd.DataFrame(rows).round(3).sort_values('EURday',ascending=False); print(R.to_string())
R.to_csv('/tmp/sfd/rank.csv',index=False)
print('test days',len(daily),'from',daily.index.min().date())
print('oracle EUR/day', (180*df.spread_eur_mwh.abs()).groupby(df.index.floor('D')).sum().mean())
print('--- ablation of struct_all (drop one piece) ---')
def ev(s):
    s=pd.Series(s,index=df.index); m=s.notna(); sp=df.spread_eur_mwh[m]; sg=np.sign(s[m]); pnl=180*sg*sp; d=pnl.groupby(pnl.index.floor('D')).sum()
    thr=s[m].abs()>IMP; dthr=(180*(sg*sp-IMP))[thr].groupby(pnl.index.floor('D')[thr]).sum().reindex(d.index,fill_value=0)
    return d.mean(), d.mean()/d.std()*np.sqrt(len(d)), dthr.mean()
print('full', np.round(ev(struct),1))
for t in pieces:
    print('drop',t, np.round(ev(struct-SPREAD_PER_MW[t]*pieces[t]),1))
# thermal piece without returning feature (hour mean of dT only)
th0=wf(Hd,dT); print('thermal w/o returning', np.round(ev(struct-SPREAD_PER_MW['thermal']*pieces['thermal']+SPREAD_PER_MW['thermal']*th0),1))
# l1 only runs for wind/load
for t in ('wind','load','solar'):
    X=df[[f'{t}_{p}_l1' for p in P]].values
    if t=='load': X=np.column_stack([X,Hd])
    alt=wf(X,(df[truth[t]]-df[f'{t}_da']).values)
    print(t,'latest run only', np.round(ev(struct-SPREAD_PER_MW[t]*pieces[t]+SPREAD_PER_MW[t]*alt),1))
s=pd.Series(struct,index=df.index); m=s.notna(); pnl=180*np.sign(s[m])*df.spread_eur_mwh[m]
mon=pnl.groupby(pnl.index.to_period('M')).sum()/1e3; print('monthly kEUR struct_all'); print(mon.round(0).to_string()); print('pos months',(mon>0).mean())
hr=pnl.groupby(pnl.index.hour).sum()/len(set(pnl.index.floor('D'))); print('EUR/day by hour'); print(hr.round(0).to_dict())
# hourly decomposition of struct pnl when sizing proportional
