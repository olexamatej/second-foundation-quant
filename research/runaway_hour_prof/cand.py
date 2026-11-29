"""Pre-registered r3-only candidate: copy the leaders' 5-block hour profile.
Each day D: ridge-fit blocks5 (MW per block) to the mean day PnL of EQF and Meow over the 60 days ending D-2 (lag 2,
team PnL is published after settlement), then add x_dh = alpha*beta_block(h) to our live net (our_net), clipped to +-180.
Grid (fixed in advance): alpha in {0.25, 0.5}, K in {0.0195, 0.03}. Increment proxy: x*y - K*x*q0 - K*x^2."""
import numpy as np, pandas as pd
D='data/lead180_runaway/'
td=pd.read_parquet(D+'teams_day.parquet'); h=pd.read_parquet(D+'hours.parquet')
td['day']=pd.to_datetime(td.day); h['day']=pd.to_datetime(h.day)
S=h.pivot(index='day',columns='hour',values='spread'); Q=h.pivot(index='day',columns='hour',values='our_net').fillna(0)
blk=np.zeros((24,5)); 
for j,(a,b) in enumerate([(0,6),(6,10),(10,16),(16,21),(21,24)]): blk[a:b,j]=1
XB=S.values@blk   # day x 5 block spread sums
y=td[td.team.isin(['Els Quantre Fantàstics','Meow'])].groupby('day').pnl.mean().reindex(S.index).values
days=S.index; W=60; lam=0.01
prof={}
for i in range(W+2,len(days)):
    tr=np.arange(i-1-W,i-1)          # days <= D-2
    X=XB[tr]; sd=X.std(0)+1e-9; Xt=X/sd; n=len(tr)
    b=np.linalg.solve(Xt.T@Xt+lam*n*np.eye(5),Xt.T@y[tr])/sd
    prof[days[i]]=blk@b
P=pd.DataFrame(prof).T
def stats(v):
    v=v.dropna(); n=len(v); t=v.mean()/v.std()*np.sqrt(n); ex=v.drop(v.nlargest(5).index).mean()
    return n,round(v.mean()),round(t,2),round(ex),round(v.min())
out=[]
for K in [0.0195,0.03]:
  for al in [0.25,0.5]:
    x=al*P; q0=Q.loc[P.index]; xs=(q0+x).clip(-180,180)-q0; yy=S.loc[P.index]
    inc=(xs*yy-K*xs*q0-K*xs**2).sum(1)
    n,m,t,ex,wd=stats(inc); half=len(inc)//2
    r=dict(K=K,alpha=al,n=n,mean=m,t=t,ex_top5=ex,worst=wd,
      h1=round(inc.iloc[:half].mean()),h2=round(inc.iloc[half:].mean()),new60=round(inc.iloc[-60:].mean()),
      new60_t=round(inc.iloc[-60:].mean()/inc.iloc[-60:].std()*np.sqrt(60),2),
      pre_run=round(inc[:'2027-05-24'].mean()),run=round(inc['2027-05-25':].mean()),run_t=stats(inc['2027-05-25':])[2])
    r.update({str(k)[:7]:round(v) for k,v in inc.groupby(inc.index.to_period('M')).mean().items()})
    out.append(r)
R=pd.DataFrame(out); print(R.T.to_string())
print('mean walk-forward profile MW by block, pre vs run:')
for nm,(a,b) in {'pre':('2027-01-01','2027-05-24'),'run':('2027-05-25','2027-09-18')}.items():
    print(nm, P.loc[a:b,[0,6,10,16,21]].mean().round(0).tolist())
