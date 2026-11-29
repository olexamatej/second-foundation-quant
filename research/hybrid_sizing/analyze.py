import sys,io,numpy as np,pandas as pd
from scipy.optimize import least_squares
CR='/home/lufy/hackathons/second-foundation/cleanroom/'; MS=CR+'components/market_settlement/'
PV='/home/lufy/hackathons/second-foundation/second-foundation-quant/research/cleanroom_vs_prod/out/'
out=io.StringIO()
def P(*a):
    print(*a); print(*a,file=out)
def nw_t(x,L=7):
    x=np.asarray(x,float); n=len(x); m=x.mean(); e=x-m
    v=e@e/n
    for l in range(1,L+1): v+=2*(1-l/(L+1))*(e[l:]@e[:-l])/n
    return m/np.sqrt(v/n)
# ---------- data
d=pd.read_parquet(MS+'own_impact_frame.parquet')
j=pd.read_parquet(PV+'joined_hourly.parquet')[['delivery_utc','prod_S_final','prod_s_struct','prod_net_mw']]
d=d.merge(j,on='delivery_utc',how='inner').sort_values('delivery_utc').reset_index(drop=True)
d['sell']=-d.pos; d['N']=d.s0-d.Tdem   # team net sells incl. own, MW
d['Noth']=d.N-d.sell
P('rows',len(d),'days',d.day.nunique(),'corr(oth_net,Noth)',round(d.oth_net.corr(d.Noth),3))
d['half2']=d.month>='2026-04'
# ---------- aggregate model f
def f(N,p): return p[0]*np.tanh((N/60-p[1])/p[2])
def fitf(x):
    r=least_squares(lambda p:p[3]+f(x.N.values,p)-x.e1.values,[15,1,2,0]); return r.x
pA=fitf(d[~d.half2]); pF=fitf(d)
for nm,p in [('train Oct-Mar',pA),('full',pF)]:
    P(f'f {nm}: A={p[0]:.2f} mu={p[1]:.2f} nu={p[2]:.2f} a={p[3]:.2f}  marginal EUR/MWh per MW at N=0,120,240,360:',
      [round(p[0]/(60*p[2])/np.cosh((n/60-p[1])/p[2])**2,4) for n in (0,120,240,360)])
    P('   shift for 60 MW sell from N=Noth: mean',round(np.mean(f(d.Noth+60,p)-f(d.Noth,p)),2),' 180 MW:',round(np.mean(f(d.Noth+180,p)-f(d.Noth,p)),2),
      ' (linear 0.0845: 5.07 / 15.2)')
mm=d.assign(m=f(d.N,pF)-f(d.N-d.sell,pF))
P('implied own marginal at actual positions (sell hours, full fit): mean',round((np.abs(f(d.N+1,pF)-f(d.N,pF))).mean(),4))
P('OOS check of f on Apr-Aug: R2 of e1 explained by f(N) (fit Oct-Mar):',
  round(1-((d[d.half2].e1-pA[3]-f(d[d.half2].N,pA))**2).sum()/((d[d.half2].e1-d[d.half2].e1.mean())**2).sum(),3))
# ---------- crowd prediction on all R2
cs=pd.read_parquet(MS+'curve_summary.parquet'); cs=cs[cs.src=='r2'][['delivery_utc','s0','dN']]
t=pd.read_parquet(MS+'r2_team.parquet').merge(cs,on='delivery_utc',how='left',suffixes=('','_c'))
pos=pd.read_parquet(CR+'data/r2/own_positions.parquet'); pos=pos[pos.available][['delivery_utc','net_energy_mwh']]
t=t.merge(pos,on='delivery_utc',how='left')
t['N']=t.s0-(t.dN-t.Lcons); t['Noth']=t.N+t.net_energy_mwh   # sell=-pos
t['day']=pd.to_datetime(t.delivery_day); t['hr']=t.delivery_utc.dt.hour
def sd(c): return t[[f'{c}_forecaster_{i}' for i in range(1,5)]].std(axis=1)
t['dload']=sd('load'); t['dwind']=sd('wind'); t['dsol']=sd('solar')
t['res']=t.Lcons-t.Rcons-0  # residual load proxy
piv=t.pivot_table(index='day',columns='hr',values='Noth')
piv=piv.reindex(pd.date_range(piv.index.min(),piv.index.max()))
days=piv.index
lag2=piv.shift(2); m7=piv.shift(2).rolling(7,min_periods=3).mean(); dm=piv.mean(axis=1).shift(2); dm7=piv.mean(axis=1).shift(2).rolling(7,min_periods=3).mean()
t['lag2']=[lag2.at[a,b] for a,b in zip(t.day,t.hr)]; t['m7']=[m7.at[a,b] for a,b in zip(t.day,t.hr)]
t['dm2']=t.day.map(dm); t['dm7']=t.day.map(dm7)
HD=pd.get_dummies(t.hr,prefix='h').astype(float)
base=['lag2','m7','dm2','dm7','dload','dwind','dsol','res','thermal_announced_mw']
t=t.join(HD); sj=j.set_index('delivery_utc')
t['S']=t.delivery_utc.map(sj.prod_S_final); t['Sa']=t.S.abs()
def ridge(X,y,lam):
    mu,sg=X.mean(0),X.std(0)+1e-9; Z=(X-mu)/sg; ym=y.mean()
    w=np.linalg.solve(Z.T@Z+lam*np.eye(Z.shape[1]),Z.T@(y-ym)); return lambda Xn:((Xn-mu)/sg)@w+ym
