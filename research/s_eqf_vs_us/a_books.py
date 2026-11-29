"""(1)-(3): rolling constrained block-book fits for US/EQF/2Good/Meow, gap analysis, walk-forward direction test."""
import json, numpy as np, pandas as pd
from scipy.optimize import lsq_linear
from scipy.stats import norm
ROOT='/home/dev/projects/personal/second-foundation-quant'
ids=json.load(open('/tmp/sfk/cmp/ids.json')); nm=ids['names']
NAMES={'bahnaci.cz':'us','Els Quantre Fantàstics':'eqf','2Good2BeTrue':'g2','Meow':'meow'}
# team daily panel
p=pd.read_parquet(ROOT+'/data/lead180_runaway/teams_day.parquet'); p['day']=p.day.dt.strftime('%Y-%m-%d')
A=p[p.team.isin(NAMES)].pivot_table(index='day',columns='team',values='pnl').rename(columns=NAMES)
d=pd.read_csv('/tmp/sfk/cmp/daily_teams.csv',index_col=0); d.columns=[NAMES.get(nm.get(c,''),c) for c in d.columns]
B=d[[c for c in NAMES.values() if c in d]]
P=pd.concat([A,B]).sort_index(); P=P[~P.index.duplicated(keep='last')]
# hourly
def load(f):
    h=pd.read_csv(f,usecols=lambda c: c in ['delivery_utc','market.spread_eur_mwh','team.pnl_eur','team.net_energy_mwh','forecasts.solar.da_view_mw','forecasts.solar.realised_mw','forecasts.wind.da_view_mw','forecasts.wind.realised_mw','forecasts.load.da_view_mw','forecasts.load.realised_mw'])
    return h
H=pd.concat([load('/tmp/sfk/full_r3.csv'),load('/tmp/sfk/cmp/r3new.csv')]).drop_duplicates('delivery_utc',keep='last')
t=pd.to_datetime(H.delivery_utc,utc=True); H['day']=t.dt.strftime('%Y-%m-%d'); H['h']=t.dt.hour
H=H.rename(columns={'market.spread_eur_mwh':'s','team.pnl_eur':'pnl','team.net_energy_mwh':'q'}); H=H[H.s.notna()&(H.day>='2026-11-23')]
for k,c in [('se','solar'),('we','wind'),('le','load')]: H[k]=(H[f'forecasts.{c}.realised_mw']-H[f'forecasts.{c}.da_view_mw'])/1e3
BL={'n00-05':range(0,6),'m06-07':range(6,8),'mid08-15':range(8,16),'ev16-19':range(16,20),'lt20-23':range(20,24)}
H['blk']=H.h.map({x:k for k,v in BL.items() for x in v})
S=H.pivot_table(index='day',columns='blk',values='s',aggfunc='sum')[list(BL)]
OQ=H.pivot_table(index='day',columns='blk',values='q',aggfunc='mean')[list(BL)]
mid=H[H.h.between(8,15)].groupby('day')
F=pd.DataFrame({'se_mid':mid.se.mean(),'smid':mid.s.mean(),'we':H.groupby('day').we.mean(),'le':H.groupby('day').le.mean(),'sall':H.groupby('day').s.mean()})
days=[x for x in P.index if x in S.index and P.loc[x].notna().all()]
P=P.loc[days]; print('team-days',len(days),days[0],days[-1])
# (1) rolling 20-day fits, step 10
rows=[]
for i in range(19,len(days),10):
    w=days[i-19:i+1]; X=S.loc[w].values
    for k in ['us','eqf','g2','meow']:
        y=P.loc[w,k].values; r=lsq_linear(X,y,bounds=(-180,180)); pr=X@r.x
        rows.append(dict(end=w[-1],team=k,**dict(zip(BL,np.round(r.x))),R2=round(1-((y-pr)**2).sum()/((y-y.mean())**2).sum(),2)))
    rows.append(dict(end=w[-1],team='us_ACT',**OQ.loc[w].mean().round().to_dict(),R2=np.nan))
R=pd.DataFrame(rows); R.to_csv(__file__.rsplit('/',1)[0]+'/books_rolling.csv',index=False)
for k in ['us_ACT','us','eqf','g2','meow']:
    print(f'\n== {k} rolling-20d block book (MW, avg over block hours)'); print(R[R.team==k].drop(columns='team').to_string(index=False))
# fit quality on us: corr of fitted vs actual per block
U=R[R.team=='us'].set_index('end')[list(BL)]; UA=R[R.team=='us_ACT'].set_index('end')[list(BL)]
print('\nfit check us fitted vs actual, corr per block:',{b:round(U[b].corr(UA[b]),2) for b in BL}, 'MAE',round(np.nanmean((U-UA).abs().values),1))
# (2) gaps
T=P.join(F); T['d']=T.us-T.eqf; T['month']=T.index.str[:7]
T['era']=np.where(T.index<'2027-10-01','R3a 26-11..27-09','R3b 28-01..04')
T['solar_type']=pd.cut(T.se_mid,[-99,-1,-0.3,0.3,1,99],labels=['sol<<','sol<','sol~','sol>','sol>>'])
T['wind_type']=pd.cut(T.we,[-99,-1.5,-0.5,0.5,1.5,99],labels=['w<<','w<','w~','w>','w>>'])
T['spr_type']=pd.qcut(T.sall,5,labels=['s q1(neg)','q2','q3','q4','s q5(pos)'])
def agg(g): 
    x=T.groupby(g,observed=True)[['us','eqf','g2','meow','d']].agg(['count','mean'])
    o=x.xs('mean',axis=1,level=1)/1e3; o.insert(0,'n',x[('us','count')]); return o.round(1)
