"""Walk-forward ridge (prereg): expanding, monthly retrain, cutoff = month start - 2d."""
import numpy as np,pandas as pd
from scipy.stats import spearmanr
D=pd.read_parquet('feat.parquet')
X=['wpm','wps','wdv','spm','sps','sdv','smid','smdv','lpm','lps','ldv','rl','da1','dash1','b3','b7','wb3','wkd','sdoy','cdoy']
D=D[D.n==24]
def ridge(Xt,y,a=10.0):
    mu,sd=Xt.mean(0),Xt.std(0)+1e-9; Z=(Xt-mu)/sd; ym=y.mean()
    b=np.linalg.solve(Z.T@Z+a*np.eye(Z.shape[1]),Z.T@(y-ym)); return lambda Xn:((Xn-mu)/sd)@b+ym
P=pd.DataFrame(index=D.index,columns=['pd','pm'],dtype=float)
for ms in pd.date_range('2026-01-01','2028-03-01',freq='MS'):
    tr=D[(D.index<ms-pd.Timedelta(days=1))].dropna(subset=X+['Yd','Ym'])
    te=D[(D.index>=ms)&(D.index<ms+pd.offsets.MonthBegin(1))].dropna(subset=X)
    if len(te)==0: continue
    for y,c in (('Yd','pd'),('Ym','pm')):
        f=ridge(tr[X].values,tr[y].values); P.loc[te.index,c]=f(te[X].values)
D=D.join(P); D.to_parquet('pred.parquet')
W={'S26':('2026-04-01','2026-10-01'),'S27':('2027-04-01','2027-10-01'),'W26/27':('2026-10-01','2027-04-01'),'M28':('2028-03-01','2028-04-01'),'Q1-26':('2026-01-01','2026-04-01')}
for y,c in (('Yd','pd'),('Ym','pm')):
    for w,(a,b) in W.items():
        x=D[(D.index>=a)&(D.index<b)].dropna(subset=[c,y])
        ic=spearmanr(x[c],x[y]).correlation; n=len(x); t=ic*np.sqrt((n-2)/(1-ic**2))
        hit=(np.sign(x[c]-0*x[c])==np.sign(x[y])).mean()
        # demeaned sign: sign of pred vs realised
        print(f'{y} {w:6s} n{n:3d} IC {ic:+.3f} t{t:+.2f} hit {hit:.3f} base+ {(x[y]>0).mean():.2f} pearson {np.corrcoef(x[c],x[y])[0,1]:+.3f} predsd {x[c].std():.0f} ysd {x[y].std():.0f}')