def walk(cols,months,lam=300.):
    pred=pd.Series(np.nan,index=t.index)
    for mo in months:
        te=(t.delivery_utc.dt.strftime('%Y-%m')==mo); tr=(t.delivery_utc<t[te].delivery_utc.min()-pd.Timedelta(days=1))&t.Noth.notna()&t[cols].notna().all(axis=1)
        if tr.sum()<500: continue
        g=ridge(t.loc[tr,cols].values,t.loc[tr,'Noth'].values,lam); ok=te&t[cols].notna().all(axis=1)
        pred[ok]=g(t.loc[ok,cols].values)
    return pred
months=[m for m in sorted(t.delivery_utc.dt.strftime('%Y-%m').unique()) if m>='2025-10']
hcols=list(HD.columns)
t['pA']=walk(base+hcols,months); t['pB']=walk(base+hcols+['S'],[m for m in months if m>='2025-12'])
t['pTr']=t.m7  # trailing same-hour 7d mean (D-2) baseline
t['pHr']=np.nan
ev=t[(t.delivery_utc.dt.strftime('%Y-%m')>='2025-12')&t.Noth.notna()&t.pA.notna()&t.pB.notna()&t.pTr.notna()]
P('\n== Crowd prediction (others net sells, MW), walk-forward monthly ridge, eval Dec-2025..Aug-2026, n=',len(ev),' sd of Noth',round(ev.Noth.std(),1),'mean',round(ev.Noth.mean(),1))
# constant-sign baseline: sign of train mean (positive)
for nm,c in [('trailing 7d same-hour mean (D-2)','pTr'),('ridge gate-info (no S)','pA'),('ridge gate-info + prod S','pB')]:
    r2=1-((ev.Noth-ev[c])**2).sum()/((ev.Noth-ev.Noth.mean())**2).sum()
    r2c=1-((ev.Noth-ev[c])**2).sum()/((ev.Noth-ev.Noth.shift(0).expanding().mean().shift(1).fillna(0))**2).sum()
    acc=((np.sign(ev[c])==np.sign(ev.Noth))).mean()
    # daily-level
    dd=ev.assign(e=ev.Noth,p=ev[c]).groupby('day')[['e','p']].mean()
    P(f'{nm:38s} R2 vs sample mean {r2:+.3f}  corr {ev.Noth.corr(ev[c]):+.3f}  sign acc {acc:.3f}  daily-mean corr {dd.e.corr(dd.p):+.3f}')
P('constant-sign accuracy (always sell):',round((ev.Noth>0).mean(),3),' (always buy):',round((ev.Noth<0).mean(),3))
# conditional on prediction magnitude
q=ev.assign(a=ev.pA.abs()).a; hi=ev[q>q.quantile(.7)]; P('sign acc when |pred A| in top 30%:',round((np.sign(hi.pA)==np.sign(hi.Noth)).mean(),3),'n',len(hi))
P('corr(Noth, prod S) in eval:',round(ev.Noth.corr(ev.S),3),' corr(Noth, sign S):',round(ev.Noth.corr(np.sign(ev.S)),3))
# does crowd move with our signal? same side as S means Noth*(-S)>0 (sell side = S negative)
P('share hours others net side == our S side (others sell & S<0 or others buy & S>0):',round(((ev.Noth*ev.S)<0).mean(),3))
# ---------- sizing scoring
d=d.merge(t[['delivery_utc','pA','pB']],on='delivery_utc',how='left')
GAM=0.0845
def truth_agg(p):  # spread_cf function of pos
    return lambda x,pos: x.spread_eur_mwh.values+f(x.N.values-pos+x.pos.values*0+(-x.pos.values)*0 + (-pos) - (-x.pos.values) + x.sell.values*0 + 0,p)-f(x.N.values,p)
