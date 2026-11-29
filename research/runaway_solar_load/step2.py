import pandas as pd, numpy as np
D='data/lead180_runaway/'
td=pd.read_parquet(D+'teams_day.parquet'); td['day']=pd.to_datetime(td['day'])
pv=td.pivot(index='day',columns='team',values='pnl')
h=pd.read_parquet(D+'hours.parquet'); h['day']=pd.to_datetime(h['day']); h=h.set_index(['day','hour'])
S=pd.read_parquet('data/runaway_solar_load/solar_hourly.parquet'); L=pd.read_parquet('data/runaway_solar_load/load_hourly.parquet')
# explanatory: does gate-legal predicted component explain rival pnl?
pred=pd.DataFrame({'ps_best':S.dis_best*S.spread_per_mw,'pl_best':L.dis_best*L.spread_per_mw,
                   'ps_mean':S.dis_mean*S.spread_per_mw,'pl_mean':L.dis_mean*L.spread_per_mw})
pd_=pred.groupby(level=0).sum()
mid=h.reset_index(); mid['mid']=mid.hour.between(9,16)
sp=mid.groupby(['day','mid']).spread.sum().unstack()
X=pd_.join(pv).join(sp)
for win,(a,b) in {'pre':('2026-11-23','2027-05-14'),'run':('2027-05-15','2027-09-18')}.items():
    Z=X.loc[a:b].dropna()
    for t in ['Els Quantre Fantàstics','Meow','bahnaci.cz']:
        print(win,t[:6],' '.join(f'{c}:{np.corrcoef(Z[c],Z[t])[0,1]:+.2f}' for c in ['ps_best','pl_best','ps_mean','pl_mean',True,False]))
# increment: pre-registered overlay dq_h = clip(g*pl_best_h, +-40), g in {2,4}; plus solar variant g=2
def incr(dq,K):
    q=h.our_net; s=h.spread
    d=dq.reindex(h.index).fillna(0)
    qn=(q+d).clip(-180,180); d=qn-q
    return (d*s - K*d*(q+d)).groupby(level=0).sum()
def rep(x,name):
    x=x.loc['2026-11-23':'2027-09-18']
    t=lambda z: z.mean()/z.std(ddof=1)*np.sqrt(len(z))
    m=x.groupby(x.index.to_period('M')).mean().round(0).astype(int).to_dict()
    n=len(x); h1,h2=x.iloc[:n//2],x.iloc[n//2:]; new=x.iloc[-60:]
    ex=x.drop(x.nlargest(5).index)
    print(f'{name}: mean {x.mean():+.0f} t {t(x):+.2f} | H1 {h1.mean():+.0f} H2 {h2.mean():+.0f} | new60 {new.mean():+.0f} (t {t(new):+.2f}) | ex-top5 {ex.mean():+.0f} | worst {x.min():+.0f} | pre05-15 {x[:"2027-05-14"].mean():+.0f} run {x["2027-05-15":].mean():+.0f}')
    print('   months',{str(k):v for k,v in m.items()})
    return dict(mean=x.mean(),t=t(x),new=new.mean(),ex=ex.mean(),worst=x.min())
res={}
for K in [0.0195,0.03]:
    for nm,base,g in [('load_best_g2',pred.pl_best,2),('load_best_g4',pred.pl_best,4),('solar_best_g2',pred.ps_best,2)]:
        res[(nm,K)]=rep(incr((g*base).clip(-40,40),K),f'{nm} K{K}')
pd.DataFrame(res).T.to_csv('research/runaway_solar_load/out_incr.csv')
