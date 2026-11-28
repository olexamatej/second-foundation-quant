import sys; sys.path.insert(0,'/home/dev/projects/personal/second-foundation-quant')
import pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from bot.features import *
pd.set_option('display.width',250)
df=pd.read_parquet('/tmp/sfd/gate.parquet'); df=df[df.spread_eur_mwh.notna()]
# how predictable is truth - DA view per tech? walk-forward R2 of error, various feature sets
P=PROVIDERS; truth={'solar':'solar_mw','wind':'wind_mw','load':'demand_mw'}
months=df.index.to_period('M'); tm=sorted(set(months))[3:]
H=pd.get_dummies(df.hour).astype(float).values
def lstsq(X,y,l=1e-3):
    X=np.column_stack([np.ones(len(X)),X]); A=X.T@X+l*np.eye(X.shape[1]); return np.linalg.solve(A,X.T@y)
def wf(X,y):
    out=np.full(len(y),np.nan)
    for m in tm:
        tr=np.asarray(months<m); te=np.asarray(months==m)
        b=lstsq(X[tr],y[tr]); out[te]=np.column_stack([np.ones(te.sum()),X[te]])@b
    return out
ok=np.asarray(months>=tm[0])
for t in TECHS:
    e=(df[truth[t]]-df[f'{t}_da']).values
    sets={'l1':[f'{t}_{p}_l1' for p in P],'l1+l9':[f'{t}_{p}_l{L}' for p in P for L in (1,9)],'all':[f'{t}_{p}_l{L}' for p in P for L in (1,9,17)]}
    for nm,c in sets.items():
        X=df[c].values
        for hn,XX in [('',X),('+hour',np.column_stack([X,H])),('xhour',np.column_stack([X]+[X*H[:,[i]] for i in range(24)]))]:
            pr=wf(XX,e); r2=1-np.nanvar(e[ok]-pr[ok])/np.var(e[ok])
            print(t,nm,hn,'oos R2 of (truth-DA) %.3f   sd err %.0f -> %.0f'%(r2,e[ok].std(),(e[ok]-pr[ok]).std()))
