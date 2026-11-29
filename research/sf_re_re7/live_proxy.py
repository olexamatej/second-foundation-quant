"""Live 2025 paired proxy: pos = sign(Ŝ')·min(60, |Ŝ'|/(2K)), pnl = pos·(s − K·pos), K=0.0195. Hours with logged Ŝ only."""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/tmp/re7'); from load import market, shat, ours
K=0.0195
m=market(); sh=shat()
# also live spreads Jan-May from pnl logs aren't full-hour; use market (Jun+) only
m['shat']=m.t.map(sh); m=m[m.shat.notna()].copy()
m=m[m.groupby('day').h.transform('size')==24]
def adj(df,name):
    s=df.shat.to_numpy(); h=df.h.to_numpy()
    if name=='base': return s
    if name.startswith('c'):
        a,b=name[1:].split('e'); return s+float(a)+float(b)*(h>=17)
    if name.startswith('ev'): return s+float(name[2:])*(h>=17)
    if name.startswith('tilt'): return s+float(name[4:])
    if name.startswith('shp'):
        lam=float(name[3:]); mu=df.groupby('day').shat.transform('mean').to_numpy(); return mu+lam*(s-mu)
    if name.startswith('rb'):
        N,k=name[2:].split('_'); N=int(N); k=float(k)
        piv=(df.assign(r=df.s-df.shat)).pivot_table(index='day',columns='h',values='r')
        a1=piv.shift(1).rolling(N,min_periods=3).mean().stack(); a2=piv.shift(2).rolling(N,min_periods=3).mean().stack()
        idx=list(zip(df.day,df.h))
        a=np.where(h<=10,a1.reindex(idx).to_numpy(),a2.reindex(idx).to_numpy()); return s+k*np.nan_to_num(a)
def pnl(df,s):
    pos=np.sign(s)*np.minimum(60,np.abs(s)/(2*K)); return pd.Series(pos*(df.s.to_numpy()-K*pos),index=df.index).groupby(df.day).sum()
V=sys.argv[1:]
base=pnl(m,adj(m,'base'))
o=ours().groupby('day').pnl.sum()
j=pd.concat([base,o],axis=1).dropna(); print('proxy-vs-actual daily corr',round(j.corr().iloc[0,1],2),'n',len(j))
def t(x): return x.mean()/x.std(ddof=1)*np.sqrt(len(x))
per={'live Jun-Jul30':('2025-06-01','2025-07-30'),'A 07-31..10-29':('2025-07-31','2025-10-29'),'B 10-30..':('2025-10-30','2026-01-01'),'all live':('2025-01-01','2026-01-01')}
rows=[]
for v in V:
    d=pnl(m,adj(m,v))-base
    for p,(a,b) in per.items():
        x=d[(d.index>=a)&(d.index<=b)]
        ex=x.sort_values().iloc[:-5]
        rows.append(dict(v=v,per=p,n=len(x),delta_k=round(x.sum()/1e3),per_day=round(x.mean()),t=round(t(x),2),ex_top5_k=round(ex.sum()/1e3)))
print(pd.DataFrame(rows).to_string(index=False))
