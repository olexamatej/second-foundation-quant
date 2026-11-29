import sys;sys.path.insert(0,'.');from load import *
from scipy.optimize import lsq_linear
pd.set_option('display.width',250)
h=pd.read_parquet('/tmp/sfk/trs_hourly.parquet'); P=rivals()
h=h[h.s.notna()]
S=h.pivot(index='day',columns='h',values='s')
# day-level gate-legal features
h['wfm']=h[['wf0','wf1','wf2','wf3']].mean(1); h['sfm']=h[['sf0','sf1','sf2','sf3']].mean(1)
h['wdis']=h[['wf0','wf1','wf2','wf3']].std(1); h['sdis']=h[['sf0','sf1','sf2','sf3']].std(1)
g=h.groupby('day'); mid=h[h.h.between(8,15)].groupby('day')
D=pd.DataFrame({'se_mid':mid.se.mean(),'sd_mid':mid.sd.mean(),'we':g.we.mean(),'s_all':g.s.mean(),'s_mid':mid.s.mean(),
  'sdis':mid.sdis.mean(),'wdis':g.wdis.mean(),'wd':g.wd.mean(),'dow':g.dow.first()})
# jump z: hour0 mean forecast D minus hour23 of D-1
w0=h[h.h==0].set_index('day').wfm; w23=h[h.h==23].set_index('day').wfm
D['jz']=((w0-w23.shift(1))*1000-300)/2300
for w in [3,7,14]: D[f'b{w}']=D.se_mid.rolling(w).mean().shift(2)
# clear-sky envelope: midday forecast / trailing30 max of realised (lag2)
smax=mid.sr.max().rolling(30,min_periods=10).max().shift(2)
D['env']=mid.sd.max()/smax
dam=h.groupby('day').da.mean(); damid=h[h.h.between(8,15)].groupby('day').da.mean()
D['da1_shape']=(damid-dam).shift(1)   # D-1 DA midday minus mean
D.to_parquet('/tmp/sfk/trs_daily.parquet')
teams=['Margin Call Me','Els Quantre Fantàstics','Shift Happens','2Good2BeTrue','bahnaci.cz']
blocks={'night':range(0,6),'morn':range(6,8),'mid':range(8,16),'eve':range(16,24)}
for tm in teams:
    y=P[tm].dropna(); y=y[y!=0] if tm=='Margin Call Me' else y
    days=[d for d in y.index if d in S.index]; y=y[days]
    A=np.c_[[S.loc[days,list(r)].sum(1).values for r in blocks.values()]].T
    lim=np.array([180*len(r) for r in blocks.values()])
    # ridge via augmentation, per-hour units: x = per-hour MW
    lam=np.sqrt(len(days))*20
    Aa=np.r_[A,lam*np.eye(4)*0.0+np.diag([lam]*4)/100]; ya=np.r_[y.values,np.zeros(4)]
    r=lsq_linear(Aa,ya,bounds=(-180,180))
    pred=A@r.x; R2=1-((y-pred)**2).sum()/((y-y.mean())**2).sum()
    # oracle-like: sum|s|*180
    print(f'{tm[:18]:18s} n{len(days):3d} MW night/morn/mid/eve {np.round(r.x).astype(int)} R2 {R2:.2f}')
# per-day uniform implied MW and per-day best 2-block (mid vs rest) fit sign
print()
for tm in ['Margin Call Me','Els Quantre Fantàstics','Shift Happens','bahnaci.cz']:
    y=P[tm]; days=[d for d in y.index if d in S.index]
    sa=S.loc[days].sum(1); sab=S.loc[days].abs().sum(1)
    D.loc[days,tm[:3]+'_cap']=(y[days]/(180*sab)).values
X=D.loc['2028-02-28':'2028-03-16',['se_mid','we','s_mid','s_all','jz','b3','b7','env','sdis','wdis','da1_shape','dow','Mar_cap','Els_cap','Shi_cap','bah_cap']]
print(X.round(2).to_string())