def sp_agg(x,pos,p):
    Ncf=x.N.values+(-pos)-x.sell.values
    return x.spread_eur_mwh.values+f(Ncf,p)-f(x.N.values,p)
def sp_lin(x,pos,g): return x.spread_eur_mwh.values+g*((-pos)-x.sell.values)
def q_prod(S,C,K): return np.clip(S/(2*K),-C,C)
def q_crowd(S,Nh,C,p,step=None):
    step=step or (2.5 if C<=60 else 5.0); g=np.arange(-C,C+1e-9,step)
    obj=g[None,:]*(S[:,None]+f(Nh[:,None]-g[None,:],p)-f(Nh[:,None],p)); return g[obj.argmax(1)]
def daily(x,pnl): return pd.Series(pnl).groupby(x.day.values).sum()
def score(x,C,sig,fp,Nh_col):
    S=x[sig].values; rules={}
    rules['prod K .0195']=q_prod(S,C,0.0195)
    rules['fixed K .066']=q_prod(S,C,0.066); rules['fixed K .085']=q_prod(S,C,0.085)
    rules['fixed K .13']=q_prod(S,C,0.13)
    rules['crowd-aware (oracle Noth)']=q_crowd(S,x.Noth.values,C,fp)
    ok=x[Nh_col].notna().values
    rules['crowd-aware (predicted Noth)']=np.where(ok,q_crowd(S,np.nan_to_num(x[Nh_col].values),C,fp),q_prod(S,C,0.085))
    rules['crowd-aware (mean Noth)']=q_crowd(S,np.full(len(x),d.Noth.mean()),C,fp)
    truths={'agg tanh':lambda pos:sp_agg(x,pos,fp),'own lin .0845':lambda pos:sp_lin(x,pos,.0845),'own lin .066':lambda pos:sp_lin(x,pos,.066),'own lin .13':lambda pos:sp_lin(x,pos,.13)}
    res={}
    for tn,tf in truths.items():
        base=daily(x,rules['prod K .0195']*tf(rules['prod K .0195'])); 
        for rn,q in rules.items():
            pn=daily(x,q*tf(q)); dif=pn-base
            res[(tn,rn)]=(pn.mean(),nw_t(dif.values) if rn!='prod K .0195' else np.nan)
    return res,rules
def table(res,title):
    P('\n'+title); trs=['agg tanh','own lin .0845','own lin .066','own lin .13']; rn=list(dict.fromkeys(k[1] for k in res))
    P(f"{'rule':30s}"+''.join(f'{tn:>22s}' for tn in trs)); P(' '*30+''.join(f'{"EUR/day (t vs prod)":>22s}' for _ in trs))
    for r in rn: P(f'{r:30s}'+''.join(f'{res[(tn,r)][0]:12.0f} ({res[(tn,r)][1]:+5.1f})'.rjust(22) if r!='prod K .0195' else f'{res[(tn,r)][0]:12.0f}'.rjust(22) for tn in trs))
for C in (60,180):
    for sig in ('prod_S_final','prod_s_struct'):
        if sig=='prod_s_struct' and C==180: continue
        x2=d[d.half2].reset_index(drop=True); res,_=score(x2,C,sig,pA,'pA'); table(res,f'== OOS Apr-Aug 2026 ({x2.day.nunique()} days), cap {C}, signal {sig}, f fit Oct-Mar, crowd walk-forward')
        xf=d[d.pA.notna()].reset_index(drop=True); res,_=score(xf,C,sig,pF,'pA'); table(res,f'== Hours with crowd forecast ({xf.day.nunique()} days, f full-sample = in-sample), cap {C}, signal {sig}')
# calibration of signal
for sig in ('prod_S_final',):
    b=np.polyfit(d[sig],d.spread_eur_mwh,1); P('\ncalibration spread_obs ~ a + b*S_final: b=',round(b[0],3),'a=',round(b[1],2),' corr',round(d.spread_eur_mwh.corr(d[sig]),3))
# fixed-K sweep on OOS half under 3 truths (cap 60,180)
P('\n== K sweep, cap, OOS half, EUR/day (agg tanh | own .0845 | own .13)')
x2=d[d.half2].reset_index(drop=True); S=x2.prod_S_final.values
for C in (60,180):
    for K in (0.0195,0.03,0.045,0.066,0.085,0.11,0.13,0.17):
        q=q_prod(S,C,K); P(f'cap {C} K {K:.4f}:',round(daily(x2,q*sp_agg(x2,q,pA)).mean()),round(daily(x2,q*sp_lin(x2,q,.0845)).mean()),round(daily(x2,q*sp_lin(x2,q,.13)).mean()),' mean|q|',round(np.abs(q).mean(),1))
open('out.txt','w').write(out.getvalue())
