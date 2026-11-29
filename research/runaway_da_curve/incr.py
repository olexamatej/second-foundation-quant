"""Step 2 (pre-registered, 3 cells): DA-shape overlay as increment over the actual live book (our_net, settled).
f_h = -(DA_h(D-1) - mean_h DA(D-1)) / sd_h(DA(D-1)), clipped +-1.5 then /1.5  (sell hours that were expensive on D-1).
A: adaptive sign = sign(sum of the unit f-strategy PnL over D-31..D-2) (realised, lag 2), M=15
B: same, M=30          C: static (sign +1), M=15 (control)
q = clip(our_net + o, +-180); dPnL_h = (q-q0)*(s + K q0) - K (q^2 - q0^2).  r3 only (DA/our_net from VM); no hist run."""
import warnings; warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
D='data/lead180_runaway/'
h=pd.read_parquet(D+'hours.parquet')
da=h.pivot(index='day',columns='hour',values='da'); s=h.pivot(index='day',columns='hour',values='spread'); q0=h.pivot(index='day',columns='hour',values='our_net')
da1=da.shift(1)
f=(da1.sub(da1.mean(axis=1),axis=0)).div(da1.std(axis=1),axis=0).mul(-1).clip(-1.5,1.5)/1.5
unit=(f*s).sum(axis=1,min_count=24)
sig=np.sign(unit.shift(2).rolling(30,min_periods=20).sum())
cells={'A_adapt_M15':(sig,15),'B_adapt_M30':(sig,30),'C_static_M15':(pd.Series(1.0,index=da.index),15)}
cut=pd.Timestamp('2027-05-15')
def st(x): x=x.dropna(); return x.mean(), x.mean()/x.std()*np.sqrt(len(x)), len(x)
out=[]
for K in [0.0195,0.03]:
  for name,(sg,M) in cells.items():
    o=f.mul(sg,axis=0)*M
    q=(q0+o).clip(-180,180)
    d=((q-q0)*(s+K*q0)-K*(q**2-q0**2)).sum(axis=1,min_count=24).dropna()
    m,tt,n=st(d); half=d.index[len(d)//2]
    ex5=d.drop(d.nlargest(5).index).sum()
    mon=d.groupby(d.index.to_period('M')).mean().round(0).astype(int).to_dict()
    print(f'K={K} {name}: mean {m:+.0f} t {tt:+.2f} n {n} | h1 {d[d.index<half].mean():+.0f} h2 {d[d.index>=half].mean():+.0f} | '
          f'before05-15 {st(d[d.index<cut])[0]:+.0f} (t {st(d[d.index<cut])[1]:+.2f}) runaway {st(d[d.index>=cut])[0]:+.0f} (t {st(d[d.index>=cut])[1]:+.2f}) | '
          f'newest60 {d.iloc[-60:].mean():+.0f} (t {st(d.iloc[-60:])[1]:+.2f}) | ex-top5 sum {ex5:+.0f} | worst {d.min():+.0f}')
    print('   months', {str(k):v for k,v in mon.items()})