print('\n== by era (k€/d)'); print(agg('era'))
print('\n== by month (k€/d)'); print(agg('month').to_string())
for g in ['solar_type','wind_type','spr_type']: print(f'\n== by {g} (k€/d), all R3 team days'); print(agg(g))
print('\n== solar type, summer 2027 only (Apr-Sep)'); T2=T[(T.index>='2027-04')&(T.index<'2027-10')]; print((T2.groupby('solar_type',observed=True)[['us','eqf','g2','d']].mean()/1e3).round(1).join(T2.groupby('solar_type',observed=True).size().rename('n')))
# block decomposition via rolling fitted books (causal: fit on prior 20 days, apply to day) 
bp={k:[] for k in ['us','eqf']}
for i in range(20,len(days)):
    w=days[i-20:i]; X=S.loc[w].values
    for k in bp:
        r=lsq_linear(X,P.loc[w,k].values,bounds=(-180,180)); bp[k].append(pd.Series(r.x*S.loc[days[i]].values,index=list(BL),name=days[i]))
BP={k:pd.DataFrame(v) for k,v in bp.items()}
G=BP['us']-BP['eqf']; G['era']=T.loc[G.index,'era']
print('\n== implied block PnL gap us-eqf, k€/d (prior-20d fitted books x day block spread sums)'); print((G.groupby('era').mean()/1e3).round(1))
print('our ACTUAL block pnl by era k€/d:'); OP=H.pivot_table(index='day',columns='blk',values='pnl',aggfunc='sum')[list(BL)].loc[days]; print((OP.groupby(T.era).mean()/1e3).round(1))
print('\n== top 12 gap days (|us-eqf|)'); top=T.loc[T.d.abs().sort_values(ascending=False).index[:12],['us','eqf','g2','d','se_mid','we','le','sall','smid']]
print(pd.concat([top[['us','eqf','g2','d']]/1e3,top[['se_mid','we','le','sall','smid']]],axis=1).round(1).to_string())
print('share of total |gap| from top 12 days:', round(top.d.abs().sum()/T.d.abs().sum(),3), ' net gap total k€', round(T.d.sum()/1e3))
# risk
print('\n== risk (k€/d): mean, sd, Sharpe/d, worst, corr')
for era,x in T.groupby('era'):
    print(era, {k:(round(x[k].mean()/1e3,1),round(x[k].std()/1e3,1),round(x[k].mean()/x[k].std(),3),round(x[k].min()/1e3)) for k in ['us','eqf','g2','meow']}, 'corr us,eqf',round(x.us.corr(x.eqf),2))
x=T; print('ALL', {k:(round(x[k].mean()/1e3,1),round(x[k].std()/1e3,1),round(x[k].mean()/x[k].std(),3)) for k in ['us','eqf','g2','meow']}, 'sd(us-eqf)',round(x.d.std()/1e3,1))
# (3) walk-forward direction prediction, lag>=2 realised only
T=T.sort_index(); ix=pd.Index(days)
def lag(s,k): return s.shift(k)   # rows are consecutive team days; check calendar gap below
cal=pd.to_datetime(T.index); gap_ok=(cal.to_series().diff(2).dt.days==2).values
feat=lambda tgt: pd.DataFrame({'own2':T[tgt].shift(2)/1e4,'own3':T[tgt].shift(3)/1e4,'own_m5':T[tgt].shift(2).rolling(5).mean()/1e4,
    'sall2':T.sall.shift(2)/10,'smid2':T.smid.shift(2)/10,'se2':T.se_mid.shift(2),'we2':T.we.shift(2),'le2':T['le'].shift(2).fillna(0),'us2':T.us.shift(2)/1e4},index=T.index)
from sklearn.linear_model import LogisticRegression
print('\n== (3) walk-forward sign prediction (expanding, start after 60 days, refit daily); hit rate vs base rate')
for tgt in ['eqf','g2','meow','us']:
    X=feat(tgt); y=(T[tgt]>0).astype(int); ok=X.notna().all(1).values&gap_ok
    Xv,yv,idx=X.values[ok],y.values[ok],T.index[ok]; pred=[];truth=[];pers=[];dd=[]
    for i in range(60,len(yv)):
        m=LogisticRegression(C=0.3,max_iter=500).fit(Xv[:i],yv[:i]); pred.append(m.predict_proba(Xv[i:i+1])[0,1]>0.5); truth.append(yv[i]); pers.append(Xv[i,0]>0); dd.append(idx[i])
    pred,truth,pers=map(np.array,(pred,truth,pers)); n=len(truth)
    hr=(pred==truth).mean(); base=max(truth.mean(),1-truth.mean()); hp=(pers==truth).mean()
    z=(hr-base)/np.sqrt(base*(1-base)/n)
    # does acting on it help us? fade/follow not testable without their book; report hit rates and on 2028 subset
    m28=np.array([x>='2028' for x in dd])
    print(f'{tgt:5s} n={n} hit={hr:.3f} base={base:.3f} z_vs_base={z:+.2f} persist(sign own D-2)={hp:.3f} | 2028 n={m28.sum()} hit={(pred==truth)[m28].mean():.3f}')
# corr of lag-2 features with day pnl (whole sample)
print('\ncorr(team pnl_D, feature lag2):'); 
for tgt in ['eqf','g2']:
    X=feat(tgt); print(tgt, X.corrwith(T[tgt]).round(3).to_dict())
T.to_csv(__file__.rsplit('/',1)[0]+'/T_all.csv')
