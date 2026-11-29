import pandas as pd, numpy as np
D='data/lead180_runaway/'
t=pd.read_parquet(D+'teams_day.parquet'); h=pd.read_parquet(D+'hours.parquet')
h['day']=pd.to_datetime(h['day']); t['day']=pd.to_datetime(t['day'])
names={'EQF':'Els Quantre Fantàstics','Meow':'Meow','us':'bahnaci.cz'}
P=pd.DataFrame({k:t[t.team==v].set_index('day').pnl for k,v in names.items()})
blocks={'night':range(0,6),'morn':range(6,10),'solar':range(10,14),'eve':range(14,20),'late':range(20,24)}
h['blk']=h.hour.map({hh:b for b,r in blocks.items() for hh in r})
X=h.pivot_table(index='day',columns='blk',values='spread',aggfunc='sum')[list(blocks)]
C=h.groupby('day')[['c_wind','c_solar','c_load','c_thermal','c_residual']].sum()
df=P.join(X).join(C).dropna()
RUN=pd.Timestamp('2027-05-15')
def fitcv(y,Xm,k=5):
    n=len(y); idx=np.array_split(np.arange(n),k); pred=np.zeros(n)
    for f in idx:
        tr=np.setdiff1d(np.arange(n),f); A=np.c_[np.ones(len(tr)),Xm[tr]]
        b=np.linalg.lstsq(A,y[tr],rcond=None)[0]; pred[f]=np.c_[np.ones(len(f)),Xm[f]]@b
    return 1-((y-pred)**2).sum()/((y-y.mean())**2).sum()
for win,m in [('pre',df.index<RUN),('run',df.index>=RUN)]:
    d=df[m]; print(f'== {win} n={len(d)}')
    for tm in names:
        y=d[tm].values
        A=np.c_[np.ones(len(d)),d[list(blocks)].values]; b,res,*_=np.linalg.lstsq(A,y,rcond=None)
        r2=1-((y-A@b)**2).sum()/((y-y.mean())**2).sum()
        cv=fitcv(y,d[list(blocks)].values)
        cvc=fitcv(y,d[['c_wind','c_solar','c_load','c_thermal','c_residual']].values)
        contrib={k:b[i+1]*d[k].mean() for i,k in enumerate(blocks)}
        print(tm,'meanPnL %.0f'%y.mean(),'R2in %.2f cvR2blk %.2f cvR2comp %.2f'%(r2,cv,cvc),
              'MW',{k:round(b[i+1]) for i,k in enumerate(blocks)},'const %.0f'%b[0],
              'contrib',{k:round(v) for k,v in contrib.items()})
# regimes in runaway
d=df[df.index>=RUN].copy()
d['wsur']=pd.qcut(d.c_wind,3,labels=['windNeg','mid','windPos'])
d['ssur']=pd.qcut(d.c_solar,3,labels=['solNeg','mid','solPos'])
d['sp']=np.where(X.loc[d.index].sum(1)>0,'spPos','spNeg')
d['wkd']=np.where(d.index.dayofweek>=5,'wkend','wkday')
for g in ['wsur','ssur','sp','wkd']:
    s=d.groupby(g,observed=True)[list(names)].agg(['sum','count'])
    print(g); print((d.groupby(g,observed=True)[list(names)].sum()/1e3).round(0).assign(n=d.groupby(g,observed=True).size()))
# our hour block PnL realised (exact)
h['our_blkpnl']=h.our_net*h.spread
hr=h[h.day>=RUN]
print('our exact block pnl kEUR run', (hr.groupby('blk').our_blkpnl.sum()/1e3).round(0).to_dict(),' mean net MW',hr.groupby('blk').our_net.mean().round(0).to_dict())
print('corr pnl', d[list(names)].corr().round(2))
