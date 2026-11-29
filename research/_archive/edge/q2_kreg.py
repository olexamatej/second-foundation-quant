"""Does realised (resid vs fundamentals model) respond to total team net flow at ~-0.0195/MW? Day-clustered SE."""
import pandas as pd, numpy as np
d=pd.read_csv('research/scripts/live_impact/cache/live_hours.csv')
d['others']=d.team_net-d.own_net; d['others_lim']=d.team_net_lim-d.own_net
def ols(y,X,g):
    X=np.column_stack([np.ones(len(y)),X]); b=np.linalg.lstsq(X,y,rcond=None)[0]; e=y-X@b
    XtXi=np.linalg.inv(X.T@X); M=np.zeros((X.shape[1],)*2)
    for k in np.unique(g):
        s=X[g==k].T@e[g==k]; M+=np.outer(s,s)
    return b[1:],np.sqrt(np.diag(XtXi@M@XtXi))[1:]
g=d.day.values
for cols in (['team_net'],['own_net','others'],['own_net','others_lim','buy_cap_est']):
    b,se=ols(d.resid.values,d[cols].values,g); print('pooled',dict(zip(cols,[f'{x:.4f}±{s:.4f}' for x,s in zip(b,se)])))
# within-day (day FE)
dm=d.groupby('day')
y=d.resid-dm.resid.transform('mean')
for cols in (['team_net'],['own_net','others']):
    X=(d[cols]-dm[cols].transform('mean')).values
    b,se=ols(y.values,X,g); print('dayFE',dict(zip(cols,[f'{x:.4f}±{s:.4f}' for x,s in zip(b,se)])))
print('sd own',d.own_net.std().round(1),'sd others',d.others.std().round(1),'resid sd',d.resid.std().round(1))
