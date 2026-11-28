import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
pd.set_option('display.width',250)
df=pd.read_parquet('/tmp/sfd/gate.parquet')
df=df[df.spread_eur_mwh.notna()].copy()
P=PROVIDERS
df['thermal_gap']=df.thermal_available_mw-df.thermal_announced_mw
months=df.index.to_period('M')
test_months=sorted(set(months))[3:]
def lstsq(X,y,l=0.0):
    X=np.column_stack([np.ones(len(X)),X]); A=X.T@X+l*np.eye(X.shape[1]); A[0,0]-=l
    return np.linalg.solve(A,X.T@y)
def pred(X,b): return np.column_stack([np.ones(len(X)),X])@b
H=pd.get_dummies(df.hour,prefix='h').astype(float).values
sigs={}
def run(name,fn):
    out=pd.Series(np.nan,index=df.index)
    for m in test_months:
        tr=months<m; te=months==m
        out[te]=fn(tr,te)
    sigs[name]=out
y=df.spread_eur_mwh.values
# S0 per-hour mean
run('hour_mean',lambda tr,te: df.hour[te].map(df[tr].groupby('hour').spread_eur_mwh.mean()).values)
run('const_bias',lambda tr,te: np.full(te.sum(),df.spread_eur_mwh[tr].mean()))
# structural: truth_hat per tech from providers (per-hour interactions for solar/load) minus DA view
def struct(tr,te,techs=('solar','wind','load'),thermal=True,feat='l1'):
    s=np.zeros(te.sum())
    truth={'solar':'solar_mw','wind':'wind_mw','load':'demand_mw'}
    for t in techs:
        cols=[f'{t}_{p}_l1' for p in P]+([f'{t}_{p}_l9' for p in P]+[f'{t}_{p}_l17' for p in P] if feat=='all' else [])
        X=df[cols].values
        if t=='load': X=np.column_stack([X,H])
        if t=='solar': X=np.column_stack([X]+[X*H[:,[i]] for i in range(24)])
        b=lstsq(X[tr],df[truth[t]].values[tr],l=1e-3)
        err=pred(X[te],b)-df[f'{t}_da'].values[te]
        s+=SPREAD_PER_MW[t]*err
    if thermal:
        g=df[tr].groupby('hour').thermal_gap.mean()
        s+=SPREAD_PER_MW['thermal']*df.hour[te].map(g).values
    # calibrate intercept/scale on train via same construction is costly; skip
    return s
run('struct_all',lambda tr,te: struct(tr,te))
run('struct_wind',lambda tr,te: struct(tr,te,('wind',),False))
run('struct_solar',lambda tr,te: struct(tr,te,('solar',),False))
run('struct_load',lambda tr,te: struct(tr,te,('load',),False))
run('thermal_mean',lambda tr,te: struct(tr,te,(),True))
run('struct_all_runs',lambda tr,te: struct(tr,te,feat='all'))
# direct ridge on gate features
gc=[c for c in gate_columns(df) if c not in ('hour','dow','month','thermal_gap') and df[c].dtype!=object]
Xd=np.column_stack([df[gc].values,H])
mu=None
def direct(tr,te):
    X=Xd; m=X[tr].mean(0); sd=X[tr].std(0)+1e-9; Z=(X-m)/sd
    b=lstsq(Z[tr],y[tr],l=10.0); return pred(Z[te],b)
run('direct_ridge',direct)
run('wind_rev',lambda tr,te: -df.wind_rev.values[te])
df.assign(**{f'sig_{k}':v for k,v in sigs.items()}).to_parquet('/tmp/sfd/sigs.parquet')
rows=[]
for k,s in sigs.items():
    m=s.notna(); sp=df.spread_eur_mwh[m]; sg=np.sign(s[m])
    pnl=180*sg*sp; daily=pnl.groupby(pnl.index.floor('D')).sum()
    y24=pnl.index.year==2024
    # impact-adjusted: own imbalance 180MW*0.0195 per MWh
    pnl_adj=180*(sg*sp-0.0195*180)
    thr=s[m].abs()>5; pnl_thr=(180*(sg*sp-3.5))[thr]
    rows.append(dict(sig=k,corr=np.corrcoef(s[m],sp)[0,1],hit=(sg==np.sign(sp)).mean(),EUR_total=pnl.sum(),EUR_2024=pnl[y24].sum(),EUR_per_day=daily.mean(),t_daily=daily.mean()/daily.std()*np.sqrt(len(daily)),
         EUR_day_impact=pnl_adj.groupby(pnl_adj.index.floor('D')).sum().mean(), EUR_day_thr5_impact=pnl_thr.groupby(pnl_thr.index.floor('D')).sum().reindex(daily.index,fill_value=0).mean(),share_thr=thr.mean()))
print(pd.DataFrame(rows).round(3).sort_values('EUR_per_day',ascending=False).to_string())
print('oracle EUR/day', (180*df.spread_eur_mwh.abs()).groupby(df.index.floor('D')).sum().mean())
