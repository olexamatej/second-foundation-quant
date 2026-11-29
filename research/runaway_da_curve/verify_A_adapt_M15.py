import numpy as np, pandas as pd, sys
R='/home/dev/projects/personal/second-foundation-quant/'
def st(x):
    x=x.dropna(); return f"mean {x.mean():+.0f} t {x.mean()/x.std()*np.sqrt(len(x)):+.2f} n {len(x)}"
def factor(da):
    da1=da.shift(1)
    return -(da1.sub(da1.mean(axis=1),axis=0)).div(da1.std(axis=1),axis=0).clip(-1.5,1.5)/1.5
# 1) r3 full 300 days, our_net NaN = 0 (verified = published PnL)
h=pd.read_parquet(R+'data/lead180_runaway/hours.parquet')
da=h.pivot(index='day',columns='hour',values='da'); s=h.pivot(index='day',columns='hour',values='spread')
q0=h.pivot(index='day',columns='hour',values='our_net').fillna(0)
f=factor(da); unit=(f*s).sum(axis=1)
sig=np.sign(unit.shift(2).rolling(30,min_periods=20).sum())
print('r3 unit factor', st(unit), '| pre05-15', st(unit[unit.index<'2027-05-15']), '| post', st(unit[unit.index>='2027-05-15']))
print('sign share +1 by month', sig.groupby(sig.index.to_period('M')).mean().round(2).to_dict())
for K in [0.0195,0.03]:
  for nm,sg,M in [('A',sig,15),('C_static',pd.Series(1.0,index=da.index),15)]:
    o=f.mul(sg,axis=0)*M; q=(q0+o).clip(-180,180)
    d=((q-q0)*(s+K*q0)-K*(q**2-q0**2)).sum(axis=1)
    d=d[sg.notna()&f.notna().all(axis=1)]
    half=d.index[len(d)//2]
    print(f'K={K} {nm} full: {st(d)} | h1 {st(d[d.index<half])} | h2 {st(d[d.index>=half])} | new60 {st(d.iloc[-60:])} | ex5 {d.drop(d.nlargest(5).index).sum():+.0f} | worst {d.min():+.0f}')
    print('   months', d.groupby(d.index.to_period('M')).mean().round(0).astype(int).to_dict())
    if K==0.0195 and nm=='A':
      dA=d
      # overlap with shape tilt: corr of overlay with existing book shape
      qd=q0.sub(q0.mean(axis=1),axis=0); 
      c=[np.corrcoef(qd.loc[i],o.loc[i])[0,1] for i in d.index if qd.loc[i].std()>0]
      print('   mean intraday corr(live book demeaned shape, overlay)', np.nanmean(c).round(2))
      # clipping share
      print('   share hours at clip', ((q0+o).abs()>180).values.mean().round(3))
# 2) hist / r2 with e180_datrend data: pure unit overlay, no book (M=15, K impact on own small position)
H=pd.read_parquet(R+'data/e180_datrend/hours.parquet'); H['day']=pd.to_datetime(H.day)
print(H.columns.tolist()); print(H.groupby('era').day.agg(['min','max','nunique']))
for era,g in H.groupby('era'):
    DA=g.pivot_table(index='day',columns='h',values='da'); Y=g.pivot_table(index='day',columns='h',values='y')
    DA=DA[DA.notna().sum(axis=1)==24]; 
    idx=pd.date_range(DA.index.min(),DA.index.max()); DA=DA.reindex(idx); Y=Y.reindex(idx)
    F=factor(DA); U=(F*Y).sum(axis=1,min_count=24)
    SG=np.sign(U.shift(2).rolling(30,min_periods=20).sum())
    for K in [0.0195,0.03]:
      dA_=(SG*U*15 - K*((15*F)**2).sum(axis=1)).dropna()
      dC_=(U*15 - K*((15*F)**2).sum(axis=1)).dropna()
      dC_=dC_[dC_.index.isin(dA_.index)]
      print(f'{era} K={K} adapt M15 (no book): {st(dA_)} | static: {st(dC_)}')
    print(era,'unit yearly t', U.groupby(U.index.year).apply(lambda x:(x.mean()/x.std()*np.sqrt(x.count())).round(2)).to_dict())
