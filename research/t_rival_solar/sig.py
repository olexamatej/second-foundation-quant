import sys,warnings;warnings.filterwarnings('ignore');sys.path.insert(0,'.');from load import *
pd.set_option('display.width',250)
h=pd.read_parquet('/tmp/sfk/trs_hourly.parquet'); h=h[h.s.notna()]
D=pd.read_parquet('/tmp/sfk/trs_daily.parquet'); P=rivals()
W=['wf0','wf1','wf2','wf3']; SS=['sf0','sf1','sf2','sf3']
h['wdev']=h.wd-h[W].mean(axis=1); h['sdev']=h.sd-h[SS].mean(axis=1)
g=h.groupby('day'); mid=h[h.h.between(8,15)].groupby('day')
D['wdev']=g.wdev.mean(); D['sdev']=mid.sdev.mean()
S=h.pivot(index='day',columns='h',values='s'); D['Ssum']=S.sum(axis=1)
mcm=P['Margin Call Me']; days=mcm[mcm!=0].index
X=D.loc[days].copy(); X['mcm']=mcm[days]; X['dfull']=X.mcm/(180*X.Ssum)
X['dmid']=X.mcm/(180*8*X.s_mid)
cols=['jz','wdev','sdev','b3','b7','env','sdis','wdis','da1_shape','dow','se_mid','we']
print(X[['mcm','Ssum','dfull','dmid']+cols].round(2).to_string())
print('\ncorr with MCM pnl-implied full-day direction (clip ±1.5):')
dd=X.dfull.clip(-1.5,1.5)
print(pd.Series({c:dd.corr(X[c]) for c in cols}).round(2).to_string())
# hypothesis books: full-day 180*sign(feature) pnl vs actual mcm
print('\nhypothesis full-day 180*sign(f): corr with MCM daily pnl')
for c,sg in [('jz',-1),('wdev',-1),('sdev',-1),('b3',-1),('b7',-1)]:
    pnl=180*sg*np.sign(X[c])*X.Ssum
    print(c,sg,'corr %.2f'%pnl.corr(X.mcm),'sum %.0fk vs mcm %.0fk'%(pnl.sum()/1e3,X.mcm.sum()/1e3))
